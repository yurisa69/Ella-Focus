#!/usr/bin/env python3
"""Ella 阶段28：扩展设置页按正式版口径。

runtime.openOptionsPage 触发的选项页此前走自写薄页面（固定隐私分区、
返回销毁取上下文闪退）。改为与扩展管理页一致：真标签页打开、跟随
当前普通/隐私模式、文件选择下载权限提示全套。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
KT = FOCUS / "app/src/main/java/org/mozilla/focus"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


main = KT / "activity/MainActivity.kt"
patch(
    main,
    """            mozilla.components.support.webextensions.WebExtensionOptionsPageObserver(components.store, { page ->
                val extensionId =
                    components.store.state.extensions.values
                        .firstOrNull { it.activeOptionsPage == page }
                        ?.id
                if (extensionId != null) {
                    supportFragmentManager
                        .beginTransaction()
                        .replace(
                            R.id.container,
                            org.mozilla.focus.addons.EllaAddonSessionFragment.options(extensionId, page.url),
                        )
                        .addToBackStack(null)
                        .commit()
                }
            })""",
    """            mozilla.components.support.webextensions.WebExtensionOptionsPageObserver(components.store, { page ->
                // Ella：选项页在真标签页打开并跟随当前模式（同正式版），
                // 不走薄页面、不强制隐私分区。
                val mode = components.settings.ellaPrivacyMode
                val existing =
                    components.store.state.tabs.firstOrNull {
                        it.content.url == page.url && it.content.private == mode
                    }
                val tabId =
                    existing?.id
                        ?: components.tabsUseCases.addTab(
                            url = page.url,
                            source = mozilla.components.browser.state.state.SessionState.Source.Internal.Menu,
                            selectTab = true,
                            private = mode,
                        )
                if (existing != null) components.tabsUseCases.selectTab(tabId)
                components.appStore.dispatch(
                    org.mozilla.focus.state.AppAction.OpenTab(tabId),
                )
            })""",
    "选项页真标签跟随模式",
)
print("阶段28补丁完成：扩展设置页正式版口径")
