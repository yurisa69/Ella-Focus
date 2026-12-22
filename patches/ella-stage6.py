#!/usr/bin/env python3
"""Ella 阶段6补丁：正版书签移植（官方 Places 存储 + 正式版书签界面适配）。

在上游稀疏取片根目录运行，前提是阶段3、4、5补丁已先行应用。
逐处断言锚点唯一，锚点对不上直接失败。

内容：
1) 依赖：browser-storage-sync（PlacesBookmarksStorage，与 Firefox 正式版
   同一数据层）、lib-bookmarks-file（官方 HTML 导入，含 jsoup 解析器）。
2) Components 单例 bookmarksStorage（照正式版 Core 写法 lazy）。
3) 设置页注册书签管理页 + 设置首页书签行（副标题写清一键清除不清书签）。
4) 浏览页菜单：收藏/取消收藏星标（已收藏态异步查 Places 经 Flow 更新，
   菜单每次打开新建实例）+ 书签列表项；首页菜单书签项。
5) MenuMiddleware 分发：星标切换写 Places（已收藏删同 URL 全部书签，
   否则加到移动书签根），结果 Snackbar 提示；遥测为空分支不外发。
6) 书签文案。同步、遥测、私密锁不接入；自定义标签不加书签项。
书签管理页 EllaBookmarksFragment 与导出生成器 EllaBookmarksHtmlExport
在 ella-src/bookmarks/ 下，由 fetch-upstream.sh 复制进 Focus 源码树。
旧自写书签数据不迁移。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


# 1. 依赖：官方 Places 存储 + 官方 HTML 导入
patch(
    FOCUS / "app/build.gradle",
    "    implementation project(':components:browser-state')\n",
    "    implementation project(':components:browser-state')\n"
    "    implementation project(':components:browser-storage-sync')\n",
    "browser-storage-sync 依赖",
)
patch(
    FOCUS / "app/build.gradle",
    "    implementation project(':components:lib-auth')\n",
    "    implementation project(':components:lib-auth')\n"
    "    implementation project(':components:lib-bookmarks-file')\n",
    "lib-bookmarks-file 依赖",
)

# 2. Components 书签单例
patch(
    kt("Components.kt"),
    "import org.mozilla.focus.addons.EllaAddonsProvider\n",
    "import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\n"
    "import org.mozilla.focus.addons.EllaAddonsProvider\n",
    "Components PlacesBookmarksStorage import",
)
patch(
    kt("Components.kt"),
    "    val addonManager by lazy { AddonManager(store, engine, addonsProvider, addonUpdater) }\n",
    "    val addonManager by lazy { AddonManager(store, engine, addonsProvider, addonUpdater) }\n"
    "\n"
    "    /** Official Places bookmarks storage, shared by the bookmarks UI and the browser menu. */\n"
    "    val bookmarksStorage by lazy { PlacesBookmarksStorage(context) }\n",
    "Components bookmarksStorage 单例",
)

# 3. 设置页注册 + 返回父页面 + 设置首页书签行
patch(
    kt("state/AppState.kt"),
    "import org.mozilla.focus.exceptions.ExceptionsListFragment\n",
    "import org.mozilla.focus.bookmarks.EllaBookmarksFragment\n"
    "import org.mozilla.focus.exceptions.ExceptionsListFragment\n",
    "AppState 书签 import",
)
patch(
    kt("state/AppState.kt"),
    "            Addons(EllaAddonsFragment::class.java),\n",
    "            Addons(EllaAddonsFragment::class.java),\n"
    "            Bookmarks(EllaBookmarksFragment::class.java),\n",
    "AppState Page.Bookmarks",
)
patch(
    kt("state/AppReducer.kt"),
    "        Screen.Settings.Page.Addons to Screen.Settings.Page.Start,\n",
    "        Screen.Settings.Page.Addons to Screen.Settings.Page.Start,\n"
    "        Screen.Settings.Page.Bookmarks to Screen.Settings.Page.Start,\n",
    "AppReducer 书签父页面",
)
patch(
    kt("settings/SettingsScreen.kt"),
    """        SettingItem(
            title = R.string.ella_addons_title,
            summary = stringResource(id = R.string.ella_addons_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Addons) },
        )
