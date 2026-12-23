#!/usr/bin/env python3
"""Ella 阶段18：首页三点加扩展，扩展/书签返回直达首页。

- 首页三点菜单已有书签（阶段6），本阶段照同款加扩展项；
  从首页直达扩展/书签时 OpenSettings 带 fromHome 标记。
- 返回根源：NavigateUp 不判断选中标签是不是 about:home 首页标签，
  退出设置无条件进 Screen.Browser 渲染哨兵网址成空白页。
  本阶段 NavigateUp 带 isHome，首页标签时回 Screen.Home(tabId)；
  fromHome 的扩展/书签页返回直达首页，不经设置首页。
  从设置里进扩展/书签仍回设置首页，普通网页返回仍回网页。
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


# 1. 首页三点菜单加扩展项（书签阶段6已有，核对顺序：帮助/书签/扩展/设置）。
patch(
    kt("menu/home/HomeMenuItem.kt"),
    """    /** Menu item for the bookmarks screen. */
    object Bookmarks : HomeMenuItem()""",
    """    /** Menu item for the bookmarks screen. */
    object Bookmarks : HomeMenuItem()

    /** Menu item for the addons screen. */
    object Addons : HomeMenuItem()""",
    "HomeMenuItem Addons",
)
patch(
    kt("menu/home/HomeMenu.kt"),
    """    val settings =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.menu_settings)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_settings_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Settings),
        )

    return listOf(MenuItemsGroup.Row(HOME_GROUP_ID, listOf(help, bookmarks, settings)))""",
    """    val addons =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.ella_addons_title)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_extension_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Addons),
        )

    val settings =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.menu_settings)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_settings_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Settings),
        )

    return listOf(MenuItemsGroup.Row(HOME_GROUP_ID, listOf(help, bookmarks, addons, settings)))""",
    "HomeMenu 扩展项",
)

# 2. OpenSettings / Screen.Settings 带 fromHome 标记（首页直达）。
patch(
    kt("state/AppAction.kt"),
    "    data class OpenSettings(val page: Screen.Settings.Page) : AppAction()",
    """    data class OpenSettings(
        val page: Screen.Settings.Page,
        // Ella：从首页三点直达扩展/书签，返回直达首页不经设置首页。
        val fromHome: Boolean = false,
    ) : AppAction()""",
    "OpenSettings fromHome",
)
patch(
    kt("state/AppState.kt"),
    "    data class Settings(val page: Page = Page.Start) : Screen() {",
    """    data class Settings(
        val page: Page = Page.Start,
        // Ella：从首页直达扩展/书签的标记，返回时直达首页。
        val fromHome: Boolean = false,
    ) : Screen() {""",
    "Screen.Settings fromHome",
)
patch(
    kt("state/AppReducer.kt"),
    "    return state.copy(screen = Screen.Settings(page = action.page))",
    "    return state.copy(screen = Screen.Settings(page = action.page, fromHome = action.fromHome))",
    "openSettings fromHome",
)

# 3. 首页分发：书签/扩展都带 fromHome。
patch(
    kt("fragment/UrlInputFragment.kt"),
    "            is HomeMenuItem.Bookmarks -> openBookmarksPage()",
    """            is HomeMenuItem.Bookmarks -> openBookmarksPage()
            is HomeMenuItem.Addons -> openAddonsPage()""",
    "UrlInputFragment 首页扩展分发",
)
patch(
    kt("fragment/UrlInputFragment.kt"),
    """    private fun openBookmarksPage() {
        requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks))
    }
""",
    """    private fun openBookmarksPage() {
        requireComponents.appStore.dispatch(
            AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks, fromHome = true),
        )
    }

    private fun openAddonsPage() {
        requireComponents.appStore.dispatch(
            AppAction.OpenSettings(page = Screen.Settings.Page.Addons, fromHome = true),
        )
    }
