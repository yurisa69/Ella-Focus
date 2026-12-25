/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.content.Context
import android.view.Gravity
import androidx.appcompat.app.AlertDialog
import androidx.fragment.app.FragmentManager
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.mapNotNull
import kotlinx.coroutines.launch
import mozilla.components.browser.state.action.WebExtensionAction
import mozilla.components.browser.state.state.extension.PendingExtensionUpdate
import mozilla.components.browser.state.state.extension.WebExtensionPromptRequest
import mozilla.components.browser.state.store.BrowserStore
import mozilla.components.concept.engine.CancellableOperation
import mozilla.components.concept.engine.webextension.PermissionPromptResponse
import mozilla.components.concept.engine.webextension.WebExtensionInstallException
import mozilla.components.feature.addons.Addon
import mozilla.components.feature.addons.AddonManager
import mozilla.components.feature.addons.R as addonsR
import mozilla.components.feature.addons.ui.AddonDialogFragment
import mozilla.components.feature.addons.ui.AddonInstallationDialogFragment
import mozilla.components.feature.addons.ui.PermissionsDialogFragment
import mozilla.components.feature.addons.ui.PermissionsDialogMode
import mozilla.components.lib.state.ext.flowScoped
import mozilla.components.support.base.feature.LifecycleAwareFeature
import mozilla.components.support.webextensions.WebExtensionSupport
import org.mozilla.focus.R
import org.mozilla.focus.ext.components
import org.mozilla.focus.ext.settings

