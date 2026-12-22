#!/usr/bin/env python3
"""Ella 阶段10：下载通知可见。

上游下载通知渠道重要性为 LOW，完成通知不提醒、容易被系统收起，
真机看着像没有下载通知。改渠道为 IMPORTANCE_DEFAULT，
完成通知优先级抬到 HIGH。渠道已创建过的设备重要性由系统保留，
新装生效；已装设备需在系统通知设置里开下载渠道。
"""
import pathlib, sys
ROOT = pathlib.Path(sys.argv[1])
F = ROOT / "mobile/android/android-components/components/feature/downloads/src/main/java/mozilla/components/feature/downloads/DownloadNotification.kt"
s = F.read_text()
old = "NotificationManager.IMPORTANCE_LOW,"
assert s.count(old) == 1, "download channel importance anchor"
s = s.replace(old, "NotificationManager.IMPORTANCE_DEFAULT,")
F.write_text(s)
print("补丁OK 下载通知渠道默认重要性")
