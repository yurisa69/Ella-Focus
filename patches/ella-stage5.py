#!/usr/bin/env python3
"""Ella 阶段5补丁（工具栏部分）：谷歌图标、圆形数字标签按钮、搜索框圆角。

在上游稀疏取片根目录运行，前提是阶段3、阶段4补丁已先行应用（狐狸
26dp/内边距已直接改在 ella-stage4.py 的生成源头，本文件只做断言核对，
不二次覆盖）。逐处断言锚点唯一，锚点对不上直接失败，避免上游升版后
静默打错。新增 Kotlin 文件 EllaTabCounterAction.kt 在 ella-src/ 下，
由 fetch-upstream.sh 复制进 Focus 源码树（与 addons 同方式）。

内容：
1) 搜索框左侧谷歌图标：26dp 白圆 + 18dp 彩色 G + 1dp 浅灰描边
   （深浅色两套描边色）。首页/编辑态用 EditToolbar 自带 40dp icon 槽，
   点击聚焦弹键盘；浏览页显示态在 android-components DisplayToolbar
   指示器链最左新增 40dp 图标槽，点击等同点地址栏进搜索编辑；
   自定义标签不显示。G 图取自包内 google-b-m.xml 内嵌的 96x96 PNG。
2) 标签按钮换圆形数字（EllaTabCounterAction，权重/显隐逻辑不动）。
3) 搜索框背景圆角 8dp 改 20dp（框高 40dp 不变，即胶囊形）。
4) 打开软件不自动聚焦搜索框：首页停在显示模式不弹键盘，用户点搜索框
   或谷歌图标才进编辑聚焦；覆盖层编辑现有网页地址仍自动聚焦。
"""
import base64
import pathlib
import re
import struct

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
TOOLBAR = ROOT / "mobile/android/android-components/components/browser/toolbar"
SEARCH = ROOT / "mobile/android/android-components/components/feature/search"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


# ---------------------------------------------------------------------------
# 0. 前提核对：阶段4 狐狸已是 26dp，编辑态内边距 7dp、浏览页 11dp
#    （browser action 容器 48dp、edit end 容器 40dp，两处都实显 26dp）。
# ---------------------------------------------------------------------------
_fox = (FOCUS / "app/src/main/res/drawable/ella_fox_toolbar.xml").read_text()
assert _fox.count('android:width="26dp"') == 1 and _fox.count('android:height="26dp"') == 1, (
    "ella_fox_toolbar 不是 26dp，阶段4狐狸尺寸未生效"
)
assert "padding = Padding(7, 7, 7, 7)" in kt("input/InputToolbarIntegration.kt").read_text(), (
    "InputToolbarIntegration 狐狸内边距不是 7dp"
)
assert "padding = Padding(11, 11, 11, 11)" in kt(
    "browser/integration/BrowserToolbarIntegration.kt"
).read_text(), "BrowserToolbarIntegration 狐狸内边距不是 11dp"
print("补丁OK 前提核对 狐狸 26dp/内边距")

# ---------------------------------------------------------------------------
# 1. 谷歌图标资源：从 google-b-m.xml 提取内嵌 G，生成 layer-list
# ---------------------------------------------------------------------------
_plugin = (SEARCH / "src/main/assets/searchplugins/google-b-m.xml").read_text()
_matches = re.findall(r"data:image/png;base64,([A-Za-z0-9+/=]+)", _plugin)
assert len(_matches) == 1, f"google-b-m.xml 内嵌 PNG 出现 {len(_matches)} 处（期望 1）"
_png = base64.b64decode(_matches[0])
assert _png[:8] == b"\x89PNG\r\n\x1a\n", "google-b-m.xml 内嵌图不是 PNG"
_width, _height = struct.unpack(">II", _png[16:24])
assert (_width, _height) == (96, 96), f"谷歌 G 尺寸 {_width}x{_height}（期望 96x96）"
_g_dir = FOCUS / "app/src/main/res/drawable-nodpi"
_g_dir.mkdir(parents=True, exist_ok=True)
(_g_dir / "ella_google_g.png").write_bytes(_png)
print(f"补丁OK 提取谷歌 G {_width}x{_height} -> drawable-nodpi/ella_google_g.png")