/** Ella 扩展安装/权限/更新提示调度，对照 Fenix 同名 feature 的接线方式手写。 */
class EllaWebExtensionPromptFeature(
    private val store: BrowserStore,
    private val context: Context,
    private val fragmentManager: FragmentManager,
    private val addonManager: AddonManager = context.components.addonManager,
    private val mainDispatcher: CoroutineDispatcher = Dispatchers.Main,
) : LifecycleAwareFeature {

    private var scope: CoroutineScope? = null
    private var reviewScope: CoroutineScope? = null
    private var downloadOperation: CancellableOperation? = null
    private var downloadDialog: AlertDialog? = null
    private val pendingQueue = ArrayDeque<() -> Unit>()

    override fun start() {
        scope =
            store.flowScoped(dispatcher = mainDispatcher) { flow ->
                flow
                    .mapNotNull { it.webExtensionPromptRequest }
                    .distinctUntilChanged()
                    .collect { request ->
                        when (request) {
                            is WebExtensionPromptRequest.InstallationRequested -> {
                                startInstalling(request)
                                consume()
                            }
                            is WebExtensionPromptRequest.AfterInstallation -> handleAfterInstallation(request)
                            is WebExtensionPromptRequest.BeforeInstallation.InstallationFailed -> {
                                dismissDownloadDialog()
                                showInstallFailed(request.exception)
                                consume()
                            }
                        }
                    }
            }
        reviewScope =
            store.flowScoped(dispatcher = mainDispatcher) { flow ->
                flow
                    .map { it.pendingExtensionUpdateReviewRequest }
                    .distinctUntilChanged()
                    .filterNotNull()
                    .collect { extensionId -> handleUpdateReview(extensionId) }
            }
    }

    private fun showOrQueue(tag: String, show: () -> Unit) {
        // 已有对话框或状态已保存时排队，对话框销毁后依次处理，请求不悬挂不丢失。
        if (fragmentManager.findFragmentByTag(tag) != null || fragmentManager.isStateSaved) {
            pendingQueue.addLast { showOrQueue(tag, show) }
            fragmentManager.registerFragmentLifecycleCallbacks(
                object : androidx.fragment.app.FragmentManager.FragmentLifecycleCallbacks() {
                    override fun onFragmentDestroyed(
                        fm: FragmentManager,
                        fragment: androidx.fragment.app.Fragment,
                    ) {
                        fm.unregisterFragmentLifecycleCallbacks(this)
                        if (pendingQueue.isNotEmpty()) pendingQueue.removeFirst().invoke()
                    }
                },
                false,
            )
        } else {
            show()
        }
    }

    override fun stop() {
        scope?.cancel()
        reviewScope?.cancel()
        dismissDownloadDialog()
    }

    private fun startInstalling(request: WebExtensionPromptRequest.InstallationRequested) {
        downloadDialog =
            AlertDialog.Builder(context)
                .setTitle(request.name ?: context.getString(R.string.ella_addons_title))
                .setMessage(R.string.ella_addons_downloading)
                .setNegativeButton(android.R.string.cancel) { _, _ ->
                    scope?.launch { downloadOperation?.cancel()?.await() }
                }
                .setCancelable(false)
                .show()
        downloadOperation =
            addonManager.installAddon(
                url = request.url,
                installationMethod = request.installationMethod,
                onSuccess = { dismissDownloadDialog() },
                onError = { dismissDownloadDialog() },
            )
    }

    private fun handleAfterInstallation(request: WebExtensionPromptRequest.AfterInstallation) {
        dismissDownloadDialog()
        val addon = Addon.newFromWebExtension(request.extension, addonManager.toInstalledState(request.extension))
        when (request) {
            is WebExtensionPromptRequest.AfterInstallation.Permissions.Required ->
                showPermissions(addon, request, request.permissions, request.origins, request.dataCollectionPermissions, PermissionsDialogMode.INSTALL)
            is WebExtensionPromptRequest.AfterInstallation.Permissions.Optional -> {
                val promptable =
                    Addon.localizePermissions(request.permissions, context).isNotEmpty() ||
                        request.origins.isNotEmpty() ||
                        request.dataCollectionPermissions.isNotEmpty()
                if (promptable) {
                    showPermissions(addon, request, request.permissions, request.origins, request.dataCollectionPermissions, PermissionsDialogMode.OPTIONAL)
                } else {
                    request.onConfirm(true)
                    consume()
                }
            }
            is WebExtensionPromptRequest.AfterInstallation.PostInstallation -> showPostInstallation(addon)
        }
    }

    private fun showPermissions(
        addon: Addon,
        request: WebExtensionPromptRequest.AfterInstallation.Permissions,
        permissions: List<String>,
        origins: List<String>,
        dataCollectionPermissions: List<String>,
        mode: PermissionsDialogMode,
    ) {
        showOrQueue(PERMISSIONS_TAG) {
        PermissionsDialogFragment.newInstance(
                addon = addon,
                mode = mode,
                promptInstanceId = request.instanceId,
                permissions = permissions,
                origins = origins,
                dataCollectionPermissions = dataCollectionPermissions,
                promptsStyling = AddonDialogFragment.PromptsStyling(Gravity.BOTTOM, true),
                onPositiveButtonClicked = { _, privateAllowed, technicalAllowed ->
                    val allowed = privateAllowed && context.settings.shouldAllowExtensionsInPrivateBrowsing()
                    confirmPermissions(request, granted = true, allowed, technicalAllowed)
                },
                onNegativeButtonClicked = {
                    confirmPermissions(request, granted = false, false, false)
                },
            )
            .show(fragmentManager, PERMISSIONS_TAG)
        }
    }

    private fun confirmPermissions(
        request: WebExtensionPromptRequest.AfterInstallation.Permissions,
        granted: Boolean,
        privateAllowed: Boolean,
        technicalAllowed: Boolean,
    ) {
        when (request) {
            is WebExtensionPromptRequest.AfterInstallation.Permissions.Optional -> request.onConfirm(granted)
            is WebExtensionPromptRequest.AfterInstallation.Permissions.Required ->
                request.onConfirm(
                    PermissionPromptResponse(
                        isPermissionsGranted = granted,
                        isPrivateModeGranted = privateAllowed,
                        isTechnicalAndInteractionDataGranted = technicalAllowed,
                    )
                )
        }
        consume()
    }

    private fun showPostInstallation(addon: Addon) {
        showOrQueue(POST_INSTALL_TAG) {
        AddonInstallationDialogFragment.newInstance(
                addon = addon,
                promptsStyling = AddonDialogFragment.PromptsStyling(Gravity.BOTTOM, true),
                onDismissed = { consume() },
                onConfirmButtonClicked = { consume() },
                onExtensionSettingsLinkClicked = {
                    consume()
                    addon.installedState?.optionsPageUrl?.let { url ->
                        val mode = true // Ella：扩展配置固定隐私分区
                        val existing =
                            context.components.store.state.tabs.firstOrNull {
                                it.content.url == url && it.content.private == mode
                            }
                        val tabId =
                            existing?.id
                                ?: context.components.tabsUseCases.addTab(
                                    url = url,
                                    source = mozilla.components.browser.state.state.SessionState.Source.Internal.Menu,
                                    selectTab = true,
                                    private = mode,
                                    ellaForcePrivate = true,
                                )
                        if (existing != null) context.components.tabsUseCases.selectTab(tabId)
                        context.components.appStore.dispatch(
                            org.mozilla.focus.state.AppAction.OpenTab(tabId),
                        )
                    }
                },
            )
            .show(fragmentManager, POST_INSTALL_TAG)
        }
    }

    private fun handleUpdateReview(extensionId: String) {
        store.dispatch(WebExtensionAction.ConsumePendingExtensionUpdateReviewRequestAction)
        val pending = store.state.pendingExtensionUpdates[extensionId] ?: return
        val extension = WebExtensionSupport.installedExtensions[extensionId] ?: return
        val addon = Addon.newFromWebExtension(extension, addonManager.toInstalledState(extension))
        showOrQueue(PERMISSIONS_TAG) {
        PermissionsDialogFragment.newInstance(
                addon = addon,
                mode = PermissionsDialogMode.UPDATE,
                promptInstanceId = pending.instanceId,
                permissions = pending.permissions,
                origins = pending.origins,
                dataCollectionPermissions = pending.dataCollectionPermissions,
                promptsStyling = AddonDialogFragment.PromptsStyling(Gravity.BOTTOM, true),
                onPositiveButtonClicked = { _, _, _ -> acceptUpdate(pending) },
                onNegativeButtonClicked = { rejectUpdate(pending) },
            )
            .show(fragmentManager, PERMISSIONS_TAG)
        }
    }

    private fun rejectUpdate(pending: PendingExtensionUpdate) {
        store.dispatch(WebExtensionAction.RemovePendingExtensionUpdateAction(pending.extensionId))
        pending.complete(granted = false)
    }

    private fun acceptUpdate(pending: PendingExtensionUpdate) {
        store.dispatch(WebExtensionAction.RemovePendingExtensionUpdateAction(pending.extensionId))
        pending.complete(granted = true)
    }

    private fun showInstallFailed(exception: WebExtensionInstallException) {
        if (exception is WebExtensionInstallException.UserCancelled) return
        val addonName = exception.extensionName ?: ""
        val message =
            when (exception) {
                is WebExtensionInstallException.NotSigned ->
                    context.getString(addonsR.string.mozac_feature_addons_extension_failed_to_install_not_signed_error)
                is WebExtensionInstallException.NetworkFailure ->
                    context.getString(addonsR.string.mozac_feature_addons_extension_failed_to_install_network_error)
                is WebExtensionInstallException.CorruptFile ->
                    context.getString(addonsR.string.mozac_feature_addons_extension_failed_to_install_corrupt_error)
                else ->
                    if (addonName.isNotEmpty()) {
                        context.getString(addonsR.string.mozac_feature_addons_failed_to_install, addonName)
                    } else {
                        context.getString(addonsR.string.mozac_feature_addons_extension_failed_to_install)
                    }
            }
        if (fragmentManager.isStateSaved) return
        AlertDialog.Builder(context)
            .setTitle(addonsR.string.mozac_feature_addons_cant_install_extension)
            .setMessage(message)
            .setPositiveButton(android.R.string.ok) { _, _ -> }
            .show()
    }

    private fun dismissDownloadDialog() {
        downloadDialog?.dismiss()
        downloadDialog = null
    }

    private fun consume() {
        store.dispatch(WebExtensionAction.ConsumePromptRequestWebExtensionAction)
    }

    companion object {
        private const val PERMISSIONS_TAG = "ELLA_ADDONS_PERMISSIONS_DIALOG"
        private const val POST_INSTALL_TAG = "ELLA_ADDONS_INSTALLATION_DIALOG"
    }
}