""",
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
    "SettingsScreen 书签行",
)

# 3b. 书签页单层 Brave 顶栏：BaseComposeFragment 默认再加一层
# FocusTopAppBar，与书签页自带顶栏叠成双层（真机看像老样式）。
# 加 showTopBar 开关，书签页关掉外层，返回键由书签页自带。
patch(
    kt("settings/BaseComposeFragment.kt"),
    "    open val titleText: String? = null\n",
    "    open val titleText: String? = null\n\n"
    "    /** Ella: pages with their own Brave-style header hide the outer bar. */\n"
    "    open val showTopBar: Boolean = true\n",
    "BaseComposeFragment showTopBar",
)
patch(
    kt("settings/BaseComposeFragment.kt"),
    """                    topBar = {
                        FocusTopAppBar(""",
    """                    topBar = {
                        if (showTopBar) FocusTopAppBar(""",
    "BaseComposeFragment 外层顶栏可关",
)

# 4. 工具栏菜单项
patch(
    kt("menu/ToolbarMenu.kt"),
    """        /** Opens the add-ons manager. */
        object Addons : Item()
""",
    """        /** Opens the add-ons manager. */
        object Addons : Item()

        /** Adds the current page to bookmarks, or removes it if already bookmarked. */
        object AddBookmark : Item()

        /** Opens the bookmarks manager. */
        object Bookmarks : Item()
""",
    "ToolbarMenu 书签项",
)

# 5. 浏览页菜单：星标进 shortcuts 组，书签列表进 settings 组。
#    Places 查询是 suspend，已收藏态在菜单 scope 里异步查并经 Flow
#    汇入 menuGroups；菜单每次打开新建实例，收藏后重开即刷新。
_browser_menu = kt("menu/browser/BrowserMenu.kt")
patch(
    _browser_menu,
    "import kotlinx.coroutines.flow.Flow\n",
    "import kotlinx.coroutines.CoroutineScope\n"
    "import kotlinx.coroutines.flow.Flow\n"
    "import kotlinx.coroutines.flow.MutableStateFlow\n"
    "import kotlinx.coroutines.flow.map\n"
    "import kotlinx.coroutines.launch\n",
    "BrowserMenu 协程 import",
)
patch(
    _browser_menu,
    "import mozilla.components.browser.state.store.BrowserStore\n",
    "import mozilla.components.browser.state.store.BrowserStore\n"
    "import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\n",
    "BrowserMenu Places import",
)
patch(
    _browser_menu,
    """class BrowserMenu(
    private val browserStore: BrowserStore,
    private val appStore: AppStore,
    context: Context,
) : MenuItems {
    private val reporterIcon = WebCompatReporterIcon(context, browserStore) { webCompatReporterAction() }

    override val menuGroups: Flow<List<MenuItemsGroup>> =
        combine(browserStore.flow(), reporterIcon.flow()) { state, icon -> menuGroupsFor(state, icon) }
            .distinctUntilChanged()

    override fun currentMenuGroups(): List<MenuItemsGroup> = menuGroupsFor(browserStore.state, reporterIcon.current)
""",
    """class BrowserMenu(
    private val browserStore: BrowserStore,
    private val appStore: AppStore,
    context: Context,
    private val bookmarksStorage: PlacesBookmarksStorage,
    scope: CoroutineScope,
) : MenuItems {
    private val reporterIcon = WebCompatReporterIcon(context, browserStore) { webCompatReporterAction() }

    // Ella: bookmarked state for the current URL, queried asynchronously from Places.
    private val bookmarkedState = MutableStateFlow<Pair<String?, Boolean>>(null to false)

    init {
        scope.launch {
            browserStore
                .flow()
                .map { it.selectedTab?.content?.url }
                .distinctUntilChanged()
                .collect { url ->
                    val bookmarked =
                        url?.takeIf { it.startsWith("http://") || it.startsWith("https://") }?.let {
                            bookmarksStorage.getBookmarksWithUrl(it).getOrDefault(emptyList()).isNotEmpty()
                        } ?: false
                    bookmarkedState.value = url to bookmarked
                }
        }
    }

    override val menuGroups: Flow<List<MenuItemsGroup>> =
        combine(browserStore.flow(), reporterIcon.flow(), bookmarkedState) { state, icon, bookmarked ->
                menuGroupsFor(state, icon, bookmarked)
            }
            .distinctUntilChanged()

    override fun currentMenuGroups(): List<MenuItemsGroup> =
        menuGroupsFor(browserStore.state, reporterIcon.current, bookmarkedState.value)
""",
    "BrowserMenu bookmarksStorage 与异步已收藏态",
)
patch(
    _browser_menu,
    """    private fun menuGroupsFor(
        browserState: BrowserState,
        reportSiteIssueIcon: Drawable?,
    ): List<MenuItemsGroup> {
        val tab = browserState.selectedTab
        val url = tab?.content?.url
        val appState = appStore.state
        val isShortcut = appState.topSites.any { it.url == url }
""",
    """    private fun menuGroupsFor(
        browserState: BrowserState,
        reportSiteIssueIcon: Drawable?,
        bookmarked: Pair<String?, Boolean>,
    ): List<MenuItemsGroup> {
        val tab = browserState.selectedTab
        val url = tab?.content?.url
        val appState = appStore.state
        val isShortcut = appState.topSites.any { it.url == url }
        val canBookmark = url != null && (url.startsWith("http://") || url.startsWith("https://"))
        val isBookmarked = canBookmark && bookmarked.first == url && bookmarked.second
""",
    "BrowserMenu 书签状态计算",
)
patch(
    _browser_menu,
    "                isShortcut = isShortcut,\n",
    "                isShortcut = isShortcut,\n"
    "                isBookmarked = isBookmarked,\n"
    "                canBookmark = canBookmark,\n",
    "BrowserMenu MenuStatus 传书签状态",
)
patch(
    _browser_menu,
    "    val isShortcut: Boolean,\n",
    "    val isShortcut: Boolean,\n    val isBookmarked: Boolean,\n    val canBookmark: Boolean,\n",
    "MenuStatus 书签字段",
)
patch(
    _browser_menu,
    "            MenuItemsGroup.Row(id = SHORTCUTS_GROUP_ID, items = listOfNotNull(shortcutItem())),",
    "            MenuItemsGroup.Row(\n"
    "                id = SHORTCUTS_GROUP_ID,\n"
    "                items = listOfNotNull(shortcutItem(), bookmarkItem()),\n"
    "            ),",
    "BrowserMenu shortcuts 组加收藏项",
)
patch(
    _browser_menu,
    "            MenuItemsGroup.Row(id = SETTINGS_GROUP_ID, items = listOf(addonsItem(), settingsItem())),",
    "            MenuItemsGroup.Row(\n"
    "                id = SETTINGS_GROUP_ID,\n"
    "                items = listOf(addonsItem(), bookmarksItem(), settingsItem()),\n"
    "            ),",
    "BrowserMenu settings 组加书签列表项",
)
patch(
    _browser_menu,
    """private fun addonsItem(): MenuItem =
""",
    """private fun MenuStatus.bookmarkItem(): MenuItem? =
    if (canBookmark) {
        menuItem(
            title = if (isBookmarked) R.string.ella_bookmark_remove else R.string.ella_bookmark_add,
            icon =
                if (isBookmarked) {
                    iconsR.drawable.mozac_ic_bookmark_fill_24
                } else {
                    iconsR.drawable.mozac_ic_bookmark_24
                },
            item = ToolbarMenu.Item.AddBookmark,
            state = if (isBookmarked) MenuItemState.ACTIVE else MenuItemState.DEFAULT,
        )
    } else {
        null
    }

private fun bookmarksItem(): MenuItem =
    menuItem(
        title = R.string.ella_bookmarks_title,
        icon = iconsR.drawable.mozac_ic_bookmark_tray_24,
        item = ToolbarMenu.Item.Bookmarks,
    )

private fun addonsItem(): MenuItem =
""",
    "BrowserMenu bookmarkItem/bookmarksItem",
)

# 6. 单例注入：BrowserMenu 与 MenuMiddleware 共用 components.bookmarksStorage
_browser_toolbar = kt("browser/integration/BrowserToolbarIntegration.kt")
patch(
    _browser_toolbar,
    """            BrowserMenu(
                browserStore = store,
                appStore = toolbar.context.components.appStore,
                context = toolbar.context,
            )""",
    """            BrowserMenu(
                browserStore = store,
                appStore = toolbar.context.components.appStore,
                context = toolbar.context,
                bookmarksStorage = toolbar.context.components.bookmarksStorage,
                scope = scope,
            )""",
    "BrowserToolbarIntegration BrowserMenu 注入书签单例",
)
patch(
    _browser_toolbar,
    "            applicationScope = components.applicationScope,\n",
    "            applicationScope = components.applicationScope,\n"
    "            bookmarksStorage = components.bookmarksStorage,\n",
    "BrowserToolbarIntegration MenuMiddleware 注入书签单例",
)

# 7. MenuMiddleware 分发与星标切换（写 Places，遥测空分支）
_menu_middleware = kt("menu/MenuMiddleware.kt")
patch(
    _menu_middleware,
    "import kotlinx.coroutines.launch\n",
    "import kotlinx.coroutines.launch\nimport kotlinx.coroutines.withContext\n",
    "MenuMiddleware withContext import",
)
patch(
    _menu_middleware,
    "import org.mozilla.focus.GleanMetrics.Browser\n",
    "import mozilla.appservices.places.BookmarkRoot\n"
    "import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\n"
    "import org.mozilla.focus.GleanMetrics.Browser\n"
    "import org.mozilla.focus.R\n",
    "MenuMiddleware 书签 import",
)
patch(
    _menu_middleware,
    "    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,\n",
    "    private val bookmarksStorage: PlacesBookmarksStorage,\n"
    "    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,\n",
    "MenuMiddleware bookmarksStorage 参数",
)
patch(
    _menu_middleware,
    "            is ToolbarMenu.Item.Addons -> appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Addons))\n",
    "            is ToolbarMenu.Item.Addons -> appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Addons))\n"
    "            is ToolbarMenu.Item.AddBookmark -> toggleBookmark()\n"
    "            is ToolbarMenu.Item.Bookmarks ->\n"
    "                appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks))\n",
    "MenuMiddleware 书签分发",
)
patch(
    _menu_middleware,
    """    /**
     * Removes the current tab from the list of top sites (shortcuts).""",
    """    /**
     * Toggles the bookmark for the current tab in Places: deletes every bookmark with the same URL if already
     * bookmarked, otherwise adds one with the tab title (or domain) under the mobile root. Runs in
     * [applicationScope] so the write survives menu dismissal, then reports via
     * [BrowserMenuCallbacks.showBookmarkSnackBar].
     */
    private fun toggleBookmark() {
        val tab = currentTab ?: return
        val url = tab.content.url
        val title = tab.content.titleOrDomain
        applicationScope.launch {
            val messageRes =
                runCatching {
                    val existing = bookmarksStorage.getBookmarksWithUrl(url).getOrThrow()
                    if (existing.isNotEmpty()) {
                        existing.forEach { bookmarksStorage.deleteNode(it.guid).getOrThrow() }
                        R.string.ella_bookmark_removed
                    } else {
                        bookmarksStorage.addItem(BookmarkRoot.Mobile.id, url, title, null).getOrThrow()
                        R.string.ella_bookmark_added
                    }
                }.getOrElse { R.string.ella_bookmark_failed }
            withContext(Dispatchers.Main) {
                callbacks.showBookmarkSnackBar(messageRes)
            }
        }
    }

    /**
     * Removes the current tab from the list of top sites (shortcuts).""",
    "MenuMiddleware toggleBookmark",
)
patch(
    _menu_middleware,
    "            ToolbarMenu.Item.Addons -> {}\n",
    "            ToolbarMenu.Item.Addons -> {}\n\n"
    "            ToolbarMenu.Item.AddBookmark -> {}\n\n"
    "            ToolbarMenu.Item.Bookmarks -> {}\n",
    "MenuMiddleware 遥测 when 书签空分支",
)

# 8. Snackbar 回调
patch(
    kt("menu/BrowserMenuCallbacks.kt"),
    "    val showShortcutAddedSnackBar: () -> Unit,\n",
    "    val showShortcutAddedSnackBar: () -> Unit,\n"
    "    val showBookmarkSnackBar: (messageRes: Int) -> Unit,\n",
    "BrowserMenuCallbacks 书签提示回调",
)
_browser_fragment = kt("fragment/BrowserFragment.kt")
patch(
    _browser_fragment,
    "                        showShortcutAddedSnackBar = ::showShortcutAddedSnackBar,\n",
    "                        showShortcutAddedSnackBar = ::showShortcutAddedSnackBar,\n"
    "                        showBookmarkSnackBar = ::showBookmarkSnackBar,\n",
    "BrowserFragment 书签提示回调接线",
)
patch(
    _browser_fragment,
    """    private fun showShortcutAddedSnackBar() {
        FocusSnackbar.make(requireView())
            .setText(requireContext().getString(R.string.snackbar_added_to_shortcuts))
            .show()
    }
""",
    """    private fun showShortcutAddedSnackBar() {
        FocusSnackbar.make(requireView())
            .setText(requireContext().getString(R.string.snackbar_added_to_shortcuts))
            .show()
    }

    private fun showBookmarkSnackBar(messageRes: Int) {
        val rootView = view ?: return
        FocusSnackbar.make(rootView).setText(rootView.context.getString(messageRes)).show()
    }
""",
    "BrowserFragment showBookmarkSnackBar",
)

# 9. 首页菜单书签项
patch(
    kt("menu/home/HomeMenuItem.kt"),
    """    /** Menu item for the settings screen. */
    object Settings : HomeMenuItem()""",
    """    /** Menu item for the bookmarks screen. */
    object Bookmarks : HomeMenuItem()

    /** Menu item for the settings screen. */
    object Settings : HomeMenuItem()""",
    "HomeMenuItem Bookmarks",
)
patch(
    kt("menu/home/HomeMenu.kt"),
    """    val settings =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.menu_settings)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_settings_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Settings),
        )

    return listOf(MenuItemsGroup.Row(HOME_GROUP_ID, listOf(help, settings)))""",
    """    val bookmarks =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.ella_bookmarks_title)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_bookmark_tray_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Bookmarks),
        )

    val settings =
        StandardMenuItem(
            title = MenuItemTitle(Text.Resource(R.string.menu_settings)),
            icon = MenuItemIconRes(iconsR.drawable.mozac_ic_settings_24),
            onClickEvent = HomeMenuItemTapped(HomeMenuItem.Settings),
        )

    return listOf(MenuItemsGroup.Row(HOME_GROUP_ID, listOf(help, bookmarks, settings)))""",
    "HomeMenu 书签项",
)
_url_input = kt("fragment/UrlInputFragment.kt")
patch(
    _url_input,
    """            is HomeMenuItem.Help -> openHelpPage()
            is HomeMenuItem.Settings -> openSettingsPage()""",
    """            is HomeMenuItem.Help -> openHelpPage()
            is HomeMenuItem.Bookmarks -> openBookmarksPage()
            is HomeMenuItem.Settings -> openSettingsPage()""",
    "UrlInputFragment 首页书签分发",
)
patch(
    _url_input,
    """    private fun openSettingsPage() {
        requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Start))
    }
