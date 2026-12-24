#!/usr/bin/env python3
"""Ella 阶段21：BaseComposeFragment 顶栏右侧动作位。

密码页右上角「＋」菜单用；其他 Compose 设置页不传，保持原样。
密码页本体改动在 ella-src 的 EllaLoginsFragment.kt：
锁定提示水平居中、删导入/添加大按钮、标题下发丝分割线、
加号菜单（添加密码/导入密码/导出密码，宽 126dp）、
导出 CSV 与导入同格式 name,url,username,password。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


base = FOCUS / "app/src/main/java/org/mozilla/focus/settings/BaseComposeFragment.kt"

patch(
    base,
    "    open val showTopBar: Boolean = true\n",
    "    open val showTopBar: Boolean = true\n\n"
    "    /** Ella: optional actions at the right end of the top bar. */\n"
    "    open val topBarActions: (@Composable () -> Unit)? = null\n",
    "BaseComposeFragment topBarActions",
)
patch(
    base,
    """                        if (showTopBar) FocusTopAppBar(
                            title = title,
                            modifier = Modifier,
                            onNavigateUpClick = onNavigateUp(),
                        )""",
    """                        if (showTopBar) FocusTopAppBar(
                            title = title,
                            modifier = Modifier,
                            onNavigateUpClick = onNavigateUp(),
                            actions = topBarActions,
                        )""",
    "顶栏动作传递",
)
patch(
    base,
    """private fun FocusTopAppBar(
    title: String,
    modifier: Modifier = Modifier,
    onNavigateUpClick: () -> Unit,
) {""",
    """private fun FocusTopAppBar(
    title: String,
    modifier: Modifier = Modifier,
    onNavigateUpClick: () -> Unit,
    actions: (@Composable () -> Unit)? = null,
) {""",
    "FocusTopAppBar actions 参数",
)
patch(
    base,
    """        colors =
            TopAppBarDefaults.topAppBarColors(""",
    """        actions = { actions?.invoke() },
        colors =
            TopAppBarDefaults.topAppBarColors(""",
    "TopAppBar actions 槽",
)
print("阶段21补丁完成：顶栏动作位")
