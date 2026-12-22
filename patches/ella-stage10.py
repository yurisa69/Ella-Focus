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

# 下载通知渠道在应用启动时就创建，系统通知类别里能看到下载一项，
# 不等第一次下载。渠道 ID 与 feature-downloads 一致。
APP = ROOT / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus/FocusApplication.kt"
a = APP.read_text()
anchor = "        super.onCreate()"
assert a.count(anchor) >= 1, "FocusApplication onCreate anchor"
channel_code = anchor + """
        run {
            val manager =
                getSystemService(android.app.NotificationManager::class.java)
            manager?.createNotificationChannel(
                android.app.NotificationChannel(
                    "mozac.feature.downloads.generic",
                    "下载",
                    android.app.NotificationManager.IMPORTANCE_DEFAULT,
                )
            )
        }"""
if "mozac.feature.downloads.generic" not in a:
    a = a.replace(anchor, channel_code, 1)
    APP.write_text(a)
print("补丁OK 下载通知渠道启动创建")

# 底部安全区域透明，跟随页面颜色一体化，不再紫色一条
STYLES = ROOT / "mobile/android/focus-android/app/src/main/res/values/styles.xml"
st = STYLES.read_text()
anchor = '<item name="android:windowBackground">@color/modal_background</item>'
assert anchor in st, "AppTheme anchor"
if "ella_nav_transparent" not in st:
    st = st.replace(anchor, anchor + """
        <!-- ella_nav_transparent -->
        <item name="android:navigationBarColor">@android:color/transparent</item>
        <item name="android:enforceNavigationBarContrast">false</item>""", 1)
    STYLES.write_text(st)
print("补丁OK 底部导航透明")