# 26dp 白圆（1dp 描边）+ 居中 18dp G。item 显式宽高决定固有尺寸 26dp，
# 放进 40dp 图标槽 scaleType=center 实显 26dp，不缩放变形。
(FOCUS / "app/src/main/res/drawable/ella_google_toolbar.xml").write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<!-- Ella 搜索框左侧谷歌图标：26dp 白圆 + 18dp 彩色 G，描边深浅色两套。
     G 图由 ella-stage5.py 从包内 google-b-m.xml 内嵌 PNG 提取。 -->
<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item
        android:width="26dp"
        android:height="26dp"
        android:gravity="center">
        <shape android:shape="oval">
            <solid android:color="#FFFFFF" />
            <stroke
                android:width="1dp"
                android:color="@color/ella_google_circle_stroke" />
        </shape>
    </item>
    <item
        android:width="18dp"
        android:height="18dp"
        android:gravity="center">
        <bitmap
            android:antialias="true"
            android:filter="true"
            android:gravity="fill"
            android:src="@drawable/ella_google_g" />
    </item>
</layer-list>
"""
)
print("补丁OK 生成 ella_google_toolbar 26dp 白圆谷歌图标")

# 描边色：浅色浅灰、深色在深底上可见的灰，白圆本体两套一致。
patch(
    FOCUS / "app/src/main/res/values/colors.xml",
    '    <color name="toolbarUrlBackground">@color/photonLightGrey05</color>\n',
    '    <color name="toolbarUrlBackground">@color/photonLightGrey05</color>\n'
    '    <color name="ella_google_circle_stroke">#DADCE0</color>\n',
    "谷歌圆描边色（浅色）",
)
patch(
    FOCUS / "app/src/main/res/values-night/colors.xml",
    '    <color name="toolbarUrlBackground">@color/photonInk05</color>\n',
    '    <color name="toolbarUrlBackground">@color/photonInk05</color>\n'
    '    <color name="ella_google_circle_stroke">#80868B</color>\n',
    "谷歌圆描边色（深色）",
)

# 文案：谷歌图标与标签按钮的无障碍描述。
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_google_search_description">使用 Google 搜索</string>
    <string name="ella_tab_counter_description">标签页，当前 %1$d 个</string>
</resources>""",
    "阶段5文案",
)

# ---------------------------------------------------------------------------
# 2. 浏览页显示态：DisplayToolbar 指示器链最左新增 40dp 谷歌图标槽
# ---------------------------------------------------------------------------
# 布局：新槽贴地址框背景左缘，原 empty 指示器改接在新槽右侧，
# 其余指示器链（empty -> tracking -> separator -> siteInfo -> origin）
# 不动。新槽 gone 时约束收拢到背景左缘，自定义标签不留空位。
patch(
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml",
    """    <ImageView
        android:id="@+id/mozac_browser_toolbar_empty_indicator"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:importantForAccessibility="no"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toStartOf="@id/mozac_browser_toolbar_background"
        app:layout_constraintTop_toTopOf="parent"
        app:srcCompat="@drawable/mozac_ic_search_24" />
""",
    """    <!-- Ella: search-engine icon slot at the far left of the indicator chain. -->
    <ImageView
        android:id="@+id/mozac_browser_toolbar_ella_google_indicator"
        tools:ignore="ContentDescription"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toStartOf="@id/mozac_browser_toolbar_background"
        app:layout_constraintTop_toTopOf="parent" />

    <ImageView
        android:id="@+id/mozac_browser_toolbar_empty_indicator"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:importantForAccessibility="no"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toEndOf="@id/mozac_browser_toolbar_ella_google_indicator"
        app:layout_constraintTop_toTopOf="parent"
        app:srcCompat="@drawable/mozac_ic_search_24" />
""",
    "DisplayToolbar 布局谷歌图标槽",
)

