/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import mozilla.components.browser.state.action.WebExtensionAction
import mozilla.components.browser.state.state.SessionState
import mozilla.components.feature.addons.Addon
import mozilla.components.feature.addons.ui.AddonsManagerAdapter
import mozilla.components.feature.addons.ui.AddonsManagerAdapterDelegate
import org.mozilla.focus.R
import org.mozilla.focus.ext.components
import org.mozilla.focus.ext.settings
import org.mozilla.focus.settings.BaseComposeFragment
import org.mozilla.focus.state.AppAction

/** Ella 扩展管理页：推荐列表安装、已装详情启停/卸载/隐私开关/选项页。 */
class EllaAddonsFragment : BaseComposeFragment() {

    override val titleRes: Int = R.string.ella_addons_title

    @Composable
    override fun Content() {
        val context = LocalContext.current
        val adapter = remember { createAdapter() }
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                RecyclerView(ctx).apply {
                    layoutManager = LinearLayoutManager(ctx)
                    this.adapter = adapter
                }
            },
        )
        LaunchedEffect(adapter) { refresh(adapter) }
    }

    private fun createAdapter(): AddonsManagerAdapter {
        val components = requireContext().components
        val delegate =
            object : AddonsManagerAdapterDelegate {
                override fun onAddonItemClicked(addon: Addon) = showDetail(addon)

                override fun onInstallAddonButtonClicked(addon: Addon) {
                    components.addonManager.installAddon(
                        url = addon.downloadUrl,
                        onSuccess = { refreshCurrent() },
                        onError = { error -> toast(error.message ?: getString(R.string.ella_addons_install_failed)) },
                    )
                }

                override fun onReviewExtensionUpdateClicked(addon: Addon) {
                    components.store.dispatch(
                        WebExtensionAction.UpdatePendingExtensionUpdateReviewRequestAction(addon.id)
                    )
                }

                override fun onCancelExtensionUpdateClicked(addon: Addon) {
                    val pending = components.store.state.pendingExtensionUpdates[addon.id]
                    components.store.dispatch(WebExtensionAction.RemovePendingExtensionUpdateAction(addon.id))
                    pending?.complete(granted = false)
                    refreshCurrent()
                }
            }
        return AddonsManagerAdapter(delegate, emptyList(), null, emptyList(), components.store)
            .also { currentAdapter = it }
    }

    private var currentAdapter: AddonsManagerAdapter? = null

    private fun refreshCurrent() {
        if (!isAdded) return
        currentAdapter?.let { refresh(it) }
    }

    private fun refresh(adapter: AddonsManagerAdapter) {
        val addonManager = requireContext().components.addonManager
        lifecycleScope.launch {
            val addons =
                withContext(Dispatchers.IO) {
                    runCatching { addonManager.getAddons() }.getOrDefault(emptyList())
                }
            // 异步回来页面已正常退出：丢弃回调，不操作已销毁视图。
            if (!isAdded) return@launch
            adapter.updateAddons(addons)
        }
    }

    override fun onDestroyView() {
        currentAdapter = null
        super.onDestroyView()
    }

    private fun showDetail(addon: Addon) {
        val installed = addon.installedState ?: return
        val components = requireContext().components
        val name = addon.translatableName[addon.defaultLocale] ?: addon.id
        val actions = mutableListOf<Pair<String, () -> Unit>>()
        if (installed.enabled) {
            actions += getString(R.string.ella_addons_disable) to {
                components.addonManager.disableAddon(
                    addon,
                    onSuccess = { refreshCurrent() },
                    onError = { toast(getString(R.string.ella_addons_install_failed)); refreshCurrent() },
                )
            }
        } else {
            actions += getString(R.string.ella_addons_enable) to {
                components.addonManager.enableAddon(
                    addon,
                    onSuccess = { refreshCurrent() },
                    onError = { toast(getString(R.string.ella_addons_install_failed)); refreshCurrent() },
                )
            }
        }
        val privateLabel =
            if (installed.allowedInPrivateBrowsing) {
                R.string.ella_addons_private_off
            } else {
                R.string.ella_addons_private_on
            }
        actions += getString(privateLabel) to {
            val target =
                !installed.allowedInPrivateBrowsing &&
                    requireContext().settings.shouldAllowExtensionsInPrivateBrowsing()
            components.addonManager.setAddonAllowedInPrivateBrowsing(
                addon,
                target,
                onSuccess = { refreshCurrent() },
                onError = { toast(getString(R.string.ella_addons_install_failed)); refreshCurrent() },
            )
        }
        installed.optionsPageUrl?.let { url ->
            actions += getString(R.string.ella_addons_options) to {
                org.mozilla.focus.crash.EllaCrashLog.breadcrumb(
                    requireContext(),
                    "打开扩展设置页 inTab=${installed.openOptionsPageInTab}",
                )
                // 照正式版分流：openOptionsPageInTab=true 走真标签页并复用
                // 已有标签、跟随当前模式；false 走内部设置页完整承载
                // （EllaAddonInternalSettingsFragment）。
                if (installed.openOptionsPageInTab) {
                    val mode = requireContext().settings.ellaPrivacyMode
                    val existing =
                        components.store.state.tabs.firstOrNull {
                            it.content.url == url && it.content.private == mode
                        }
                    val tabId =
                        existing?.id
                            ?: components.tabsUseCases.addTab(
                                url = url,
                                source = SessionState.Source.Internal.Menu,
                                selectTab = true,
                                private = mode,
                            )
                    if (existing != null) components.tabsUseCases.selectTab(tabId)
                    components.appStore.dispatch(AppAction.OpenTab(tabId))
                } else {
                    parentFragmentManager
                        .beginTransaction()
                        .replace(
                            R.id.container,
                            EllaAddonInternalSettingsFragment.settings(addon.id, url),
                            EllaAddonInternalSettingsFragment.FRAGMENT_TAG,
                        )
                        .addToBackStack(null)
                        .commit()
                }
            }
        }
        actions += getString(R.string.ella_addons_uninstall) to {
            components.addonManager.uninstallAddon(
                    addon,
                    onSuccess = { refreshCurrent() },
                    onError = { _, _ -> toast(getString(R.string.ella_addons_install_failed)); refreshCurrent() },
                )
        }
        AlertDialog.Builder(requireContext())
            .setTitle(name)
            .setItems(actions.map { it.first }.toTypedArray()) { _, which -> actions[which].second() }
            .show()
    }

    private fun toast(message: String) {
        val ctx = context ?: return
        Toast.makeText(ctx, message, Toast.LENGTH_LONG).show()
    }
}
