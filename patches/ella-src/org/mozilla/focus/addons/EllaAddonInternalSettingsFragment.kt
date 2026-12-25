/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import mozilla.components.concept.engine.EngineView
import org.mozilla.focus.ext.components

/**
 * 扩展内部设置页承载（openOptionsPageInTab=false 时），移植自正式版
 * AddonInternalSettingsFragment（FIREFOX_162_0_2_RELEASE）：自建会话
 * 跟随当前普通/隐私模式，返回先走页面历史、无历史回上一页。
 * openOptionsPageInTab=true 的扩展（如篡改猴）走真标签页，不进这里。
 */
class EllaAddonInternalSettingsFragment : EllaAddonPopupBaseFragment() {

    private var engineView: EngineView? = null

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View {
        initializeSession()
        val view = requireContext().components.engine.createView(requireContext())
        engineView = view
        view.setActivityContext(requireActivity())
        return FrameLayout(requireContext()).apply { addView(view.asView()) }
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val url = requireArguments().getString(ARG_OPTIONS_URL)
        val session = engineSession
        if (url != null && session != null) {
            engineView?.render(session)
            session.loadUrl(url)
        } else {
            parentFragmentManager.popBackStack()
        }
    }

    override fun onDestroyView() {
        engineView?.release()
        engineView?.setActivityContext(null)
        engineView = null
        super.onDestroyView()
    }

    companion object {
        const val FRAGMENT_TAG = "ella-addon-settings"
        private const val ARG_EXTENSION_ID = "extensionId"
        private const val ARG_OPTIONS_URL = "optionsUrl"

        fun settings(extensionId: String, url: String): EllaAddonInternalSettingsFragment =
            EllaAddonInternalSettingsFragment().apply {
                arguments =
                    Bundle().apply {
                        putString(ARG_EXTENSION_ID, extensionId)
                        putString(ARG_OPTIONS_URL, url)
                    }
            }
    }
}