""",
    "UrlInputFragment openAddonsPage",
)

# 4. NavigateUp 带 isHome，派发处按选中标签网址算。
patch(
    kt("state/AppAction.kt"),
    "    data class NavigateUp(val tabId: String? = null) : AppAction()",
    """    data class NavigateUp(
        val tabId: String? = null,
        // Ella：选中标签是 about:home 首页标签时，返回回首页界面不进空白浏览页。
        val isHome: Boolean = false,
    ) : AppAction()""",
    "NavigateUp isHome",
)
_is_home_expr = (
    "org.mozilla.focus.tabs.EllaHomeTab.isHome(\n"
    "                        components.store.state.tabs.firstOrNull { it.id == selectedTabId },\n"
    "                    )"
)
patch(
    kt("activity/MainActivity.kt"),
    "            appStore.dispatch(AppAction.NavigateUp(selectedTabId))",
    "            appStore.dispatch(AppAction.NavigateUp(selectedTabId, " + _is_home_expr + "))",
    "MainActivity 返回 isHome",
)
patch(
    kt("activity/MainActivity.kt"),
    "            components.appStore.dispatch(AppAction.NavigateUp(selectedTabId))",
    "            components.appStore.dispatch(AppAction.NavigateUp(selectedTabId, " + _is_home_expr + "))",
    "MainActivity 上级 isHome",
)
# 后台恢复重派发时保留 fromHome，不丢直达标记。
patch(
    kt("activity/MainActivity.kt"),
    "                is Screen.Settings -> components.appStore.dispatch(AppAction.OpenSettings(page = currentScreen.page))",
    """                is Screen.Settings ->
                    components.appStore.dispatch(
                        AppAction.OpenSettings(page = currentScreen.page, fromHome = currentScreen.fromHome),
                    )""",
    "MainActivity 恢复保留 fromHome",
)

# 5. navigateUp：首页标签回首页界面；fromHome 扩展/书签直达首页。
patch(
    kt("state/AppReducer.kt"),
    """            is Screen.Browser ->
                if (action.tabId != null) {
                    Screen.Browser(action.tabId, false)
                } else {
                    Screen.Home()
                }""",
    """            is Screen.Browser ->
                when {
                    // Ella：首页标签不进浏览页（about:home 空白页），回首页界面。
                    action.isHome -> Screen.Home(tabId = action.tabId)
                    action.tabId != null -> Screen.Browser(action.tabId, false)
                    else -> Screen.Home()
                }""",
    "navigateUp 浏览页首页判断",
)
patch(
    kt("state/AppReducer.kt"),
    """            is Screen.Settings -> {
                if (currentScreen.page == Screen.Settings.Page.Start) {
                    if (action.tabId != null) Screen.Browser(action.tabId, false) else Screen.Home()
                } else {
                    val parentPage = settingsParentMap[currentScreen.page] ?: Screen.Settings.Page.Start
                    Screen.Settings(parentPage)
                }
            }""",
    """            is Screen.Settings -> {
                when {
                    // Ella：从首页直达扩展/书签，返回直达首页不经设置首页。
                    currentScreen.fromHome &&
                        (currentScreen.page == Screen.Settings.Page.Addons ||
                            currentScreen.page == Screen.Settings.Page.Bookmarks) ->
                        Screen.Home(tabId = action.tabId)

                    currentScreen.page == Screen.Settings.Page.Start ->
                        when {
                            action.isHome -> Screen.Home(tabId = action.tabId)
                            action.tabId != null -> Screen.Browser(action.tabId, false)
                            else -> Screen.Home()
                        }

                    else -> {
                        val parentPage =
                            settingsParentMap[currentScreen.page] ?: Screen.Settings.Page.Start
                        Screen.Settings(parentPage)
                    }
                }
            }""",
    "navigateUp 设置首页判断与直达",
)

# 收尾断言
for token, path in [
    ("HomeMenuItem.Addons", kt("menu/home/HomeMenu.kt")),
    ("fromHome = true", kt("fragment/UrlInputFragment.kt")),
    ("isHome", kt("state/AppReducer.kt")),
    ("EllaHomeTab.isHome", kt("activity/MainActivity.kt")),
]:
    assert token in path.read_text(), token
print("阶段18补丁完成：首页三点扩展+返回直达首页")

# 6. 设置首页移除扩展/书签入口（只放首页三点），页面本身保留。
patch(
    kt("settings/SettingsScreen.kt"),
    """        SettingItem(
            title = R.string.ella_addons_title,
            summary = stringResource(id = R.string.ella_addons_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Addons) },
        )
        SettingItem(
            title = R.string.ella_bookmarks_title,
            summary = stringResource(id = R.string.ella_bookmarks_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Bookmarks) },
        )
""",
    "",
    "设置首页移除扩展书签入口",
)
assert "Page.Addons" not in kt("settings/SettingsScreen.kt").read_text()
assert "Page.Bookmarks" not in kt("settings/SettingsScreen.kt").read_text()
print("补丁OK 设置首页无扩展书签入口")