_display = TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/DisplayToolbar.kt"
patch(
    _display,
    "            emptyIndicator = rootView.findViewById(R.id.mozac_browser_toolbar_empty_indicator),",
    "            ellaGoogleIndicator = rootView.findViewById(R.id.mozac_browser_toolbar_ella_google_indicator),\n"
    "            emptyIndicator = rootView.findViewById(R.id.mozac_browser_toolbar_empty_indicator),",
    "DisplayToolbar views 谷歌槽",
)
patch(
    _display,
    "    val emptyIndicator: ImageView,",
    "    val ellaGoogleIndicator: ImageView,\n    val emptyIndicator: ImageView,",
    "DisplayToolbarViews 谷歌槽",
)
# API：传 null 图标即隐藏。不参与 colors/icons 的 tint 与覆盖，
# updateIndicatorVisibility 也不碰它，地址空/非空都常显（由调用方决定）。
patch(
    _display,
    "    /** Sets a lambda to be invoked when the menu is dismissed */",
    """    /**
     * Ella: shows a search-engine icon at the far left of the indicator chain, inside the URL background. The icon
     * is not tinted. Pass a null [icon] to hide the slot (e.g. for custom tabs).
     */
    fun setEllaGoogleIcon(icon: Drawable?, contentDescription: String?, listener: (() -> Unit)?) {
        if (icon == null) {
            views.ellaGoogleIndicator.setImageDrawable(null)
            views.ellaGoogleIndicator.contentDescription = null
            views.ellaGoogleIndicator.setOnClickListener(null)
            views.ellaGoogleIndicator.background = null
            views.ellaGoogleIndicator.visibility = View.GONE
            return
        }

        views.ellaGoogleIndicator.setImageDrawable(icon)
        views.ellaGoogleIndicator.contentDescription = contentDescription
        views.ellaGoogleIndicator.visibility = View.VISIBLE
        views.ellaGoogleIndicator.setOnClickListener { listener?.invoke() }

        val outValue = TypedValue()
        context.theme.resolveAttribute(
            android.R.attr.selectableItemBackgroundBorderless,
            outValue,
            true,
        )
        views.ellaGoogleIndicator.setBackgroundResource(outValue.resourceId)
    }

    /** Sets a lambda to be invoked when the menu is dismissed */""",
    "DisplayToolbar setEllaGoogleIcon API",
)

# ---------------------------------------------------------------------------
# 3. 谷歌图标接线：首页/编辑态聚焦弹键盘，浏览页显示态进搜索编辑
# ---------------------------------------------------------------------------
_input_toolbar = kt("input/InputToolbarIntegration.kt")
patch(
    _input_toolbar,
    "import mozilla.components.support.ktx.android.util.dpToPx",
    "import mozilla.components.support.ktx.android.util.dpToPx\n"
    "import mozilla.components.support.ktx.android.view.showKeyboard",
    "InputToolbarIntegration showKeyboard import",
)
patch(
    _input_toolbar,
    """        toolbar.addEditActionEnd(ellaAddonsAction)
        toolbar.addBrowserAction(ellaAddonsAction)
    }""",
    """        toolbar.addEditActionEnd(ellaAddonsAction)
        toolbar.addBrowserAction(ellaAddonsAction)

        // Ella：搜索框左侧谷歌图标，挂 EditToolbar 自带 40dp icon 槽
        // （框内左侧），点击聚焦输入框并弹键盘。edit colors 的 icon
        // tint 为 null，彩色 G 不会被染色。
        toolbar.edit.setIcon(
            AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_google_toolbar)!!,
            fragment.resources.getString(R.string.ella_google_search_description),
        )
        toolbar.edit.setIconClickListener {
            toolbar.edit.focus()
            toolbar.showKeyboard()
        }

        // Ella：首页启动停在显示模式（不自动聚焦弹键盘），显示态同样
        // 显示谷歌图标，点击进编辑模式聚焦弹键盘，与点搜索框一致。
        toolbar.display.setEllaGoogleIcon(
            AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_google_toolbar),
            fragment.resources.getString(R.string.ella_google_search_description),
        ) {
            toolbar.editMode()
        }
    }""",
    "InputToolbarIntegration 谷歌图标",
)

_browser_toolbar = kt("browser/integration/BrowserToolbarIntegration.kt")
patch(
    _browser_toolbar,
    """            onUrlClicked = {
                fragment.edit()
                false // Do not switch to edit mode
            }
""",
    """            onUrlClicked = {
                fragment.edit()
                false // Do not switch to edit mode
            }

            // Ella：地址框左侧谷歌图标，点击与点地址栏一致进搜索编辑；
            // 自定义标签不显示，图标槽保持 gone、指示器链自动收拢。
            if (customTabId == null) {
                setEllaGoogleIcon(
                    AppCompatResources.getDrawable(context, R.drawable.ella_google_toolbar),
                    context.getString(R.string.ella_google_search_description),
                ) {
                    fragment.edit()
                }
            }
""",
    "BrowserToolbarIntegration 谷歌图标",
)

