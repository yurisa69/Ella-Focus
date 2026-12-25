/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.View
import androidx.fragment.app.Fragment
import mozilla.components.browser.state.action.ContentAction
import mozilla.components.browser.state.action.CustomTabListAction
import mozilla.components.browser.state.state.CustomTabSessionState
import mozilla.components.browser.state.state.EngineState
import mozilla.components.browser.state.state.SessionState
import mozilla.components.browser.state.state.content.DownloadState
import mozilla.components.browser.state.state.createCustomTab
import mozilla.components.concept.engine.EngineSession
import mozilla.components.concept.engine.prompt.PromptRequest
import mozilla.components.concept.engine.window.WindowRequest
import mozilla.components.concept.fetch.Response
import mozilla.components.feature.downloads.DownloadsFeature
import mozilla.components.feature.downloads.manager.FetchDownloadManager
import mozilla.components.feature.prompts.PromptFeature
import mozilla.components.feature.prompts.file.AndroidPhotoPicker
import mozilla.components.support.base.feature.ActivityResultHandler
import mozilla.components.support.base.feature.UserInteractionHandler
import mozilla.components.support.base.feature.ViewBoundFeatureWrapper
import mozilla.components.support.utils.DefaultDownloadFileUtils
import mozilla.components.support.utils.DownloadFileUtils
import org.mozilla.focus.R
import org.mozilla.focus.downloads.DownloadService
import org.mozilla.focus.ext.components
import org.mozilla.focus.ext.requireComponents

/**
 * 扩展 popup / 内部设置页完整承载，移植自正式版 AddonPopupBaseFragment
 * （FIREFOX_162_0_2_RELEASE），适配 Ella 的 Focus Components：
 * PromptFeature（文件选择/权限提示/照片选择）+ DownloadsFeature
 * （下载确认/执行/通知）+ EngineSession 观察者全套接线。
 */
