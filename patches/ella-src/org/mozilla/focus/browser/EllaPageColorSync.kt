/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.browser

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.Drawable
import android.util.Log
import android.view.View
import androidx.core.view.WindowInsetsControllerCompat
import androidx.fragment.app.Fragment
import androidx.fragment.app.FragmentActivity
import androidx.fragment.app.FragmentManager
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import org.json.JSONObject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import mozilla.components.browser.state.store.BrowserStore
import mozilla.components.lib.state.ext.flow
import org.mozilla.geckoview.GeckoResult
import org.mozilla.focus.components.EngineProvider
import org.mozilla.geckoview.WebExtension
import org.mozilla.focus.fragment.BrowserFragment

/**
 * Syncs the Android bottom system-bar area with the visible page's effective
 * bottom background. Non-browser screens keep their original theme colors.
 */
@Suppress("DEPRECATION")
object EllaPageColorSync {
    private const val TAG = "EllaPageColorSync"
    private const val EXTENSION_ID = "ella-page-color@ella.browser"
    private const val EXTENSION_URI = "resource://android/assets/ella-page-color/"
    private const val NATIVE_APP = "ellaPageColor"

    private data class PageColor(val url: String, val color: Int)

    private val pageColor = MutableStateFlow<PageColor?>(null)
    @Volatile private var initialized = false

    fun initialize(context: Context, store: BrowserStore) {
        if (initialized) return
        initialized = true

        val runtime = EngineProvider.getOrCreateRuntime(context.applicationContext)
        runtime.webExtensionController
            .ensureBuiltIn(EXTENSION_URI, EXTENSION_ID)
            .then(
                { extension ->
                    extension?.setMessageDelegate(
                        object : WebExtension.MessageDelegate {
                            override fun onMessage(
                                nativeApp: String,
                                message: Any,
                                sender: WebExtension.MessageSender,
                            ): GeckoResult<Any>? {
                                if (nativeApp != NATIVE_APP) return null
                                val payload = message as? JSONObject ?: return null
                                val url = payload.optString("url")
                                val colorValue = payload.optString("color")
                                if (!url.startsWith("https://") && !url.startsWith("http://")) {
                                    return null
                                }
                                if (!colorValue.matches(Regex("^#[0-9A-Fa-f]{6}$"))) {
                                    return null
                                }

                                val selectedUrl =
                                    store.state.tabs
                                        .firstOrNull { it.id == store.state.selectedTabId }
                                        ?.content?.url
                                if (selectedUrl != url) return null

                                pageColor.value = PageColor(url, Color.parseColor(colorValue))
                                return null
                            }
                        },
                        NATIVE_APP,
                    )
                    extension?.let { runtime.webExtensionController.setAllowedInPrivateBrowsing(it, true) }
                    GeckoResult<Void>()
                },
                { error ->
                    Log.e(TAG, "Unable to install the built-in page color extension", error)
                    GeckoResult<Void>()
                },
            )
    }

    fun attach(activity: FragmentActivity, store: BrowserStore) {
        val content = activity.findViewById<View>(android.R.id.content) ?: return
        val originalNavigationBarColor = activity.window.navigationBarColor
        val originalLightNavigationBars =
            WindowInsetsControllerCompat(activity.window, activity.window.decorView)
                .isAppearanceLightNavigationBars
        val originalBackground: Drawable? =
            content.background?.constantState?.newDrawable(activity.resources)?.mutate()

        fun update() {
            val browserVisible =
                activity.supportFragmentManager.fragments.any {
                    it is BrowserFragment && it.isVisible
                }
            val selectedUrl =
                store.state.tabs
                    .firstOrNull { it.id == store.state.selectedTabId }
                    ?.content?.url
            val current = pageColor.value?.takeIf {
                browserVisible && it.url == selectedUrl
            }

            if (current != null) {
                content.setBackgroundColor(current.color)
                activity.window.navigationBarColor = current.color
                WindowInsetsControllerCompat(activity.window, activity.window.decorView)
                    .isAppearanceLightNavigationBars = isLightColor(current.color)
            } else {
                content.background = originalBackground
                activity.window.navigationBarColor = originalNavigationBarColor
                WindowInsetsControllerCompat(activity.window, activity.window.decorView)
                    .isAppearanceLightNavigationBars = originalLightNavigationBars
            }
        }

        activity.lifecycleScope.launch {
            activity.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
                pageColor.collect { update() }
            }
        }
        activity.lifecycleScope.launch {
            activity.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
                store.flow()
                    .map { it.selectedTabId }
                    .distinctUntilChanged()
                    .collect {
                        pageColor.value = null
                        update()
                    }
            }
        }

        activity.supportFragmentManager.registerFragmentLifecycleCallbacks(
            object : FragmentManager.FragmentLifecycleCallbacks() {
                override fun onFragmentResumed(
                    fm: FragmentManager,
                    fragment: Fragment,
                ) {
                    update()
                }
            },
            true,
        )
    }

    private fun isLightColor(color: Int): Boolean {
        fun linear(channel: Int): Double {
            val value = channel / 255.0
            return if (value <= 0.04045) value / 12.92 else Math.pow((value + 0.055) / 1.055, 2.4)
        }
        val luminance =
            0.2126 * linear(Color.red(color)) +
                0.7152 * linear(Color.green(color)) +
                0.0722 * linear(Color.blue(color))
        return luminance > 0.5
    }
}
