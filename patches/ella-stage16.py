#!/usr/bin/env python3
"""Ella 阶段16：首页显示标签圆按钮。

首页布局在三点菜单左侧加 40dp ComposeView，与浏览页共用
EllaTabCounterButton（22dp 圆，40dp 触摸区左右间隙各 9dp）；
无标签时数字默认 1（见 EllaTabCounterAction），有标签显示实际数。
点击打开与浏览页相同的 TabsPopup 标签列表。显隐与首页三点
menuView 同步：覆盖层编辑现有网页、输入文字时一起隐藏。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


# 1. 首页布局：三点菜单左侧加标签圆按钮容器（40dp，与菜单同宽）
layout = FOCUS / "app/src/main/res/layout/fragment_urlinput.xml"
patch(
    layout,
    """                <androidx.compose.ui.platform.ComposeView
                    android:id="@+id/menuView"
                    android:layout_width="40dp"
                    android:layout_height="56dp" />""",
    """                <androidx.compose.ui.platform.ComposeView
                    android:id="@+id/tabCounterView"
                    android:layout_width="40dp"
                    android:layout_height="40dp"
                    android:layout_gravity="center_vertical" />

                <androidx.compose.ui.platform.ComposeView
                    android:id="@+id/menuView"
                    android:layout_width="40dp"
                    android:layout_height="56dp" />""",
    "首页布局标签圆按钮容器",
)

# 2. UrlInputFragment 接线
frag = FOCUS / "app/src/main/java/org/mozilla/focus/fragment/UrlInputFragment.kt"
patch(
    frag,
    "import android.view.LayoutInflater\n",
    "import android.view.Gravity\nimport android.view.LayoutInflater\n",
    "UrlInputFragment Gravity import",
)
patch(
    frag,
    "import org.mozilla.focus.state.Screen\n",
    "import org.mozilla.focus.session.ui.TabsPopup\n"
    "import org.mozilla.focus.state.Screen\n"
    "import org.mozilla.focus.tabs.EllaTabCounterButton\n",
    "UrlInputFragment 标签圆 import",
)
patch(
    frag,
    "    private val toolbarIntegration = ViewBoundFeatureWrapper<InputToolbarIntegration>()\n",
    "    private val toolbarIntegration = ViewBoundFeatureWrapper<InputToolbarIntegration>()\n"
    "    private var tabsPopup: TabsPopup? = null\n",
    "UrlInputFragment tabsPopup 字段",
)

# 首页初始化显示、覆盖层隐藏，与 menuView 同步
patch(
    frag,
    """                    if (requireContext().settings.oledThemeSelected) {
                        R.drawable.ella_oled_home_background
                    } else {
                        R.drawable.home_background
                    },
                )
            binding.dismissView.isVisible = false
            binding.menuView.isVisible = true""",
    """                    if (requireContext().settings.oledThemeSelected) {
                        R.drawable.ella_oled_home_background
                    } else {
                        R.drawable.home_background
                    },
                )
            binding.dismissView.isVisible = false
            binding.menuView.isVisible = true
            binding.tabCounterView.isVisible = true""",
    "首页标签圆显示",
)
patch(
    frag,
    """                } else {
                    currentTab.content.url
                }
            binding.menuView.isVisible = false""",
    """                } else {
                    currentTab.content.url
                }
            binding.menuView.isVisible = false
            binding.tabCounterView.isVisible = false""",
    "覆盖层标签圆隐藏",
)
# 输入文字隐藏、清空恢复，与 menuView 同步
patch(
    frag,
    """        } else {
            binding.menuView.isVisible = false

            if (!isOverlay && !binding.dismissView.isVisible) {""",
    """        } else {
            binding.menuView.isVisible = false
            binding.tabCounterView.isVisible = false

            if (!isOverlay && !binding.dismissView.isVisible) {""",
    "输入时标签圆隐藏",
)
patch(
    frag,
    """        if (!isOverlay) {
            binding.dismissView.isVisible = false
            binding.menuView.isVisible = true
        }""",
    """        if (!isOverlay) {
            binding.dismissView.isVisible = false
            binding.menuView.isVisible = true
            binding.tabCounterView.isVisible = true
        }""",
    "清空恢复标签圆显示",
)

# setHomeMenu 同时装配标签圆内容与点击（打开标签列表弹窗）
patch(
    frag,
    """    private fun setHomeMenu() {
        binding.menuView.apply {""",
    """    private fun setHomeMenu() {
        binding.tabCounterView.apply {
            setViewCompositionStrategy(ViewCompositionStrategy.DisposeOnViewTreeLifecycleDestroyed)
            setContent {
                FocusTheme {
                    EllaTabCounterButton(store = requireComponents.store) {
                        showTabsPopup()
                    }
                }
            }
        }
        binding.menuView.apply {""",
    "首页标签圆装配",
)
patch(
    frag,
    """    private fun handleHomeMenuItem(menuItem: HomeMenuItem) {""",
    """    private fun showTabsPopup() {
        if (tabsPopup?.isShowing == true) {
            return
        }
        view?.hideKeyboard()
        // 与浏览页相同：post 避开键盘收起的窗口过渡期显示弹窗。
        binding.browserToolbar.post {
            val toolbar = _binding?.browserToolbar ?: return@post
            if (!isAdded || isRemoving || tabsPopup?.isShowing == true) {
                return@post
            }
            tabsPopup =
                TabsPopup(toolbar, requireComponents, requireActivity()).also {
                    it.showAsDropDown(toolbar, 0, 0, Gravity.END)
                }
        }
    }

    private fun handleHomeMenuItem(menuItem: HomeMenuItem) {""",
    "首页标签圆点击打开标签列表",
)

# 收尾断言
_layout_text = layout.read_text()
assert _layout_text.count("@+id/tabCounterView") == 1, "首页标签圆容器未接线"
_frag_text = frag.read_text()
for _token in ["EllaTabCounterButton(store = requireComponents.store)",
               "binding.tabCounterView.isVisible = true",
               "binding.tabCounterView.isVisible = false",
               "TabsPopup(toolbar, requireComponents, requireActivity())"]:
    assert _token in _frag_text, _token
print("补丁OK 阶段16收尾断言通过")
