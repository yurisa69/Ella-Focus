#!/usr/bin/env python3
"""Ella 阶段30：正式版扩展完整承载移植，删自写薄页面。

popup 走 EllaWebExtensionActionPopupFragment、runtime 选项页走
EllaAddonInternalSettingsFragment，两者共用 EllaAddonPopupBaseFragment
（移植自正式版 AddonPopupBaseFragment 162.0.2）。锚点对阶段3/28
改过的现写法。
"""
import pathlib

ROOT = pathlib.Path.cwd()
KT = ROOT / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


main = KT / "activity/MainActivity.kt"
# 1. popup 观察者换正式版承载 fragment 并带 tag（返回分发要用）。
patch(
    main,
    """                supportFragmentManager
                    .beginTransaction()
                    .replace(
                        R.id.container,
                        org.mozilla.focus.addons.EllaAddonSessionFragment.popup(state.id),
                    )
                    .addToBackStack(null)
                    .commit()""",
    """                supportFragmentManager
                    .beginTransaction()
                    .replace(
                        R.id.container,
                        org.mozilla.focus.addons.EllaWebExtensionActionPopupFragment.popup(state.id),
                        org.mozilla.focus.addons.EllaWebExtensionActionPopupFragment.FRAGMENT_TAG,
                    )
                    .addToBackStack(null)
                    .commit()""",
    "popup 正式版承载",
)
# 2. runtime 选项页：照正式版走内部设置页承载，不走真标签。
patch(
    main,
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
    """            mozilla.components.support.webextensions.WebExtensionOptionsPageObserver(components.store, { page ->
                // Ella：照正式版，runtime 选项页走内部设置页完整承载。
                val extensionId =
                    components.store.state.extensions.values
                        .firstOrNull { it.activeOptionsPage == page }
                        ?.id
                if (extensionId != null && !supportFragmentManager.isStateSaved) {
                    supportFragmentManager
                        .beginTransaction()
                        .replace(
                            R.id.container,
                            org.mozilla.focus.addons.EllaAddonInternalSettingsFragment
                                .settings(extensionId, page.url),
                            org.mozilla.focus.addons.EllaAddonInternalSettingsFragment.FRAGMENT_TAG,
                        )
                        .addToBackStack(null)
                        .commit()
                }
            })""",
    "runtime 选项页内部承载",
)
# 3. 返回分发：popup/内部设置页先走页面历史，无历史弹出回上一页。
# 锚点带 handleBackPressed 上下文唯一匹配（裸锚点行在 onPause 也出现，
# 此前 patch_first 误插进 onPause 带 return 跳过 super.onPause）。
patch(
    main,
    """    private fun handleBackPressed() {
        val fragmentManager = supportFragmentManager

        val urlInputFragment = fragmentManager.findFragmentByTag(UrlInputFragment.FRAGMENT_TAG) as UrlInputFragment?""",
    """    private fun handleBackPressed() {
        val fragmentManager = supportFragmentManager

        val addonFragment =
            fragmentManager.findFragmentByTag(
                org.mozilla.focus.addons.EllaWebExtensionActionPopupFragment.FRAGMENT_TAG,
            ) as org.mozilla.focus.addons.EllaAddonPopupBaseFragment?
                ?: fragmentManager.findFragmentByTag(
                    org.mozilla.focus.addons.EllaAddonInternalSettingsFragment.FRAGMENT_TAG,
                ) as org.mozilla.focus.addons.EllaAddonPopupBaseFragment?
        if (addonFragment != null && addonFragment.isVisible) {
            if (!addonFragment.onBackPressed()) {
                fragmentManager.popBackStack()
            }
            return
        }

        val urlInputFragment = fragmentManager.findFragmentByTag(UrlInputFragment.FRAGMENT_TAG) as UrlInputFragment?""",
    "扩展承载返回分发",
)
assert "EllaAddonSessionFragment" not in main.read_text(), "薄页面残留"
print("阶段30补丁完成：正式版扩展完整承载")