# ---------------------------------------------------------------------------
# 4. 标签按钮换圆形数字：权重、显隐（tabs 非空才装配）与点击回调不动
# ---------------------------------------------------------------------------
patch(
    _browser_toolbar,
    "import mozilla.components.feature.tabs.toolbar.TabCounterToolbarButton\n",
    "",
    "删 TabCounterToolbarButton import",
)
patch(
    _browser_toolbar,
    "import org.mozilla.focus.state.Screen\n",
    "import org.mozilla.focus.state.Screen\nimport org.mozilla.focus.tabs.EllaTabCounterAction\n",
    "EllaTabCounterAction import",
)
patch(
    _browser_toolbar,
    """    private val tabsAction =
        TabCounterToolbarButton(
            lifecycleOwner = fragment,
            showTabs = {
                toolbar.hideKeyboard()
                tabCounterListener.invoke()
            },
            store = store,
            showMaskInPrivateMode = false,
            weight = { TAB_COUNTER_ACTION_WEIGHT },
        )""",
    """    private val tabsAction =
        EllaTabCounterAction(
            store = store,
            weight = { TAB_COUNTER_ACTION_WEIGHT },
        ) {
            toolbar.hideKeyboard()
            tabCounterListener.invoke()
        }""",
    "tabsAction 换圆形数字按钮",
)

# ---------------------------------------------------------------------------
# 5. 搜索框圆角 8dp -> 20dp（框高 40dp 不变）
# ---------------------------------------------------------------------------
patch(
    FOCUS / "app/src/main/res/drawable/toolbar_url_background.xml",
    '<corners android:radius="8dp" />',
    '<corners android:radius="20dp" />',
    "搜索框圆角 20dp",
)

# ---------------------------------------------------------------------------
# 收尾断言
# ---------------------------------------------------------------------------
_browser_text = _browser_toolbar.read_text()
assert "TabCounterToolbarButton" not in _browser_text, "TabCounterToolbarButton 残留"
assert "EllaTabCounterAction" in _browser_text, "EllaTabCounterAction 未接线"
assert "setEllaGoogleIcon" in _browser_text, "浏览页谷歌图标未接线"
assert "ella_google_toolbar" in _input_toolbar.read_text(), "编辑态谷歌图标未接线"
_layout_text = (
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml"
).read_text()
assert _layout_text.count("mozac_browser_toolbar_ella_google_indicator") == 2, (
    "谷歌图标槽 id 出现次数异常（定义 + empty 约束应为 2）"
)
assert 'android:radius="20dp"' in (
    FOCUS / "app/src/main/res/drawable/toolbar_url_background.xml"
).read_text(), "搜索框圆角未改到 20dp"
print("补丁OK 阶段5收尾断言通过")
print("阶段5工具栏补丁全部应用完成")

# ---------------------------------------------------------------------------
# 6. 书签接线：单例、设置页注册、菜单入口、收藏/取消收藏、首页菜单、文案。
#    数据层 EllaBookmarkStorage 与管理页 EllaBookmarksFragment 在
#    ella-src/bookmarks/ 下，由 fetch-upstream.sh 复制进源码树。
#    自定义标签（CustomTabMenu / CustomTabItem）不加书签项。
# ---------------------------------------------------------------------------

# 6.1 Components 书签单例：UI 与菜单共用同一实例，数据库名用
#     EllaBookmarkStorage 默认值（ella_bookmarks.db，固定不变）。
patch(
    kt("Components.kt"),
    "import org.mozilla.focus.addons.EllaAddonsProvider\n",
    "import org.mozilla.focus.addons.EllaAddonsProvider\n"
    "import org.mozilla.focus.bookmarks.EllaBookmarkStorage\n",
    "Components 书签 import",
)
patch(
    kt("Components.kt"),
    "    val addonManager by lazy { AddonManager(store, engine, addonsProvider, addonUpdater) }\n",
    "    val addonManager by lazy { AddonManager(store, engine, addonsProvider, addonUpdater) }\n"
    "\n"
    "    /** Ella bookmarks storage, shared by the bookmarks UI and the browser menu. */\n"
    "    val bookmarkStorage by lazy { EllaBookmarkStorage(context) }\n",
    "Components bookmarkStorage 单例",
)

# 6.2 设置页注册书签管理页 + 返回父页面为设置首页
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

# 6.3 设置首页书签行：排在扩展行旁，副标题写清一键清除不清书签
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

# 6.4 工具栏菜单项：收藏/取消收藏切换 + 打开书签列表（仅普通标签，
#     CustomTabItem 不加）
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

