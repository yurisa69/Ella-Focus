#!/usr/bin/env python3
"""Ella 阶段17：Brave 式新标签（首页是真标签）+ 网格标签页。

- 添加新标签立刻建 about:home 真标签，计数当场 +1，数字真实；
  首页搜索/输网址在本标签内导航不新建；关闭全部后自动补首页标签。
- 标签页换全屏网格卡片（ella-src session/ui/TabsPopup.kt 覆盖上游，DialogFragment 承载）：
  圆形加号与选中卡片开关粉色、中间标签数加分组四方块、魔爪清理
  销毁数据卡片、三点菜单只留选择/分组/关闭所有/打开新的四项。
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


# 1. Screen.Home 带 tabId，id 按标签区分，两个首页标签互切重渲染。
patch(
    kt("state/AppState.kt"),
    """    data class Home(val accessPoint: String = SearchAccessPoint.DEFAULT) : Screen() {
        // When the access point changes, the id stays the same and it is treated as the same screen.
        override val id: String = HOME_ID
    }""",
    """    data class Home(
        val accessPoint: String = SearchAccessPoint.DEFAULT,
        // Ella：首页是真标签（about:home），tabId 标识是哪个首页标签。
        val tabId: String? = null,
    ) : Screen() {
        override val id: String = "${HOME_ID}_${tabId ?: ""}"
    }""",
    "Screen.Home tabId",
)

# 2. AppAction：SelectionChanged 带 isHome，ShowHomeScreen 带 tabId。
patch(
    kt("state/AppAction.kt"),
    "    data class SelectionChanged(val tabId: String) : AppAction()",
    "    data class SelectionChanged(val tabId: String, val isHome: Boolean = false) : AppAction()",
    "SelectionChanged isHome",
)
patch(
    kt("state/AppAction.kt"),
    "    internal data class ShowHomeScreen(val accessPoint: String = SearchAccessPoint.DEFAULT) : AppAction()",
    """    internal data class ShowHomeScreen(
        val accessPoint: String = SearchAccessPoint.DEFAULT,
        val tabId: String? = null,
    ) : AppAction()""",
    "ShowHomeScreen tabId",
)

# 3. AppReducer：选中首页标签显示首页界面，ShowHomeScreen 带 tabId。
patch(
    kt("state/AppReducer.kt"),
    "            is AppAction.ShowHomeScreen -> showHomeScreen(state, action.accessPoint)",
    "            is AppAction.ShowHomeScreen -> showHomeScreen(state, action.accessPoint, action.tabId)",
    "reducer ShowHomeScreen tabId",
)
patch(
    kt("state/AppReducer.kt"),
    """    return state.copy(screen = Screen.Browser(tabId = action.tabId, showTabs = false))
}

/** All tabs have been closed. */""",
    """    // Ella：选中 about:home 首页标签时显示首页界面，否则浏览页。
    return if (action.isHome) {
        state.copy(screen = Screen.Home(tabId = action.tabId))
    } else {
        state.copy(screen = Screen.Browser(tabId = action.tabId, showTabs = false))
    }
}

