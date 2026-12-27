#!/usr/bin/env python3
"""Ella Focus 阶段23：Mozilla 页改名 Ella Focus，删右侧新标签图标。

设置首页入口与页标题共用 preference_category_mozilla，改值为 Ella Focus；
帮助、隐私声明、使用条款、许可信息四行删 ic_tab_new 图标引用，
点开功能不动。
"""
import pathlib
import re

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label, count=1):
    s = p.read_text()
    assert s.count(old) == count, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


# 1. 名字改 Ella Focus（全部语言资源，产品名不翻译；与正式版 Ella 区分）。
changed = 0
for strings in sorted((FOCUS / "app/src/main/res").glob("values*/strings.xml")):
    text = strings.read_text()
    fixed, n = re.subn(
        r'<string name="preference_category_mozilla"[^>]*>[^<]*</string>',
        '<string name="preference_category_mozilla">Ella Focus</string>',
        text,
    )
    if n:
        assert n == 1, (strings, n)
        strings.write_text(fixed)
        changed += 1
assert changed > 1, changed
print("补丁OK 改名 Ella Focus 语言数", changed)

# 2. 四行右侧图标删干净。
xml = FOCUS / "app/src/main/res/xml/mozilla_settings.xml"
patch(xml, '        android:icon="@drawable/ic_tab_new"\n', "", "删四行右侧图标", count=4)
assert "ic_tab_new" not in xml.read_text()
print("补丁OK 图标残留断言")
# 3. 关于页标题改名关于。
patch(
    FOCUS / "app/src/main/java/org/mozilla/focus/widget/AboutPreference.kt",
    """        val appName = getContext().resources.getString(R.string.app_name)
        val title = getContext().resources.getString(R.string.preference_about, appName)
        setTitle(title)""",
    "        setTitle(R.string.menu_about)",
    "关于页标题改名关于",
)
print("阶段23补丁完成：Mozilla 改 Ella Focus 删图标")