abstract class EllaAddonPopupBaseFragment :
    Fragment(), EngineSession.Observer, UserInteractionHandler, ActivityResultHandler {
    private val promptsFeature = ViewBoundFeatureWrapper<PromptFeature>()
    private val downloadsFeature = ViewBoundFeatureWrapper<DownloadsFeature>()

    protected var session: SessionState? = null
    protected var engineSession: EngineSession? = null
    private var canGoBack: Boolean = false

    private val singleMediaPicker =
        AndroidPhotoPicker.singleMediaPicker(
            { this@EllaAddonPopupBaseFragment },
            { promptsFeature.get() },
        )
    private val multipleMediaPicker =
        AndroidPhotoPicker.multipleMediaPicker(
            { this@EllaAddonPopupBaseFragment },
            { promptsFeature.get() },
        )

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        session?.let { tab ->
            val components = requireComponents
            promptsFeature.set(
                feature =
                    PromptFeature(
                        fragment = this,
                        store = components.store,
                        customTabId = tab.id,
                        fragmentManager = parentFragmentManager,
                        fileUploadsDirCleaner = components.fileUploadsDirCleaner,
                        onNeedToRequestPermissions = { permissions ->
                            @Suppress("DEPRECATION")
                            requestPermissions(permissions, REQUEST_CODE_PROMPT_PERMISSIONS)
                        },
                        tabsUseCases = components.tabsUseCases,
                        androidPhotoPicker =
                            AndroidPhotoPicker(
                                requireContext(),
                                singleMediaPicker,
                                multipleMediaPicker,
                                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                                    AndroidPhotoPicker.allHdrCapabilities()
                                } else {
                                    null
                                },
                            ),
                    ),
                owner = this,
                view = view,
            )
            val downloadFileUtils: DownloadFileUtils =
                DefaultDownloadFileUtils(context = requireContext())
            downloadsFeature.set(
                feature =
                    DownloadsFeature(
                        requireContext().applicationContext,
                        components.store,
                        components.downloadsUseCases,
                        fragmentManager = childFragmentManager,
                        promptsStyling =
                            DownloadsFeature.PromptsStyling(
                                gravity = Gravity.CENTER,
                                positiveButtonBackgroundColor = R.color.contrastColor,
                                positiveButtonTextColor = R.color.colorPrimary,
                            ),
                        tabId = tab.id,
                        downloadManager =
                            FetchDownloadManager(
                                requireContext().applicationContext,
                                components.store,
                                DownloadService::class,
                                notificationsDelegate = components.notificationsDelegate,
                            ),
                        onNeedToRequestPermissions = { permissions ->
                            @Suppress("DEPRECATION")
                            requestPermissions(permissions, REQUEST_CODE_DOWNLOAD_PERMISSIONS)
                        },
                        downloadFileUtils = downloadFileUtils,
                    ),
                owner = this,
                view = view,
            )
        }
    }

    override fun onExternalResource(
        url: String,
        fileName: String?,
        contentLength: Long?,
        contentType: String?,
        cookie: String?,
        userAgent: String?,
        isPrivate: Boolean,
        skipConfirmation: Boolean,
        openInApp: Boolean,
        response: Response?,
    ) {
        session?.let { tab ->
            val download =
                DownloadState(
                    url,
                    fileName,
                    contentType,
                    contentLength?.takeIf { it >= 0 },
                    0,
                    DownloadState.Status.INITIATED,
                    userAgent,
                    directoryPath = android.os.Environment.DIRECTORY_DOWNLOADS,
                    private = isPrivate,
                    skipConfirmation = skipConfirmation,
                    openInApp = openInApp,
                    response = response,
                )
            requireComponents.store.dispatch(ContentAction.UpdateDownloadAction(tab.id, download))
        }
    }

    override fun onDestroyView() {
        engineSession?.close()
        session?.let {
            requireComponents.store.dispatch(CustomTabListAction.RemoveCustomTabAction(it.id))
        }
        super.onDestroyView()
    }

    override fun onStart() {
        super.onStart()
        engineSession?.register(this)
    }

    override fun onStop() {
        super.onStop()
        engineSession?.unregister(this)
    }

    override fun onPromptRequest(promptRequest: PromptRequest) {
        session?.let { tab ->
            requireComponents.store.dispatch(
                ContentAction.UpdatePromptRequestAction(tab.id, promptRequest),
            )
        }
    }

    override fun onWindowRequest(windowRequest: WindowRequest) {
        if (windowRequest.type == WindowRequest.Type.CLOSE) {
            parentFragmentManager.popBackStack()
        } else {
            engineSession?.loadUrl(windowRequest.url)
        }
    }

    override fun onNavigationStateChange(canGoBack: Boolean?, canGoForward: Boolean?) {
        canGoBack?.let { this.canGoBack = it }
    }

    override fun onBackPressed(): Boolean =
        if (canGoBack) {
            engineSession?.goBack()
            true
        } else {
            false
        }

    protected fun initializeSession(fromEngineSession: EngineSession? = null) {
        // Ella 方案一：引擎会话与自定义标签状态同取高级隐私模式开关，
        // 与扩展上下文、选项页标签分区一致（照正式版双模式对齐）。
        val mode = requireContext().components.settings.ellaPrivacyMode
        engineSession =
            fromEngineSession
                ?: requireComponents.engine.createSession(private = mode)
        session =
            createCustomTab(
                url = "",
                source = SessionState.Source.Internal.CustomTab,
                private = mode,
            ).copy(engineState = EngineState(engineSession))
        requireComponents.store.dispatch(
            CustomTabListAction.AddCustomTabAction(session as CustomTabSessionState),
        )
    }

    @Deprecated("Deprecated in Java")
    final override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<String>,
        grantResults: IntArray,
    ) {
        when (requestCode) {
            REQUEST_CODE_PROMPT_PERMISSIONS ->
                promptsFeature.get()?.onPermissionsResult(permissions, grantResults)
            REQUEST_CODE_DOWNLOAD_PERMISSIONS ->
                downloadsFeature.get()?.onPermissionsResult(permissions, grantResults)
        }
    }

    override fun onActivityResult(requestCode: Int, data: Intent?, resultCode: Int): Boolean =
        listOf(promptsFeature).any { it.onActivityResult(requestCode, data, resultCode) }

    companion object {
        private const val REQUEST_CODE_PROMPT_PERMISSIONS = 1
        private const val REQUEST_CODE_DOWNLOAD_PERMISSIONS = 2
    }
}
