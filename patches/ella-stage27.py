#!/usr/bin/env python3
"""Ella 阶段27：浏览器菜单书签/扩展返回直达原页面。

首页三点直达带 fromHome 标记返回直达首页；浏览器菜单书签/扩展没带，
返回落设置首页。给浏览器菜单也带标记，返回按当前标签直达：
首页标签回首页，网页标签回原网页。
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


middleware = KT / "menu/MenuMiddleware.kt"
patch(
    middleware,
    "            is ToolbarMenu.Item.Addons -> appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Addons))\n",
    "            is ToolbarMenu.Item.Addons ->\n"
    "                appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Addons, fromHome = true))\n",
    "浏览器菜单扩展直达标记",
)
patch(
    middleware,
    "                appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks))\n",
    "                appStore.dispatch(\n"
    "                    AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks, fromHome = true)\n"
    "                )\n",
    "浏览器菜单书签直达标记",
)
patch(
    KT / "state/AppReducer.kt",
    """                    currentScreen.fromHome &&
                        (currentScreen.page == Screen.Settings.Page.Addons ||
                            currentScreen.page == Screen.Settings.Page.Bookmarks ||
                            currentScreen.page == Screen.Settings.Page.History) ->
                        Screen.Home(tabId = action.tabId)
""",
    """                    currentScreen.fromHome &&
                        (currentScreen.page == Screen.Settings.Page.Addons ||
                            currentScreen.page == Screen.Settings.Page.Bookmarks ||
                            currentScreen.page == Screen.Settings.Page.History) ->
                        when {
                            action.isHome -> Screen.Home(tabId = action.tabId)
                            action.tabId != null -> Screen.Browser(action.tabId, false)
                            else -> Screen.Home()
                        }
""",
    "直达返回按标签分流",
)
# 首页狐狸点开扩展管理同样带直达标记（编辑态与显示态两处）。
fox_file = KT / "input/InputToolbarIntegration.kt"
text = fox_file.read_text()
old = "AppAction.OpenSettings(page = Screen.Settings.Page.Addons)"
assert text.count(old) == 2, text.count(old)
fox_file.write_text(text.replace(old, "AppAction.OpenSettings(page = Screen.Settings.Page.Addons, fromHome = true)"))
print("补丁OK 首页狐狸扩展直达标记两处")
print("阶段27补丁完成：书签扩展返回直达")