# 6.5 浏览页菜单：收藏星标进 shortcuts 组（图标/文案按已收藏态），
#     书签列表进 settings 组。已收藏态在 menuGroupsFor 同步查 storage
#     并按 URL 缓存：菜单每次打开都新建 BrowserMenu 实例，收藏后重开
#     菜单即刷新；同一菜单打开期间的重复状态发射只命中缓存，不重复查库。
_browser_menu = kt("menu/browser/BrowserMenu.kt")
patch(
    _browser_menu,
    "import org.mozilla.focus.R\n",
    "import org.mozilla.focus.R\nimport org.mozilla.focus.bookmarks.EllaBookmarkStorage\n",
    "BrowserMenu 书签 import",
)
patch(
    _browser_menu,
    """class BrowserMenu(
    private val browserStore: BrowserStore,
    private val appStore: AppStore,
    context: Context,
) : MenuItems {
    private val reporterIcon = WebCompatReporterIcon(context, browserStore) { webCompatReporterAction() }
""",
    """class BrowserMenu(
    private val browserStore: BrowserStore,
    private val appStore: AppStore,
    context: Context,
    private val bookmarkStorage: EllaBookmarkStorage,
) : MenuItems {
    private val reporterIcon = WebCompatReporterIcon(context, browserStore) { webCompatReporterAction() }

    // Ella: cache the bookmarked lookup per URL for the lifetime of this menu instance.
    private var cachedBookmarkUrl: String? = null
    private var cachedIsBookmarked: Boolean = false

    private fun isBookmarked(url: String): Boolean {
        if (url != cachedBookmarkUrl) {
            cachedBookmarkUrl = url
            cachedIsBookmarked = bookmarkStorage.isBookmarked(url)
        }
        return cachedIsBookmarked
    }
""",
    "BrowserMenu bookmarkStorage 与缓存",
)
patch(
    _browser_menu,
    "        val isShortcut = appState.topSites.any { it.url == url }\n",
    "        val isShortcut = appState.topSites.any { it.url == url }\n"
    "        val bookmarkUrl = url?.takeIf { EllaBookmarkStorage.sanitizeUrl(it) != null }\n"
    "        val canBookmark = bookmarkUrl != null\n"
    "        val isBookmarked = bookmarkUrl?.let { isBookmarked(it) } ?: false\n",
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

# 6.6 单例注入：BrowserMenu 与 MenuMiddleware 共用 components.bookmarkStorage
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
                bookmarkStorage = toolbar.context.components.bookmarkStorage,
            )""",
    "BrowserToolbarIntegration BrowserMenu 注入书签单例",
)
patch(
    _browser_toolbar,
    "            applicationScope = components.applicationScope,\n",
    "            applicationScope = components.applicationScope,\n"
    "            bookmarkStorage = components.bookmarkStorage,\n",
    "BrowserToolbarIntegration MenuMiddleware 注入书签单例",
)

# 6.7 MenuMiddleware 分发：书签列表开 Page.Bookmarks；收藏项在
#     applicationScope 的 IO 上切换收藏（已收藏则删除该 URL 的全部
#     书签），结果经回调 Snackbar 提示。遥测为空分支（不外发）。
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
    "import org.mozilla.focus.R\n"
    "import org.mozilla.focus.bookmarks.EllaBookmarkStorage\n"
    "import org.mozilla.focus.GleanMetrics.Browser\n",
    "MenuMiddleware 书签 import",
)
patch(
    _menu_middleware,
    "    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,\n",
    "    private val bookmarkStorage: EllaBookmarkStorage,\n"
    "    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,\n",
    "MenuMiddleware bookmarkStorage 参数",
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
     * Toggles the bookmark for the current tab: deletes every bookmark with the same URL if already bookmarked,
     * otherwise adds one with the tab title (or domain) at the top level. Runs on IO in [applicationScope] so the
     * write survives menu dismissal, then reports the result via [BrowserMenuCallbacks.showBookmarkSnackBar].
     */
    private fun toggleBookmark() {
        val tab = currentTab ?: return
        val url = tab.content.url
        val title = tab.content.titleOrDomain
        applicationScope.launch(ioDispatcher) {
            val messageRes =
                runCatching {
                    val existing = bookmarkStorage.findByUrl(url)
                    if (existing.isNotEmpty()) {
                        bookmarkStorage.deleteNodes(existing.map { it.id })
                        R.string.ella_bookmark_removed
                    } else {
                        bookmarkStorage.addBookmark(title = title, url = url)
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

# 6.8 Snackbar 回调：照 showShortcutAddedSnackBar 模式，文案资源由
#     MenuMiddleware 按加入/取消/失败传入，BrowserFragment 显示。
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
        // The bookmark write finishes asynchronously; the view may already be gone.
        val rootView = view ?: return
        FocusSnackbar.make(rootView).setText(rootView.context.getString(messageRes)).show()
    }
""",
    "BrowserFragment showBookmarkSnackBar",
)

