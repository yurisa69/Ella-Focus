#!/usr/bin/env python3
"""Ella 阶段8补丁：删工具栏垃圾桶，清除浏览数据进三点菜单。

在上游稀疏取片根目录运行，前提是阶段3-7补丁已先行应用（垃圾桶
图标 tint 已被阶段7改走 attr，故删除只能在本阶段做，锚点按
阶段7后的形态写）。逐处断言锚点唯一，锚点对不上直接失败，
避免上游升版后静默打错。

内容：
1) 删浏览页工具栏左侧垃圾桶：eraseAction 定义、navigation
   装配、erase CFR（observeEraseCfr/onDismiss/启停/scope）、
   构造参数 eraseActionListener 与 BrowserFragment 传参、随之
   无用的 import 一并删。平板 navigation 按钮（后退/前进/刷新）
   不动。垃圾桶删后手机端 navigation 容器为空保持 GONE，地址
   胶囊背景补 layout_goneMarginStart 8dp，胶囊左缘距屏左缘
   8dp（与编辑态胶囊 layout_marginStart 8dp、首页显示态
   DisplayMargins goneStart 8dp 一致）；平板 navigation 可见时
   gone 边距不生效，胶囊仍贴 navigation 右缘。
2) 清除进三点菜单：ToolbarMenu.Item.Erase + BrowserMenu
   eraseItem（文案「清除浏览数据」、垃圾桶图标，排在书签与
   设置之间）+ BrowserMenuCallbacks.eraseCallback +
   BrowserFragment 接 erase(shouldEraseAllTabs = true)（与原
   垃圾桶行为一致：清全部标签与浏览数据）+ MenuMiddleware
   分发与遥测空分支（不新增遥测）。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
TOOLBAR = ROOT / "mobile/android/android-components/components/browser/toolbar"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


_browser_toolbar = kt("browser/integration/BrowserToolbarIntegration.kt")
_browser_fragment = kt("fragment/BrowserFragment.kt")

# ---------------------------------------------------------------------------
# 1. 删垃圾桶：定义 / navigation 装配 / CFR / 参数 / 无用 import
# ---------------------------------------------------------------------------
for _import in [
    "import android.widget.LinearLayout\n",
    "import androidx.cardview.R as cardViewR\n",
    "import androidx.compose.material3.Text\n",
    "import androidx.compose.ui.res.colorResource\n",
    "import androidx.compose.ui.unit.dp\n",
    "import androidx.core.view.children\n",
    "import kotlinx.coroutines.flow.mapNotNull\n",
    "import mozilla.components.browser.toolbar.R as toolbarR\n",
    "import mozilla.components.compose.cfr.CFRPopup\n",
    "import mozilla.components.compose.cfr.CFRPopupBackground\n",
    "import mozilla.components.compose.cfr.CFRPopupProperties\n",
    "import mozilla.components.ui.icons.R as iconsR\n",
    "import org.mozilla.focus.GleanMetrics.TabCount\n",
    "import org.mozilla.focus.state.AppAction\n",
    "import org.mozilla.focus.ui.theme.focusTypography\n",
]:
    patch(_browser_toolbar, _import, "", f"删垃圾桶/CFR 后无用 import {_import.strip()}")

patch(
    _browser_toolbar,
    "    private val eraseActionListener: () -> Unit,\n",
    "",
    "删 eraseActionListener 构造参数",
)
patch(
    _browser_fragment,
    "                eraseActionListener = { erase(shouldEraseAllTabs = true) },\n",
    "",
    "删 BrowserFragment eraseActionListener 传参",
)
patch(
    _browser_toolbar,
    "    @VisibleForTesting internal var eraseTabsCfrScope: CoroutineScope? = null\n\n",
    "",
    "删 erase CFR scope",
)
patch(
    _browser_toolbar,
    """    private val eraseAction =
        BrowserToolbar.Button(
            imageDrawable =
                AppCompatResources.getDrawable(
                    toolbar.context,
                    iconsR.drawable.mozac_ic_delete_24,
                )!!,
            contentDescription = toolbar.context.getString(R.string.content_description_erase),
            iconTintColorResource =
                toolbar.context.theme.resolveAttribute(R.attr.primaryText),
            listener = {
                val openedTabs = store.state.tabs.size
                TabCount.eraseButtonTapped.record(TabCount.EraseButtonTappedExtra(openedTabs))

                eraseActionListener.invoke()
            },
        )