""",
    """    private fun openSettingsPage() {
        requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Start))
    }

    private fun openBookmarksPage() {
        requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks))
    }
""",
    "UrlInputFragment openBookmarksPage",
)

# 10. 书签文案（副标题写清一键清除不清书签）
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_bookmarks_title">书签</string>
    <string name="ella_bookmarks_summary">管理书签，一键清除不会删除书签</string>
    <string name="ella_bookmark_add">加入书签</string>
    <string name="ella_bookmark_remove">取消收藏</string>
    <string name="ella_bookmark_added">已加入书签</string>
    <string name="ella_bookmark_removed">已取消收藏</string>
    <string name="ella_bookmark_failed">书签操作失败</string>
</resources>""",
    "书签文案",
)

# 收尾断言
assert "Bookmarks(EllaBookmarksFragment::class.java)" in kt("state/AppState.kt").read_text(), (
    "Page.Bookmarks 未注册"
)
assert "Page.Bookmarks to Screen.Settings.Page.Start" in kt("state/AppReducer.kt").read_text(), (
    "书签父页面未注册"
)
assert "val bookmarksStorage by lazy { PlacesBookmarksStorage(context) }" in kt(
    "Components.kt"
).read_text(), "bookmarksStorage 单例未接线"
assert _browser_toolbar.read_text().count("bookmarksStorage =") == 2, (
    "BrowserToolbarIntegration 书签单例注入应为 2 处（BrowserMenu + MenuMiddleware）"
)
_browser_menu_text = _browser_menu.read_text()
assert "mozac_ic_bookmark_fill_24" in _browser_menu_text, "已收藏图标未接线"
assert "ToolbarMenu.Item.AddBookmark" in _browser_menu_text, "收藏菜单项未接线"
assert "ToolbarMenu.Item.Bookmarks" in _browser_menu_text, "书签列表菜单项未接线"
assert "getBookmarksWithUrl" in _browser_menu_text, "已收藏态未查 Places"
_menu_middleware_text = _menu_middleware.read_text()
assert "toggleBookmark()" in _menu_middleware_text, "toggleBookmark 未分发"
assert "BookmarkRoot.Mobile.id" in _menu_middleware_text, "星标未写入移动书签根"
assert "Page.Bookmarks" in _menu_middleware_text, "书签列表分发未接线"
assert "Bookmark" not in kt("menu/browser/CustomTabMenu.kt").read_text(), (
    "自定义标签菜单不应有书签项"
)
_gradle_text = (FOCUS / "app/build.gradle").read_text()
assert "browser-storage-sync" in _gradle_text, "Places 依赖未接线"
assert "lib-bookmarks-file" in _gradle_text, "官方导入依赖未接线"
_strings_text = (FOCUS / "app/src/main/res/values/strings.xml").read_text()
for _name in [
    "ella_bookmarks_title",
    "ella_bookmarks_summary",
    "ella_bookmark_add",
    "ella_bookmark_remove",
    "ella_bookmark_added",
    "ella_bookmark_removed",
    "ella_bookmark_failed",
]:
    assert _strings_text.count(f'name="{_name}"') == 1, f"文案 {_name} 缺失或重复"
print("补丁OK 阶段6收尾断言通过")
print("阶段6正版书签补丁全部应用完成")