# 6.9 首页菜单书签项：HomeMenuItem / HomeMenu / UrlInputFragment 分发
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

# 6.10 书签文案（与扩展文案同口径，只写 values/strings.xml）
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

# ---------------------------------------------------------------------------
# 书签接线收尾断言
# ---------------------------------------------------------------------------
assert "Bookmarks(EllaBookmarksFragment::class.java)" in kt("state/AppState.kt").read_text(), (
    "Page.Bookmarks 未注册"
)
assert "Page.Bookmarks to Screen.Settings.Page.Start" in kt("state/AppReducer.kt").read_text(), (
    "书签父页面未注册"
)
assert "val bookmarkStorage by lazy { EllaBookmarkStorage(context) }" in kt(
    "Components.kt"
).read_text(), "bookmarkStorage 单例未接线"
assert _browser_toolbar.read_text().count("bookmarkStorage =") == 2, (
    "BrowserToolbarIntegration 书签单例注入应为 2 处（BrowserMenu + MenuMiddleware）"
)
_browser_menu_text = _browser_menu.read_text()
assert "mozac_ic_bookmark_fill_24" in _browser_menu_text, "已收藏图标未接线"
assert "ToolbarMenu.Item.AddBookmark" in _browser_menu_text, "收藏菜单项未接线"
assert "ToolbarMenu.Item.Bookmarks" in _browser_menu_text, "书签列表菜单项未接线"
_menu_middleware_text = _menu_middleware.read_text()
assert "toggleBookmark()" in _menu_middleware_text, "toggleBookmark 未分发"
assert "Page.Bookmarks" in _menu_middleware_text, "书签列表分发未接线"
assert "Bookmark" not in kt("menu/browser/CustomTabMenu.kt").read_text(), (
    "自定义标签菜单不应有书签项"
)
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
print("补丁OK 书签接线收尾断言通过")

# ---------------------------------------------------------------------------
# 7. 打开软件不自动聚焦搜索框
# ---------------------------------------------------------------------------
# 上游首页两处无条件 editMode()（initializeViewStates + onResume 首次），
# editMode 内部 edit.focus() 弹键盘，即打开软件自动聚焦。改法：只有覆盖层
# （isOverlay，用户在浏览页点了地址栏编辑现有网页）才自动进编辑聚焦；
# 首页停在显示模式，用户点搜索框（DisplayToolbar 默认 onUrlClicked 进
# editMode）或谷歌图标（上面 display 图标点击 editMode）才聚焦弹键盘。
patch(
    _url_input,
    """        if (!isInitialized) {
            // Explicitly switching to "edit mode" here in order to focus the toolbar and select
            // all text in it. We only want to do this once per fragment.
            binding.browserToolbar.editMode()
            isInitialized = true
        }""",
    """        if (!isInitialized) {
            // Ella: only auto-focus when editing an existing tab's URL (overlay).
            // On the home screen stay in display mode so opening the app does
            // not focus the search box or pop up the keyboard; tapping the
            // search box or the Google icon enters edit mode and focuses.
            if (isOverlay) {
                binding.browserToolbar.editMode()
            }
            isInitialized = true
        }""",
    "UrlInputFragment onResume 不自动聚焦",
)
patch(
    _url_input,
    """        binding.browserToolbar.editMode()
        setHomeMenu()""",
    """        // Ella: home stays in display mode (no auto-focus/keyboard on open);
        // the overlay editing an existing tab still starts in edit mode.
        if (isOverlay) {
            binding.browserToolbar.editMode()
        } else {
            binding.browserToolbar.displayMode()
        }
        setHomeMenu()""",
    "UrlInputFragment initializeViewStates 不自动聚焦",
)
_url_input_text = _url_input.read_text()
assert _url_input_text.count("binding.browserToolbar.editMode()") == 2, (
    "UrlInputFragment editMode 应只剩覆盖层两处"
)
assert _url_input_text.count("if (isOverlay) {") >= 2, "覆盖层聚焦条件未接线"
assert "toolbar.display.setEllaGoogleIcon(" in _input_toolbar.read_text(), (
    "首页显示态谷歌图标未接线"
)
print("补丁OK 打开软件不自动聚焦断言通过")
print("阶段5书签接线补丁全部应用完成")
