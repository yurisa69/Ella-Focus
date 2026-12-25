#!/usr/bin/env python3
"""Ella 阶段31：普通模式多标签返回不走 Focus erase 删标签。

Focus 原生返回无历史时 erase() 删当前标签，普通模式多标签下删标签
与界面切换竞态闪退（篡改猴设置页手势返回）。普通模式且标签数 > 1
时保留标签，切回首页标签/上一标签并显示对应界面；隐私模式保持
原 erase 清除语义。页面历史仍由 sessionFeature.goBack 先处理。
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
    """        } else if (sessionFeature.get()?.onBackPressed() == true) {
            return true
        } else if (tab.source is SessionState.Source.Internal.TextSelection) {""",
    """        } else if (sessionFeature.get()?.onBackPressed() == true) {
            return true
        } else if (
            !tab.content.private &&
                tab.source !is SessionState.Source.External &&
                !tab.isCustomTab() &&
                requireComponents.store.state.tabs.size > 1
        ) {
            // Ella：普通模式多标签返回保留标签，切回首页/上一标签，
            // 不走 erase 删标签竞态。隐私模式仍走下方 erase 清除。
            val tabs = requireComponents.store.state.tabs
            val target =
                tabs.firstOrNull { org.mozilla.focus.tabs.EllaHomeTab.isHome(it) && it.id != tab.id }
                    ?: tabs.lastOrNull { it.id != tab.id }
            if (target != null) {
                requireComponents.tabsUseCases.selectTab(target.id)
                requireComponents.appStore.dispatch(
                    AppAction.NavigateUp(
                        target.id,
                        org.mozilla.focus.tabs.EllaHomeTab.isHome(target),
                    ),
                )
                return true
            }
            erase()
            return true
        } else if (tab.source is SessionState.Source.Internal.TextSelection) {""",
    "普通模式多标签返回保留标签",
)
print("阶段31补丁完成：普通模式返回不删标签")
