#!/usr/bin/env python3
"""Ella 阶段26：删干净 Report broken site（网站兼容性报告）。

删内置报告扩展安装、浏览器菜单与自定义标签菜单的报告项、点击处理
与计数、WebCompatReporter.kt 文件。WebCompatFeature（站点兼容修复）
保留，只删报告功能。
"""
import pathlib
import re

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
KT = FOCUS / "app/src/main/java/org/mozilla/focus"


def sub(p, pattern, repl, label, count=1, flags=0):
    s = p.read_text()
    s2, n = re.subn(pattern, repl, s, flags=flags)
    assert n == count, (label, n, p)
    p.write_text(s2)
    print("补丁OK", label)


# 1. 不再安装报告扩展。
components = KT / "Components.kt"
sub(components, r"import mozilla\.components\.feature\.webcompat\.reporter\.WebCompatReporterFeature\n", "", "删报告扩展 import")
sub(components, r"\s*WebCompatReporterFeature\.install\(this, \"focus-geckoview\"\)\n", "\n", "删报告扩展安装")

# 2. 两个菜单删报告项接线。
for name in ("BrowserMenu.kt", "CustomTabMenu.kt"):
    p = KT / "menu/browser" / name
    sub(p, r"    private val reporterIcon =.*\n(?:.*webCompatReporterAction.*\n)?", "", f"{name} 删 reporterIcon")
    if name == "BrowserMenu.kt":
        sub(
            p,
            r"combine\(browserStore\.flow\(\), reporterIcon\.flow\(\), bookmarkedState\) \{ state, icon, bookmarked ->\n                menuGroupsFor\(state, icon, bookmarked\)\n            \}",
            "combine(browserStore.flow(), bookmarkedState) { state, bookmarked ->\n                menuGroupsFor(state, bookmarked)\n            }",
            f"{name} 菜单流",
        )
        sub(p, r"menuGroupsFor\(browserStore\.state, reporterIcon\.current, bookmarkedState\.value\)",
            "menuGroupsFor(browserStore.state, bookmarkedState.value)", f"{name} currentMenuGroups")
        sub(p, r"        reportSiteIssueIcon: Drawable\?,\n", "", f"{name} 参数")
    else:
        sub(
            p,
            r"combine\(browserStore\.flow\(\), reporterIcon\.flow\(\)\) \{ state, icon -> menuGroupsFor\(state, icon\) \}",
            "browserStore.flow().let { flow -> flow.map { state -> menuGroupsFor(state) } }",
            f"{name} 菜单流",
        )
        sub(p, r"menuGroupsFor\(browserStore\.state, reporterIcon\.current\)", "menuGroupsFor(browserStore.state)", f"{name} currentMenuGroups")
        sub(p, r",\n        reportSiteIssueIcon: Drawable\?,\n", ",\n", f"{name} 参数")
    sub(p, r"        val reportSiteIssueAction = .*\n", "", f"{name} action 变量", count=1) if name == "CustomTabMenu.kt" else None
    sub(p, r"\s*reportSiteIssueTitle = [^\n]*\n", "\n", f"{name} 标题赋值")
    sub(p, r"\s*reportSiteIssueIcon = reportSiteIssueIcon,\n", "\n", f"{name} 图标赋值")
    sub(p, r"    val reportSiteIssueTitle: String\?,\n    val reportSiteIssueIcon: Drawable\?,\n", "", f"{name} 状态字段")
    sub(p, r"listOfNotNull\(findInPageItem\(\), desktopSiteItem\(\), reportSiteIssueItem\(\)\)",
        "listOfNotNull(findInPageItem(), desktopSiteItem())", f"{name} 菜单行")
    sub(
        p,
        r"private fun \w+\.reportSiteIssueItem\(\): MenuItem\? = reportSiteIssueTitle\?\.let \{ title ->.*?\n\}\n",
        "",
        f"{name} 报告项函数",
        flags=re.S,
    )

for name in ("BrowserMenu.kt", "CustomTabMenu.kt"):
    p = KT / "menu/browser" / name
    sub(p, r"import android\.graphics\.drawable\.Drawable\n", "", f"{name} Drawable import")
    sub(p, r"import mozilla\.components\.compose\.menu\.ui\.MenuItemIconDrawable\n", "", f"{name} 图标 import")

# BrowserMenu combine import 换 map。
sub(KT / "menu/browser/CustomTabMenu.kt", r"import kotlinx\.coroutines\.flow\.combine\n",
    "import kotlinx.coroutines.flow.map\n", "CustomTabMenu map import")

# 3. 点击处理与计数删干净。
middleware = KT / "menu/MenuMiddleware.kt"
sub(middleware, r"import org\.mozilla\.focus\.menu\.browser\.webCompatReporterAction\n", "", "Middleware import")
sub(
    middleware,
    r"            is ToolbarMenu\.Item\.ReportSiteIssue,\n            ToolbarMenu\.CustomTabItem\.ReportSiteIssue ->\n                browserStore\.state\.webCompatReporterAction\(currentTab\)\?\.onClick\(\)\n",
    "",
    "Middleware 点击处理",
)
# 计数行已被阶段14删遥测时一并删掉，这里有则删、无则跳过。
for pattern, label in [
    (r"            ToolbarMenu\.Item\.ReportSiteIssue -> .*\n", "Middleware 计数1"),
    (r"            ToolbarMenu\.CustomTabItem\.ReportSiteIssue -> .*\n", "Middleware 计数2"),
]:
    text = middleware.read_text()
    text2, n = re.subn(pattern, "", text)
    assert n <= 1, (label, n)
    middleware.write_text(text2)
    print("补丁OK", label, n)

# 4. 菜单事件定义删干净。
toolbar_menu = KT / "menu/ToolbarMenu.kt"
sub(toolbar_menu, r"        object ReportSiteIssue : Item\(\)\n", "", "ToolbarMenu Item")
sub(toolbar_menu, r"        object ReportSiteIssue : CustomTabItem\(\)\n", "", "ToolbarMenu CustomTabItem")

# 5. 删 WebCompatReporter.kt 文件。
reporter = KT / "menu/browser/WebCompatReporter.kt"
assert reporter.exists()
reporter.unlink()
print("补丁OK 删 WebCompatReporter.kt")

# 残留断言。
for p in KT.rglob("*.kt"):
    text = p.read_text()
    assert "WebCompatReporter" not in text, p
    assert "reportSiteIssue" not in text, p
    assert "ReportSiteIssue" not in text, p
print("阶段26补丁完成：Report broken site 删干净")