""",
    "",
    "删 eraseAction 定义",
)
patch(
    _browser_toolbar,
    """        if (isCustomTab == false) {
            toolbar.addNavigationAction(eraseAction)
            setUrlBackground()
        }""",
    """        if (isCustomTab == false) {
            setUrlBackground()
        }""",
    "删垃圾桶 navigation 装配",
)
patch(
    _browser_toolbar,
    """        if (store.state.findCustomTabOrSelectedTab(customTabId)?.isCustomTab() == false) {
            setBrowserActionButtons()
            observeEraseCfr()
        } else {""",
    """        if (store.state.findCustomTabOrSelectedTab(customTabId)?.isCustomTab() == false) {
            setBrowserActionButtons()
        } else {""",
    "删 erase CFR 启动",
)
patch(
    _browser_toolbar,
    """    @VisibleForTesting
    internal fun observeEraseCfr() {
        eraseTabsCfrScope =
            fragment.components?.appStore?.flowScoped(dispatcher = coroutineDispatcher) { flow ->
                flow
                    .mapNotNull { state -> state.showEraseTabsCfr }
                    .distinctUntilChanged()
                    .collect { showEraseCfr ->
                        if (showEraseCfr) {
                            val eraseActionView =
                                toolbar
                                    .findViewById<LinearLayout>(toolbarR.id.mozac_browser_toolbar_navigation_actions)
                                    .children
                                    .last()
                            CFRPopup(
                                    anchor = eraseActionView,
                                    properties =
                                        CFRPopupProperties(
                                            popupWidth = 256.dp,
                                            popupAlignment = CFRPopup.PopupAlignment.INDICATOR_CENTERED_IN_ANCHOR,
                                            popupBodyColors =
                                                CFRPopupBackground.Colors(
                                                    listOf(
                                                        ContextCompat.getColor(
                                                            fragment.requireContext(),
                                                            R.color.cfr_pop_up_shape_end_color,
                                                        ),
                                                        ContextCompat.getColor(
                                                            fragment.requireContext(),
                                                            R.color.cfr_pop_up_shape_start_color,
                                                        ),
                                                    )
                                                ),
                                            dismissButtonColor =
                                                ContextCompat.getColor(
                                                    fragment.requireContext(),
                                                    cardViewR.color.cardview_light_background,
                                                ),
                                            popupVerticalOffset = 0.dp,
                                        ),
                                    onDismiss = { onDismissEraseTabsCfr() },
                                    text = {
                                        Text(
                                            style = focusTypography.cfrTextStyle,
                                            text = fragment.getString(R.string.cfr_for_toolbar_delete_icon2),
                                            color = colorResource(R.color.cfr_text_color),
                                        )
                                    },
                                )
                                .apply {
                                    show()
                                }
                        }
                    }
            }
    }

    private fun onDismissEraseTabsCfr() {
        fragment.components?.appStore?.dispatch(AppAction.ShowEraseTabsCfrChange(false))
    }

""",
    "",
    "删 erase CFR 函数",
)
patch(
    _browser_toolbar,
    "        stopObserverEraseTabsCfrChanges()\n",
    "",
    "删 erase CFR 停止调用",
)
patch(
    _browser_toolbar,
    """    @VisibleForTesting
    internal fun stopObserverEraseTabsCfrChanges() {
        eraseTabsCfrScope?.cancel()
    }
""",
    "",
    "删 erase CFR 停止函数",
)

# 胶囊左边距：navigation 空容器 GONE 时 goneMarginStart 8dp。
patch(
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml",
    """        app:layout_constraintEnd_toStartOf="@+id/mozac_browser_toolbar_browser_actions"
        app:layout_constraintStart_toEndOf="@+id/mozac_browser_toolbar_navigation_actions"
        app:layout_constraintTop_toTopOf="parent"
        app:layout_goneMarginEnd="0dp" />""",
    """        app:layout_constraintEnd_toStartOf="@+id/mozac_browser_toolbar_browser_actions"
        app:layout_constraintStart_toEndOf="@+id/mozac_browser_toolbar_navigation_actions"
        app:layout_constraintTop_toTopOf="parent"
        app:layout_goneMarginStart="8dp"
        app:layout_goneMarginEnd="0dp" />""",
    "胶囊 goneMarginStart 8dp",
)

# ---------------------------------------------------------------------------
# 2. 清除进三点菜单
# ---------------------------------------------------------------------------
patch(
    kt("menu/ToolbarMenu.kt"),
    """        /** Opens the bookmarks manager. */
        object Bookmarks : Item()
""",
    """        /** Opens the bookmarks manager. */
        object Bookmarks : Item()

        /** Erases all tabs and browsing data. */
        object Erase : Item()
""",
    "ToolbarMenu Erase",
)
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_erase_browsing_data">清除浏览数据</string>
</resources>""",
    "清除浏览数据文案",
)
_browser_menu = kt("menu/browser/BrowserMenu.kt")
patch(
    _browser_menu,
    "                items = listOf(addonsItem(), bookmarksItem(), settingsItem()),",
    "                items = listOf(addonsItem(), bookmarksItem(), eraseItem(), settingsItem()),",
    "BrowserMenu settings 组加清除项",
)
patch(
    _browser_menu,
    """private fun settingsItem(): MenuItem =""",
    """private fun eraseItem(): MenuItem =
    menuItem(
        title = R.string.ella_erase_browsing_data,
        icon = iconsR.drawable.mozac_ic_delete_24,
        item = ToolbarMenu.Item.Erase,
    )

private fun settingsItem(): MenuItem =""",
    "BrowserMenu eraseItem",
)
patch(
    kt("menu/BrowserMenuCallbacks.kt"),
    "    val showBookmarkSnackBar: (messageRes: Int) -> Unit,\n",
    "    val showBookmarkSnackBar: (messageRes: Int) -> Unit,\n"
    "    val eraseCallback: () -> Unit,\n",
    "BrowserMenuCallbacks eraseCallback",
)
patch(
    _browser_fragment,
    "                        showBookmarkSnackBar = ::showBookmarkSnackBar,\n",
    "                        showBookmarkSnackBar = ::showBookmarkSnackBar,\n"
    "                        eraseCallback = { erase(shouldEraseAllTabs = true) },\n",
    "BrowserFragment eraseCallback 接线",
)
_menu_middleware = kt("menu/MenuMiddleware.kt")
patch(
    _menu_middleware,
    """            is ToolbarMenu.Item.Bookmarks ->
                appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks))
""",
    """            is ToolbarMenu.Item.Bookmarks ->
                appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Bookmarks))
            is ToolbarMenu.Item.Erase -> callbacks.eraseCallback()
""",
    "MenuMiddleware Erase 分发",
)
patch(
    _menu_middleware,
    "            ToolbarMenu.Item.Bookmarks -> {}\n",
    "            ToolbarMenu.Item.Bookmarks -> {}\n\n"
    "            ToolbarMenu.Item.Erase -> {}\n",
    "MenuMiddleware 遥测 when Erase 空分支",
)

# ---------------------------------------------------------------------------
# 收尾断言
# ---------------------------------------------------------------------------
_browser_text = _browser_toolbar.read_text()
for _token in [
    "eraseAction",
    "addNavigationAction",
    "observeEraseCfr",
    "eraseTabsCfrScope",
    "onDismissEraseTabsCfr",
    "stopObserverEraseTabsCfrChanges",
    "cfr_for_toolbar_delete_icon",
    "mozac_ic_delete_24",
    "content_description_erase",
    "eraseButtonTapped",
    "ShowEraseTabsCfrChange",
]:
    assert _token not in _browser_text, f"垃圾桶残留：{_token}"
assert "toolbar.addPageAction(ellaFoxAction)" in _browser_text, "狐狸 page action 被误删"
_layout_text = (
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml"
).read_text()
assert 'app:layout_goneMarginStart="8dp"' in _layout_text, "胶囊 goneMarginStart 不是 8dp"
assert "object Erase : Item()" in kt("menu/ToolbarMenu.kt").read_text(), "ToolbarMenu Erase 未接线"
_browser_menu_text = _browser_menu.read_text()
assert "eraseItem()" in _browser_menu_text, "BrowserMenu eraseItem 未接线"
assert "ToolbarMenu.Item.Erase" in _browser_menu_text, "BrowserMenu Erase 项未接线"
assert "ella_erase_browsing_data" in _browser_menu_text, "清除文案未接线"
assert "清除浏览数据" in (FOCUS / "app/src/main/res/values/strings.xml").read_text(), (
    "清除浏览数据文案缺失"
)
assert "val eraseCallback: () -> Unit" in kt("menu/BrowserMenuCallbacks.kt").read_text(), (
    "eraseCallback 未定义"
)
_fragment_text = _browser_fragment.read_text()
assert "eraseCallback = { erase(shouldEraseAllTabs = true) }" in _fragment_text, (
    "BrowserFragment eraseCallback 未接 erase(true)"
)
assert "eraseActionListener" not in _fragment_text, "BrowserFragment eraseActionListener 残留"
_middleware_text = _menu_middleware.read_text()
assert "is ToolbarMenu.Item.Erase -> callbacks.eraseCallback()" in _middleware_text, (
    "MenuMiddleware Erase 未分发"
)
assert "ToolbarMenu.Item.Erase -> {}" in _middleware_text, "MenuMiddleware Erase 遥测空分支缺失"
print("补丁OK 阶段8收尾断言通过")
print("阶段8补丁全部应用完成")