/** All tabs have been closed. */""",
    "selectionChanged 首页判断",
)
patch(
    kt("state/AppReducer.kt"),
    """internal fun showHomeScreen(state: AppState, accessPoint: String): AppState {
    if (state.screen == Screen.Home(accessPoint)) {
        return state
    }
    return state.copy(screen = Screen.Home(accessPoint))
}""",
    """internal fun showHomeScreen(state: AppState, accessPoint: String, tabId: String? = null): AppState {
    if (state.screen == Screen.Home(accessPoint, tabId)) {
        return state
    }
    return state.copy(screen = Screen.Home(accessPoint, tabId))
}""",
    "showHomeScreen tabId",
)

# 4. StoreLink：观察选中标签 id+是否首页；无标签时自动补首页标签。
patch(
    kt("navigation/StoreLink.kt"),
    "import mozilla.components.browser.state.selector.privateTabs\n",
    "",
    "StoreLink 删 privateTabs import",
)
patch(
    kt("navigation/StoreLink.kt"),
    """class StoreLink(
    private val appStore: AppStore,
    private val browserStore: BrowserStore,
) {""",
    """class StoreLink(
    private val appStore: AppStore,
    private val browserStore: BrowserStore,
    // Ella：无标签时补一个首页标签（冷启动/关闭全部/清除全部后）。
    private val ensureHomeTab: () -> Unit = {},
) {""",
    "StoreLink ensureHomeTab",
)
patch(
    kt("navigation/StoreLink.kt"),
    """        browserStore
            .flow()
            .map { state -> state.selectedTabId }
            .distinctUntilChanged()
            .filterNotNull()
            .onEach { tabId ->
                appStore.dispatch(AppAction.SelectionChanged(tabId))
            }
            .launchIn(scope)

        browserStore
            .flow()
            .map { state -> state.privateTabs.isEmpty() }
            .distinctUntilChanged()
            .filter { isEmpty -> isEmpty }
            .onEach {
                appStore.dispatch(AppAction.NoTabs)
            }
            .launchIn(scope)""",
    """        browserStore
            .flow()
            .map { state ->
                state.selectedTabId?.let { tabId ->
                    tabId to org.mozilla.focus.tabs.EllaHomeTab.isHomeUrl(
                        state.tabs.firstOrNull { it.id == tabId }?.content?.url,
                    )
                }
            }
            .distinctUntilChanged()
            .filterNotNull()
            .onEach { (tabId, isHome) ->
                appStore.dispatch(AppAction.SelectionChanged(tabId, isHome))
            }
            .launchIn(scope)

        browserStore
            .flow()
            .map { state -> state.tabs.isEmpty() }
            .distinctUntilChanged()
            .filter { isEmpty -> isEmpty }
            .onEach {
                appStore.dispatch(AppAction.NoTabs)
                ensureHomeTab()
            }
            .launchIn(scope)""",
    "StoreLink 首页观察与自动补",
)
patch(
    kt("FocusApplication.kt"),
    "    private val storeLink by lazy { StoreLink(components.appStore, components.store) }",
    """    private val storeLink by lazy {
        StoreLink(components.appStore, components.store) {
            org.mozilla.focus.tabs.EllaHomeTab.ensureHomeTab(components)
        }
    }""",
    "FocusApplication StoreLink 接线",
)

# 5. 首页搜索/输网址在本首页标签内导航，不新建。
patch(
    kt("fragment/UrlInputFragment.kt"),
    """    private fun search(searchTerms: String) {
        val tab = tab
        if (tab != null) {""",
    """    private fun search(searchTerms: String) {
        val tab = tab
        // Ella：首页是真标签，首页搜索在本首页标签内打开，不新建。
        val homeTabId =
            requireComponents.store.state.selectedTabId?.takeIf { id ->
                org.mozilla.focus.tabs.EllaHomeTab.isHome(
                    requireComponents.store.state.findTab(id),
                )
            }
        if (tab == null && homeTabId != null) {
            requireComponents.searchUseCases.defaultSearch.invoke(searchTerms, homeTabId)
            requireComponents.appStore.dispatch(AppAction.FinishEdit(homeTabId))
        } else if (tab != null) {""",
    "首页搜索本标签",
)
patch(
    kt("fragment/UrlInputFragment.kt"),
    """        val tab = tab
        if (tab != null) {
            requireComponents.sessionUseCases.loadUrl(
                normalizedUrl,
                tab.id,
                originalInput = url,
            )

            requireComponents.appStore.dispatch(AppAction.FinishEdit(tab.id))
        } else {""",
    """        val tab = tab
        // Ella：首页输网址在本首页标签内打开，不新建。
        val homeTabId =
            requireComponents.store.state.selectedTabId?.takeIf { id ->
                org.mozilla.focus.tabs.EllaHomeTab.isHome(
                    requireComponents.store.state.findTab(id),
                )
            }
        if (tab == null && homeTabId != null) {
            requireComponents.sessionUseCases.loadUrl(
                normalizedUrl,
                homeTabId,
                originalInput = url,
            )
            requireComponents.appStore.dispatch(AppAction.FinishEdit(homeTabId))
        } else if (tab != null) {
            requireComponents.sessionUseCases.loadUrl(
                normalizedUrl,
                tab.id,
                originalInput = url,
            )

            requireComponents.appStore.dispatch(AppAction.FinishEdit(tab.id))
        } else {""",
    "首页输网址本标签",
)

# 6. 拦截器拒绝引擎真导航到 about:home（网页/扩展/手输都不行），
#    首页界面由原生层按标签网址渲染，历史不污染。
patch(
    kt("engine/AppContentInterceptor.kt"),
    """        return when (uri) {
            else ->""",
    """        return when (uri) {
            // Ella：about:home 是首页标签哨兵，拒绝引擎真导航。
            org.mozilla.focus.tabs.EllaHomeTab.HOME_URL ->
                RequestInterceptor.InterceptionResponse.Deny
            else ->""",
    "拦截 about:home 真导航",
)

patch(
    kt("searchwidget/ExternalIntentNavigation.kt"),
    "import mozilla.components.browser.state.search.SearchAccessPoint\n",
    "import mozilla.components.browser.state.search.SearchAccessPoint\n"
    "import mozilla.components.browser.state.selector.findTab\n",
    "小组件 findTab import",
)

# 7. 搜索小组件：建/选首页标签进首页；已开标签是首页时显示首页。
patch(
    kt("searchwidget/ExternalIntentNavigation.kt"),
    """            true -> {
                context.components.appStore.dispatch(AppAction.ShowHomeScreen(SearchAccessPoint.WIDGET))
                true
            }""",
    """            true -> {
                val tabId =
                    context.components.store.state.selectedTabId?.takeIf { id ->
                        org.mozilla.focus.tabs.EllaHomeTab.isHome(
                            context.components.store.state.findTab(id),
                        )
                    } ?: org.mozilla.focus.tabs.EllaHomeTab.addHomeTab(context.components)
                context.components.appStore.dispatch(
                    AppAction.ShowHomeScreen(SearchAccessPoint.WIDGET, tabId),
                )
                true
            }""",
    "小组件首页标签",
)
patch(
    kt("searchwidget/ExternalIntentNavigation.kt"),
    """        return when (tabId != null) {
            true -> {
                context.components.appStore.dispatch(AppAction.OpenTab(tabId))
                true
            }""",
    """        return when (tabId != null) {
            true -> {
                if (
                    org.mozilla.focus.tabs.EllaHomeTab.isHome(
                        context.components.store.state.findTab(tabId),
                    )
                ) {
                    context.components.appStore.dispatch(AppAction.ShowHomeScreen(tabId = tabId))
                } else {
                    context.components.appStore.dispatch(AppAction.OpenTab(tabId))
                }
                true
            }""",
    "已开首页标签显示首页",
)

# 8. 首次运行结束：选中是首页标签时进首页界面，不进空白浏览页。
patch(
    kt("fragment/onboarding/OnboardingController.kt"),
    """        context.settings.isFirstRun = false
        appStore.dispatch(AppAction.FinishFirstRun(selectedTabId))""",
    """        context.settings.isFirstRun = false
        val homeTabId =
            selectedTabId?.takeIf { id ->
                org.mozilla.focus.tabs.EllaHomeTab.isHome(
                    context.components.store.state.tabs.firstOrNull { it.id == id },
                )
            }
        if (homeTabId != null) {
            appStore.dispatch(AppAction.ShowHomeScreen(tabId = homeTabId))
        } else {
            appStore.dispatch(AppAction.FinishFirstRun(selectedTabId))
        }""",
    "首次运行结束进首页",
)
patch(
    kt("fragment/onboarding/OnboardingController.kt"),
    "import org.mozilla.focus.state.AppAction\n",
    "import org.mozilla.focus.ext.components\nimport org.mozilla.focus.state.AppAction\n",
    "OnboardingController components import",
)

# 9. 网格全屏页显式传 Activity 打开 DialogFragment，找不到不开（防闪退）。
patch(
    kt("fragment/BrowserFragment.kt"),
    "TabsPopup(toolbar, requireComponents)",
    "TabsPopup(toolbar, requireComponents, requireActivity())",
    "浏览页标签网格传 Activity",
)

# 收尾断言
for token, path in [
    ("EllaHomeTab", kt("navigation/StoreLink.kt")),
    ("isHome", kt("state/AppReducer.kt")),
    ("HOME_URL", kt("engine/AppContentInterceptor.kt")),
    ("TabsPopup(toolbar, requireComponents, requireActivity())", kt("fragment/BrowserFragment.kt")),
]:
    assert token in path.read_text(), token
print("阶段17补丁完成：Brave式新标签+网格标签页")
