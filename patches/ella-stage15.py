#!/usr/bin/env python3
"""Ella 阶段15：三点菜单圆点按当前标签实际模式区分。

首页与网页右上角共用 menu/MenuButton.kt，上游用方形省略号图标
（mozac_ic_ellipsis_vertical_24，2.5 方块）。改自绘三圆点：
直径 3.9dp、间距 2.2dp，双模式大小间距一致。普通标签三点同标签圆按钮色，
隐私标签上红 #EA4335、中黄 #FBBC04、下绿 #34A853。
外层 Mozilla IconButton 写死 24dp 半径波纹且无关闭参数，换自写 Box
（indication=null 无圆形底色，minimumInteractiveComponentSize 保 48dp 触摸区）。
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
    "import mozilla.components.browser.state.selector.selectedTab\n",
    "MenuButton selectedTab import删IconButton",
)
patch(
    menu,
    "import androidx.compose.material3.IconButtonDefaults\n",
    "import androidx.compose.material3.LocalContentColor\n"
    "import androidx.compose.material3.minimumInteractiveComponentSize\n",
    "MenuButton 删IconButtonDefaults import",
)
patch(
    menu,
    "import androidx.compose.foundation.layout.Box\n",
    "import androidx.compose.foundation.clickable\n"
    "import androidx.compose.foundation.interaction.MutableInteractionSource\n"
    "import androidx.compose.foundation.layout.Box\n",
    "MenuButton clickable import",
)
patch(
    menu,
    "import androidx.compose.runtime.Composable\n",
    "import androidx.compose.runtime.Composable\n"
    "import androidx.compose.runtime.CompositionLocalProvider\n",
    "MenuButton CompositionLocalProvider import",
)
patch(
    menu,
    "import androidx.compose.ui.Modifier\n",
    "import androidx.compose.ui.Modifier\n"
    "import androidx.compose.ui.semantics.Role\n"
    "import androidx.compose.ui.semantics.contentDescription\n"
    "import androidx.compose.ui.semantics.semantics\n",
    "MenuButton semantics import",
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
    """        IconButton(
            onClick = {
                view.hideKeyboard()
                isMenuShown = true
            },
            contentDescription = stringResource(R.string.content_description_menu),
            colors = IconButtonDefaults.iconButtonColors(contentColor = iconTint),
        ) {
""",
    """        val menuDescription = stringResource(R.string.content_description_menu)
        CompositionLocalProvider(LocalContentColor provides iconTint) {
        Box(
            modifier =
                Modifier
                    .semantics { contentDescription = menuDescription }
                    .minimumInteractiveComponentSize()
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                        role = Role.Button,
                        onClick = {
                            view.hideKeyboard()
                            isMenuShown = true
                        },
                    ),
            contentAlignment = Alignment.Center,
        ) {
""",
    "MenuButton 去点击波纹底色",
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
        }
""",
    "MenuButton 三圆点红黄绿",
)

s = menu.read_text()
assert "mozac_ic_ellipsis_vertical_24" not in s, "方形三点图标残留"
assert "0xFFEA4335" in s and "0xFFFBBC04" in s and "0xFF34A853" in s, "红黄绿缺失"
assert "selectedTab?.content?.private" in s, "未按当前标签实际模式"
assert "indication = null" in s and "IconButton" not in s, "三点波纹未去掉"
print("补丁OK 阶段15 收尾断言")
