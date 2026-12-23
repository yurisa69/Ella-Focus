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

# 10. 用户矢量抓痕 ic_claw_simple（颜色运行时跟三点 onSurface 着色）。
_claw = FOCUS / "app/src/main/res/drawable/ic_claw_simple.xml"
_claw.parent.mkdir(parents=True, exist_ok=True)
_claw.write_text('''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="788.7"
    android:viewportHeight="788.7">
    <group android:translateX="-123.5" android:translateY="-130.3">
        <path android:fillColor="#E3E3E3" android:pathData="M626.2 159.5 L565.8 187.0 L473.5 243.8 L448.2 279.8 L388.2 319.2 L398.0 325.5 L322.5 410.0 L310.2 413.5 L277.8 489.8 L247.5 523.0 L233.8 580.2 L213.0 610.5 L185.0 752.5 L250.2 619.2 L295.0 565.0 L327.8 503.8 L377.2 453.2 L400.5 405.0 L446.2 355.8 L457.8 328.2 L499.5 277.5Z" />
        <path android:fillColor="#E3E3E3" android:pathData="M808.0 183.2 L677.2 243.0 L640.8 281.0 L576.5 318.0 L549.8 353.2 L518.0 370.2 L496.8 403.8 L478.2 415.2 L461.8 450.2 L440.2 467.8 L426.8 500.0 L396.5 530.5 L402.5 537.5 L362.0 616.2 L345.5 630.2 L326.0 711.5 L307.8 740.2 L282.5 889.8 L332.8 779.8 L367.8 731.5 L380.2 692.2 L429.0 630.0 L436.2 633.8 L450.0 594.8 L528.0 494.5 L526.0 484.8 L541.0 458.5 L615.5 385.2 L625.8 358.8 L670.2 300.0 L702.2 283.0Z" />
        <path android:fillColor="#E3E3E3" android:pathData="M850.8 323.2 L764.0 367.0 L735.5 396.2 L678.0 428.8 L662.2 459.2 L619.0 496.0 L581.0 543.5 L573.8 542.2 L537.2 610.5 L512.5 638.8 L501.8 684.2 L473.8 728.5 L440.5 850.8 L517.8 729.2 L549.0 698.5 L568.8 658.2 L611.5 628.2 L617.0 612.0 L628.5 605.0 L648.0 552.5 L692.2 509.5 L687.2 503.0 L734.5 439.0 L774.8 406.0Z" />
    </group>
</vector>
''')
print("补丁OK 生成 ic_claw_simple 矢量抓痕")
