#!/usr/bin/env python3
"""Ella 阶段31：扩展页（篡改猴设置）手势返回闪退。

首页标签固定 private=true。普通模式删掉扩展页标签时，找不到同模式
标签可选，selectedTabId 变空；隐私模式能选中首页，所以正常。
扩展页改为：先选中首页标签，再删扩展页标签。
"""
import pathlib

p = pathlib.Path.cwd() / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus/fragment/BrowserFragment.kt"
s = p.read_text()

old = """    fun erase(shouldEraseAllTabs: Boolean = false) {
        if (shouldEraseAllTabs) {
"""
new = """    fun erase(shouldEraseAllTabs: Boolean = false) {
        if (!shouldEraseAllTabs && tab.content.url.startsWith("moz-extension://")) {
            val leavingId = tab.id
            val homeId =
                requireComponents.store.state.tabs
                    .firstOrNull { org.mozilla.focus.tabs.EllaHomeTab.isHome(it) }
                    ?.id
                    ?.also { requireComponents.tabsUseCases.selectTab(it) }
                    ?: org.mozilla.focus.tabs.EllaHomeTab.addHomeTab(requireComponents)
            requireComponents.tabsUseCases.removeTab(leavingId)
            requireComponents.appStore.dispatch(AppAction.NavigateUp(homeId, true))
            return
        }
        if (shouldEraseAllTabs) {
"""
assert s.count(old) == 1, ("erase 锚点", s.count(old))
p.write_text(s.replace(old, new))
print("阶段31补丁完成：扩展页返回")
