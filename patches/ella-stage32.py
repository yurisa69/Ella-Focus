#!/usr/bin/env python3
"""Ella 阶段32：本地崩溃日志。

启动注册 UncaughtExceptionHandler 写私有目录 crash.log 并链式退出；
设置「Ella」页新增崩溃日志行（原崩溃报告行已随 stage14 删除），
点开本地日志页可复制可清空。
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

# 2. Ella 页新增崩溃日志行。原崩溃报告行与 pref_key_crash_reports
#    字符串已随 stage14 删除，stage23 又删了四行 ic_tab_new 图标；
#    锚点用现存最后一行（我们使用的库）加闭合标签，key 用字面量。
patch(
    FOCUS / "app/src/main/res/xml/mozilla_settings.xml",
    """    <androidx.preference.Preference
        android:key="@string/pref_key_libraries_we_use"
        android:layout="@layout/focus_preference_new_tab"
        android:title="@string/preference_libraries_we_use" />

</androidx.preference.PreferenceScreen>""",
    """    <androidx.preference.Preference
        android:key="@string/pref_key_libraries_we_use"
        android:layout="@layout/focus_preference_new_tab"
        android:title="@string/preference_libraries_we_use" />

    <androidx.preference.Preference
        android:key="ella_crash_log"
        android:layout="@layout/focus_preference_new_tab"
        android:title="崩溃日志" />

</androidx.preference.PreferenceScreen>""",
    "新增崩溃日志行",
)

# 3. 点击打开本地日志页。原崩溃报告点击分支已随 stage14 删除，
#    锚点用现存最后一分支（我们使用的库）加 when 闭合。
patch(
    KT / "settings/MozillaSettingsFragment.kt",
    """            resources.getString(R.string.pref_key_libraries_we_use) -> {
                requireComponents.appStore.dispatch(AppAction.OpenSettings(Screen.Settings.Page.Licenses))
            }

        }""",
    """            resources.getString(R.string.pref_key_libraries_we_use) -> {
                requireComponents.appStore.dispatch(AppAction.OpenSettings(Screen.Settings.Page.Licenses))
            }
            "ella_crash_log" -> {
                parentFragmentManager
                    .beginTransaction()
                    .replace(
                        org.mozilla.focus.R.id.container,
                        org.mozilla.focus.crash.EllaCrashLogFragment(),
                    )
                    .addToBackStack(null)
                    .commit()
            }
        }""",
    "崩溃日志入口",
)
print("阶段32补丁完成：本地崩溃日志")
