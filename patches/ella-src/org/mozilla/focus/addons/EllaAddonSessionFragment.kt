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
import mozilla.components.browser.state.action.WebExtensionAction
import mozilla.components.concept.engine.EngineSession
import mozilla.components.concept.engine.EngineView
import org.mozilla.focus.ext.components

/** 承载扩展 popup / options 页 EngineSession 的薄页面。 */
class EllaAddonSessionFragment : Fragment() {

    private var engineView: EngineView? = null
    private var session: EngineSession? = null
    private var extensionId: String? = null
    private var isPopup: Boolean = false
    private var storeRef: mozilla.components.browser.state.store.BrowserStore? = null

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View {
        val args = requireArguments()
        extensionId = args.getString(ARG_EXTENSION_ID)
        isPopup = args.getBoolean(ARG_IS_POPUP)
        val optionsUrl = args.getString(ARG_OPTIONS_URL)
        val store = requireContext().components.store
        storeRef = store
        session =
            if (isPopup) {
                extensionId?.let { store.state.extensions[it]?.popupSession }
            } else {
                requireContext().components.engine.createSession(private = true).also { created ->
                    optionsUrl?.let { created.loadUrl(it) }
                }
            }
        val view = requireContext().components.engine.createView(requireContext())
        engineView = view
        view.setActivityContext(requireActivity())
        session?.let { view.render(it) }
        return FrameLayout(requireContext()).apply { addView(view.asView()) }
    }

    override fun onDestroyView() {
        engineView?.release()
        engineView?.setActivityContext(null)
        engineView = null
        val id = extensionId
        val store = storeRef
        if (id != null && store != null) {
            if (isPopup) {
                store.dispatch(WebExtensionAction.UpdatePopupSessionAction(id, null, null))
            } else {
                store.dispatch(WebExtensionAction.ClearOptionsPageSession(id))
                session?.close()
            }
        }
        session = null
        storeRef = null
        super.onDestroyView()
    }

    companion object {
        private const val ARG_EXTENSION_ID = "extensionId"
        private const val ARG_IS_POPUP = "isPopup"
        private const val ARG_OPTIONS_URL = "optionsUrl"

        fun popup(extensionId: String): EllaAddonSessionFragment =
            EllaAddonSessionFragment().apply {
                arguments =
                    Bundle().apply {
                        putString(ARG_EXTENSION_ID, extensionId)
                        putBoolean(ARG_IS_POPUP, true)
                    }
            }

        fun options(extensionId: String, url: String): EllaAddonSessionFragment =
            EllaAddonSessionFragment().apply {
                arguments =
                    Bundle().apply {
                        putString(ARG_EXTENSION_ID, extensionId)
                        putBoolean(ARG_IS_POPUP, false)
                        putString(ARG_OPTIONS_URL, url)
                    }
            }
    }
}
