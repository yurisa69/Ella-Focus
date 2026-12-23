#!/usr/bin/env python3
"""Ella 阶段19：历史移首页三点、删首页帮助。

- 历史入口从设置首页移到首页三点菜单，放在书签上方，
  菜单文案改「历史」（只改这一处，历史页内标题仍「历史记录」）；
  从首页直达带 fromHome，返回直达首页（同书签/扩展）。
- 设置首页移除历史入口，历史页面本身保留。
- 首页三点顶部帮助彻底删除：菜单项、HomeMenuItem.Help、
  分发与 openHelpPage 全删。menu_help 文案与 HELP_URL 仍被
  设置「关于」页帮助入口使用，不在本次范围，保留不删。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


def kt(r):
    return FOCUS / "app/src/main/java/org/mozilla/focus" / r


# 1. HomeMenuItem：删 Help，加 History（书签上方）。
patch(
    kt("menu/home/HomeMenuItem.kt"),
    """    /** Menu item for the help screen. */
    object Help : HomeMenuItem()

    /** Menu item for the bookmarks screen. */""",
    """    /** Menu item for the history screen. */
    object History : HomeMenuItem()

    /** Menu item for the bookmarks screen. */""",
    "HomeMenuItem 删Help加History",
)

# 2. HomeMenu：删帮助项，加历史项，顺序历史/书签/扩展/设置。
patch(
    kt("menu/home/HomeMenu.kt"),
    """    val help =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.menu_help)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_help_circle_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Help),
        )

    val bookmarks =""",
    """    val history =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.ella_history_title)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_history_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.History),
        )

    val bookmarks =""",
    "HomeMenu 删帮助加历史",
)
patch(
    kt("menu/home/HomeMenu.kt"),
    "    return listOf(MenuItemsGroup.Row(HOME_GROUP_ID, listOf(help, bookmarks, addons, settings)))",
    "    return listOf(MenuItemsGroup.Row(HOME_GROUP_ID, listOf(history, bookmarks, addons, settings)))",
    "HomeMenu 顺序历史书签扩展设置",
)

# 3. UrlInputFragment：删帮助分发与 openHelpPage，加历史直达。
patch(
    kt("fragment/UrlInputFragment.kt"),
    """            is HomeMenuItem.Help -> openHelpPage()
            is HomeMenuItem.Bookmarks -> openBookmarksPage()""",
    """            is HomeMenuItem.History -> openHistoryPage()
            is HomeMenuItem.Bookmarks -> openBookmarksPage()""",
    "UrlInputFragment 删帮助分发加历史",
)
patch(
    kt("fragment/UrlInputFragment.kt"),
    """    private fun openHelpPage() {
        requireComponents.tabsUseCases.addTab(
            SupportUtils.HELP_URL,
            source = SessionState.Source.Internal.Menu,
            private = true,
        )
    }

    private fun openSettingsPage() {""",
    """    private fun openHistoryPage() {
        requireComponents.appStore.dispatch(
            AppAction.OpenSettings(page = Screen.Settings.Page.History, fromHome = true),
        )
    }

    private fun openSettingsPage() {""",
    "UrlInputFragment 删openHelpPage加openHistoryPage",
)
# SupportUtils 在本文件只剩帮助一处引用，一并删 import。
if "SupportUtils" not in kt("fragment/UrlInputFragment.kt").read_text().replace(
    "import org.mozilla.focus.utils.SupportUtils\n", ""
):
    patch(
        kt("fragment/UrlInputFragment.kt"),
        "import org.mozilla.focus.utils.SupportUtils\n",
        "",
        "UrlInputFragment 删SupportUtils import",
    )

# 4. 返回直达：fromHome 历史页同样直达首页。
patch(
    kt("state/AppReducer.kt"),
    """                    currentScreen.fromHome &&
                        (currentScreen.page == Screen.Settings.Page.Addons ||
                            currentScreen.page == Screen.Settings.Page.Bookmarks) ->""",
    """                    currentScreen.fromHome &&
                        (currentScreen.page == Screen.Settings.Page.Addons ||
                            currentScreen.page == Screen.Settings.Page.Bookmarks ||
                            currentScreen.page == Screen.Settings.Page.History) ->""",
    "navigateUp 历史直达首页",
)

# 5. 设置首页移除历史入口，页面保留。
patch(
    kt("settings/SettingsScreen.kt"),
    """        SettingItem(
            title = R.string.ella_history_title,
            summary = stringResource(id = R.string.ella_history_summary),
            onClick = { onSettingClick(Screen.Settings.Page.History) },
        )
""",
    "",
    "设置首页移除历史入口",
)

# 6. 菜单文案改「历史」，只改这一处（历史页内标题不动）。
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    '<string name="ella_history_title">历史记录</string>',
    '<string name="ella_history_title">历史</string>',
    "历史文案改名",
)

# 收尾断言：帮助链零残留、历史接线齐。
for token, path in [
    ("HomeMenuItem.History", kt("menu/home/HomeMenu.kt")),
    ("openHistoryPage", kt("fragment/UrlInputFragment.kt")),
    ("Page.History", kt("state/AppReducer.kt")),
]:
    assert token in path.read_text(), token
for token, path in [
    ("HomeMenuItem.Help", kt("menu/home/HomeMenu.kt")),
    ("object Help", kt("menu/home/HomeMenuItem.kt")),
    ("openHelpPage", kt("fragment/UrlInputFragment.kt")),
    ("Page.History", kt("settings/SettingsScreen.kt")),
]:
    assert token not in path.read_text(), token
print("阶段19补丁完成：历史移首页三点、帮助删干净")
