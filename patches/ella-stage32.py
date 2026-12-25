#!/usr/bin/env python3
"""Ella 阶段32：本地崩溃日志。

启动注册 UncaughtExceptionHandler 写私有目录 crash.log 并链式退出；
设置「Ella」页原崩溃报告行改名崩溃日志，点开本地日志页可复制可清空。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
KT = FOCUS / "app/src/main/java/org/mozilla/focus"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


# 1. 启动最早注册，崩溃写日志后链式原 handler 退出。
patch(
    KT / "FocusApplication.kt",
    """    override fun onCreate() {
        super.onCreate()
""",
    """    override fun onCreate() {
        super.onCreate()
        org.mozilla.focus.crash.EllaCrashLog.install(this)
""",
    "启动注册崩溃日志",
)

# 2. Ella 页崩溃行改名崩溃日志（原崩溃报告已随遥测删除、无数据）。
patch(
    FOCUS / "app/src/main/res/xml/mozilla_settings.xml",
    '        android:title="@string/preference_crashes" />',
    '        android:title="崩溃日志" />',
    "崩溃行改名",
)

# 3. 点击打开本地日志页。
patch(
    KT / "settings/MozillaSettingsFragment.kt",
    """            resources.getString(R.string.pref_key_crash_reports) -> {
                requireComponents.appStore.dispatch(AppAction.OpenSettings(Screen.Settings.Page.CrashList))
            }""",
    """            resources.getString(R.string.pref_key_crash_reports) -> {
                parentFragmentManager
                    .beginTransaction()
                    .replace(
                        org.mozilla.focus.R.id.container,
                        org.mozilla.focus.crash.EllaCrashLogFragment(),
                    )
                    .addToBackStack(null)
                    .commit()
            }""",
    "崩溃日志入口",
)
print("阶段32补丁完成：本地崩溃日志")
