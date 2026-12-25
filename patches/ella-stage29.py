#!/usr/bin/env python3
"""Ella 阶段29：浏览页返回删标签后跳首页标签闪退根源修复。

BrowserFragment.erase() 删当前标签后 NavigateUp(selectedTabId) 没带
isHome，剩下首页标签时跳进 about:home 空白浏览页闪退。主界面返回
已带 isHome（阶段18），这条路径补齐同一判断。
"""
import pathlib

ROOT = pathlib.Path.cwd()
KT = ROOT / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


patch(
    KT / "fragment/BrowserFragment.kt",
    """            requireComponents.tabsUseCases.removeTab(tab.id)
            requireComponents.appStore.dispatch(AppAction.NavigateUp(requireComponents.store.state.selectedTabId))""",
    """            requireComponents.tabsUseCases.removeTab(tab.id)
            val selectedTabId = requireComponents.store.state.selectedTabId
            requireComponents.appStore.dispatch(
                AppAction.NavigateUp(
                    selectedTabId,
                    org.mozilla.focus.tabs.EllaHomeTab.isHome(
                        requireComponents.store.state.tabs.firstOrNull { it.id == selectedTabId },
                    ),
                ),
            )""",
    "erase 返回带 isHome",
)
print("阶段29补丁完成：返回首页标签不闪退")
