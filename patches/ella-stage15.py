#!/usr/bin/env python3
"""Ella 阶段15：三点菜单圆点按当前标签实际模式区分。

首页与网页右上角共用 menu/MenuButton.kt，上游用方形省略号图标
（mozac_ic_ellipsis_vertical_24，2.5 方块）。改自绘三圆点：
直径 3.9dp、间距 2.2dp，双模式大小间距一致。普通标签三点同标签圆按钮色，
隐私标签上红 #EA4335、中黄 #FBBC04、下绿 #34A853。
模式取当前选中标签 content.private，不看高级开关；无选中标签
（首页尚无标签）时回退开关值。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


menu = FOCUS / "app/src/main/java/org/mozilla/focus/menu/MenuButton.kt"

patch(
    menu,
    "import androidx.compose.foundation.layout.Box\n",
    "import androidx.compose.foundation.background\n"
    "import androidx.compose.foundation.layout.Arrangement\n"
    "import androidx.compose.foundation.layout.Box\n"
    "import androidx.compose.foundation.layout.Column\n"
    "import androidx.compose.foundation.layout.size\n",
    "MenuButton 圆点布局 import",
)
patch(
    menu,
    "import androidx.compose.foundation.layout.width\n",
    "import androidx.compose.foundation.layout.width\n"
    "import androidx.compose.foundation.shape.CircleShape\n",
    "MenuButton CircleShape import",
)
patch(menu, "import androidx.compose.material3.Icon\n", "", "MenuButton 删 Icon import")
patch(
    menu,
    "import androidx.compose.ui.platform.LocalDensity\n",
    "import androidx.compose.ui.platform.LocalContext\n"
    "import androidx.compose.ui.platform.LocalDensity\n",
    "MenuButton LocalContext import",
)
patch(menu, "import androidx.compose.ui.res.painterResource\n", "", "MenuButton 删 painterResource import")
patch(
    menu,
    "import mozilla.components.compose.base.button.IconButton\n",
    "import mozilla.components.browser.state.selector.selectedTab\n"
    "import mozilla.components.compose.base.button.IconButton\n",
    "MenuButton selectedTab import",
)
patch(
    menu,
    "import mozilla.components.compose.menu.store.MenuStore\n",
    "import mozilla.components.compose.menu.store.MenuStore\n"
    "import mozilla.components.lib.state.ext.observeAsComposableState\n",
    "MenuButton 当前标签 import",
)
patch(menu, "import mozilla.components.ui.icons.R as iconsR\n", "", "MenuButton 删 iconsR import")
patch(
    menu,
    "import org.mozilla.focus.R\n",
    "import org.mozilla.focus.R\nimport org.mozilla.focus.ext.components\nimport org.mozilla.focus.theme.resolveAttribute\n",
    "MenuButton components import",
)

patch(
    menu,
    """    var isMenuShown by remember { mutableStateOf(false) }
    val view = LocalView.current
""",
    """    var isMenuShown by remember { mutableStateOf(false) }
    val view = LocalView.current
    val context = LocalContext.current
    val isPrivateTab by
        context.components.store.observeAsComposableState { state ->
            state.selectedTab?.content?.private ?: context.components.settings.ellaPrivacyMode
        }
""",
    "MenuButton 当前标签实际模式",
)

patch(
    menu,
    """            Icon(
                painter = painterResource(iconsR.drawable.mozac_ic_ellipsis_vertical_24),
                contentDescription = null,
            )
""",
    """            Column(verticalArrangement = Arrangement.spacedBy(2.2.dp)) {
                val normalDotColor = androidx.compose.ui.res.colorResource(context.theme.resolveAttribute(org.mozilla.focus.R.attr.primaryText))
                val dotColors =
                    if (isPrivateTab) {
                        listOf(Color(0xFFEA4335), Color(0xFFFBBC04), Color(0xFF34A853))
                    } else {
                        listOf(normalDotColor, normalDotColor, normalDotColor)
                    }
                dotColors.forEach { dotColor ->
                    Box(
                        modifier =
                            Modifier.size(3.9.dp).background(dotColor, CircleShape)
                    )
                }
            }
""",
    "MenuButton 三圆点红黄绿",
)

s = menu.read_text()
assert "mozac_ic_ellipsis_vertical_24" not in s, "方形三点图标残留"
assert "0xFFEA4335" in s and "0xFFFBBC04" in s and "0xFF34A853" in s, "红黄绿缺失"
assert "selectedTab?.content?.private" in s, "未按当前标签实际模式"
print("补丁OK 阶段15 收尾断言")
