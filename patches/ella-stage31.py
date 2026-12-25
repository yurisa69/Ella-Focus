#!/usr/bin/env python3
"""Ella 阶段31：扩展双模式对齐（方案一）。

扩展上下文、选项页真标签、内部设置/popup 会话、安装后设置链接
五处分区统一跟随高级隐私模式开关 ellaPrivacyMode，照正式版
Fenix isInPrivateBrowsingMode = { mode.isPrivate } 口径。
本阶段逐处核对现写法，任一处漂移即构建失败，不静默放行。
"""
import pathlib

ROOT = pathlib.Path.cwd()
KT = ROOT / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus"

checks = [
    (KT / "FocusApplication.kt",
     "isInPrivateBrowsingMode = { components.settings.ellaPrivacyMode }",
     "扩展上下文跟随开关"),
    (KT / "addons/EllaAddonsFragment.kt",
     "val mode = requireContext().settings.ellaPrivacyMode",
     "选项页标签跟随开关"),
    (KT / "addons/EllaWebExtensionPromptFeature.kt",
     "val mode = context.settings.ellaPrivacyMode",
     "安装后链接跟随开关"),
    (KT / "addons/EllaAddonPopupBaseFragment.kt",
     "val mode = requireContext().components.settings.ellaPrivacyMode",
     "popup/内部设置会话跟随开关"),
    (KT / "addons/EllaAddonPopupBaseFragment.kt",
     "private = mode,",
     "自定义标签状态与引擎同分区"),
]
for path, needle, label in checks:
    s = path.read_text()
    assert s.count(needle) >= 1, (label, s.count(needle), path)
    print("核对OK", label)
print("阶段31完成：扩展双模式五处分区统一跟随开关")
