/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.tabs

import mozilla.components.browser.state.state.TabSessionState
import org.mozilla.focus.Components

/**
 * Ella 首页标签（照安卓 Brave 新标签方式）：首页是真标签的内容，
 * 用火狐正式版现成的 about:home 哨兵网址标记。点添加立刻建真标签、
 * 计数当场 +1；首页搜索在本标签内导航不新建；关闭全部后自动补
 * 一个首页标签。模式由双模式中心逻辑按高级开关决定。
 */
object EllaHomeTab {
    const val HOME_URL = "about:home"
    const val HOME_TITLE = "打开新的标签页"

    fun isHome(tab: TabSessionState?): Boolean = tab?.content?.url == HOME_URL

    fun isHomeUrl(url: String?): Boolean = url == HOME_URL

    /** 新建一个首页标签并选中，返回标签 id。 */
    fun addHomeTab(components: Components): String =
        components.tabsUseCases.addTab(
            url = HOME_URL,
            title = HOME_TITLE,
            selectTab = true,
            startLoading = true,
            private = true,
        )

    /** 无标签时补一个首页标签（冷启动、关闭全部、清除全部后）。 */
    fun ensureHomeTab(components: Components) {
        if (components.store.state.tabs.isEmpty()) {
            addHomeTab(components)
        }
    }
}
