#!/usr/bin/env python3
"""Ella 阶段31：扩展配置固定普通分区。

镜像旧版（0b07311）固定隐私办法改固定普通：扩展上下文
isInPrivateBrowsingMode 恒 false，选项页真标签、内部设置页会话、
popup 会话、安装后设置链接均在 ella-src 固定 private=false。
双模式开关只管普通网页标签/历史；允许扩展在隐私页运行开关保留。
锚点对阶段3改过的现写法。
"""
import pathlib

ROOT = pathlib.Path.cwd()
KT = ROOT / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


app = KT / "FocusApplication.kt"
patch(
    app,
    "isInPrivateBrowsingMode = { components.settings.ellaPrivacyMode },",
    "isInPrivateBrowsingMode = { false }, // Ella：扩展配置固定普通分区",
    "扩展上下文固定普通分区",
)
