/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import mozilla.components.browser.state.action.WebExtensionAction
import mozilla.components.concept.engine.EngineView
import mozilla.components.lib.state.ext.consumeFrom
import org.mozilla.focus.ext.components

/**
 * 扩展 action popup 承载，移植自正式版 WebExtensionActionPopupFragment
 * （FIREFOX_162_0_2_RELEASE）：会话从 store 取、消费后清 popupSession，
 * 完整接线在 EllaAddonPopupBaseFragment。
 */
class EllaWebExtensionActionPopupFragment : EllaAddonPopupBaseFragment() {

    private var engineView: EngineView? = null
    private var sessionConsumed: Boolean = false

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View {
        val extensionId = requireArguments().getString(ARG_EXTENSION_ID)
        requireContext().components.store.state.extensions[extensionId]?.popupSession?.let {
            initializeSession(it)
        }
        val view = requireContext().components.engine.createView(requireContext())
        engineView = view
        view.setActivityContext(requireActivity())
        return FrameLayout(requireContext()).apply { addView(view.asView()) }
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val extensionId = requireArguments().getString(ARG_EXTENSION_ID) ?: return
        val store = requireContext().components.store
        val popupSession = engineSession
        if (popupSession != null) {
            engineView?.render(popupSession)
            consumePopupSession(extensionId)
        } else {
            consumeFrom(store) { state ->
                state.extensions[extensionId]?.let { extState ->
                    val session = extState.popupSession
                    if (session != null) {
                        initializeSession(session)
                        engineView?.render(session)
                        session.register(this)
                        consumePopupSession(extensionId)
                    } else if (sessionConsumed) {
                        parentFragmentManager.popBackStack()
                    }
                }
            }
        }
    }

    override fun onDestroyView() {
        engineView?.release()
        engineView?.setActivityContext(null)
        engineView = null
        super.onDestroyView()
    }

    private fun consumePopupSession(extensionId: String) {
        requireContext().components.store.dispatch(
            WebExtensionAction.UpdatePopupSessionAction(extensionId, popupSession = null),
        )
        sessionConsumed = true
    }

    companion object {
        const val FRAGMENT_TAG = "ella-addon-popup"
        private const val ARG_EXTENSION_ID = "extensionId"

        fun popup(extensionId: String): EllaWebExtensionActionPopupFragment =
            EllaWebExtensionActionPopupFragment().apply {
                arguments = Bundle().apply { putString(ARG_EXTENSION_ID, extensionId) }
            }
    }
}
