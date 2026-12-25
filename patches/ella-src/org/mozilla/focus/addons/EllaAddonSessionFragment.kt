/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import androidx.fragment.app.Fragment
import mozilla.components.browser.state.action.ContentAction
import mozilla.components.browser.state.action.CustomTabListAction
import mozilla.components.browser.state.action.WebExtensionAction
import mozilla.components.browser.state.state.CustomTabSessionState
import mozilla.components.browser.state.state.EngineState
import mozilla.components.browser.state.state.SessionState
import mozilla.components.browser.state.state.content.DownloadState
import mozilla.components.browser.state.state.createCustomTab
import mozilla.components.browser.state.store.BrowserStore
import mozilla.components.concept.engine.EngineSession
import mozilla.components.concept.engine.EngineView
import mozilla.components.concept.fetch.Response
import mozilla.components.feature.prompts.PromptFeature
import mozilla.components.support.base.feature.ViewBoundFeatureWrapper
import org.mozilla.focus.ext.components

/**
 * 承载扩展 popup 的页面。照正式版 AddonPopupBaseFragment：popup 会话注册为
 * 自定义标签进 BrowserStore，PromptFeature 才能处理文件选择与权限提示；
 * 下载经 onExternalResource 写入该标签的 DownloadState。
 * 选项页已改真标签打开（阶段28），此处不再承载 options。
 */
class EllaAddonSessionFragment : Fragment(), EngineSession.Observer {

    private var engineView: EngineView? = null
    private var session: EngineSession? = null
    private var extensionId: String? = null
    private var storeRef: BrowserStore? = null
    private var customTabId: String? = null
    private val promptsFeature = ViewBoundFeatureWrapper<PromptFeature>()

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View {
        extensionId = requireArguments().getString(ARG_EXTENSION_ID)
        val components = requireContext().components
        val store = components.store
        storeRef = store
        session = extensionId?.let { store.state.extensions[it]?.popupSession }
        session?.register(this)
        val view = components.engine.createView(requireContext())
        engineView = view
        view.setActivityContext(requireActivity())
        session?.let { view.render(it) }
        return FrameLayout(requireContext()).apply { addView(view.asView()) }
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val engineSession = session ?: return
        val components = requireContext().components
        val customTab =
            createCustomTab(url = "", source = SessionState.Source.Internal.CustomTab)
                .copy(engineState = EngineState(engineSession))
        customTabId = customTab.id
        components.store.dispatch(
            CustomTabListAction.AddCustomTabAction(customTab as CustomTabSessionState),
        )
        promptsFeature.set(
            feature =
                PromptFeature(
                    fragment = this,
                    store = components.store,
                    customTabId = customTab.id,
                    fragmentManager = parentFragmentManager,
                    fileUploadsDirCleaner = components.fileUploadsDirCleaner,
                    onNeedToRequestPermissions = { permissions ->
                        @Suppress("DEPRECATION")
                        requestPermissions(permissions, REQUEST_CODE_PROMPT_PERMISSIONS)
                    },
                    tabsUseCases = components.tabsUseCases,
                ),
            owner = this,
            view = view,
        )
    }

    @Deprecated("Deprecated in Java")
    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<String>,
        grantResults: IntArray,
    ) {
        if (requestCode == REQUEST_CODE_PROMPT_PERMISSIONS) {
            promptsFeature.get()?.onPermissionsResult(permissions, grantResults)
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
        val tabId = customTabId ?: return
        val download =
            DownloadState(
                url,
                fileName,
                contentType,
                contentLength?.takeIf { it >= 0 },
                0,
                DownloadState.Status.INITIATED,
                userAgent,
                android.os.Environment.DIRECTORY_DOWNLOADS,
                private = isPrivate,
                skipConfirmation = skipConfirmation,
                openInApp = openInApp,
                response = response,
            )
        storeRef?.dispatch(ContentAction.UpdateDownloadAction(tabId, download))
    }

    override fun onDestroyView() {
        session?.unregister(this)
        engineView?.release()
        engineView?.setActivityContext(null)
        engineView = null
        val store = storeRef
        customTabId?.let { store?.dispatch(CustomTabListAction.RemoveCustomTabAction(it)) }
        customTabId = null
        extensionId?.let { id ->
            store?.dispatch(WebExtensionAction.UpdatePopupSessionAction(id, null, null))
        }
        session = null
        storeRef = null
        super.onDestroyView()
    }

    companion object {
        private const val ARG_EXTENSION_ID = "extensionId"
        private const val REQUEST_CODE_PROMPT_PERMISSIONS = 1

        fun popup(extensionId: String): EllaAddonSessionFragment =
            EllaAddonSessionFragment().apply {
                arguments = Bundle().apply { putString(ARG_EXTENSION_ID, extensionId) }
            }
    }
}
