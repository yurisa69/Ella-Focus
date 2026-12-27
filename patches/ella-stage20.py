#!/usr/bin/env python3
"""Ella 阶段20：高级设置新增「在后台播放」并按用户顺序重排。

- 顺序：隐私模式、在后台播放、允许扩展在隐私页运行、
  用外部应用打开链接、通过 USB/Wi-Fi 远程调试。
  LeakCanary 仍只在开发版显示，留在最后，不进正式版界面。
- 后台播放默认开，与此前 suspendMediaWhenInactive=false 的行为一致；
  关闭后会话不活跃时暂停媒体。拨动即时同步默认设置、引擎设置
  与所有已打开标签（含自定义标签）的会话设置。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


def kt(r):
    return FOCUS / "app/src/main/java/org/mozilla/focus" / r


# 1. 持久化偏好键，默认开。
patch(
    FOCUS / "app/src/main/res/values/preference_keys.xml",
    '    <string name="pref_key_ella_privacy_mode" translatable="false">ella_privacy_mode</string>\n',
    '    <string name="pref_key_ella_privacy_mode" translatable="false">ella_privacy_mode</string>\n'
    '    <string name="pref_key_ella_background_playback" translatable="false">ella_background_playback</string>\n',
    "后台播放偏好键",
)
patch(
    kt("utils/Settings.kt"),
    """    /** Ella 隐私模式开关。默认 false=普通模式；持久保存，直到用户在高级设置手动切换。 */
    val ellaPrivacyMode: Boolean
        get() = preferences.getBoolean(getPreferenceKey(R.string.pref_key_ella_privacy_mode), false)
""",
    """    /** Ella 隐私模式开关。默认 false=普通模式；持久保存，直到用户在高级设置手动切换。 */
    val ellaPrivacyMode: Boolean
        get() = preferences.getBoolean(getPreferenceKey(R.string.pref_key_ella_privacy_mode), false)

    /** Ella 后台播放开关。默认 true，与此前媒体不随会话不活跃暂停的行为一致。 */
    val ellaBackgroundPlayback: Boolean
        get() = preferences.getBoolean(getPreferenceKey(R.string.pref_key_ella_background_playback), true)
""",
    "Settings.ellaBackgroundPlayback",
)

# 2. 新建会话默认设置：开后台播放则不暂停，关则暂停。
patch(
    kt("Components.kt"),
    "            webFontsEnabled = !settings.shouldBlockWebFonts(),\n",
    "            webFontsEnabled = !settings.shouldBlockWebFonts(),\n"
    "            suspendMediaWhenInactive = !settings.ellaBackgroundPlayback,\n",
    "DefaultSettings 后台播放",
)

# 3. 高级页拨动即时生效：默认设置、引擎设置、已打开会话一起更新。
patch(
    kt("settings/advanced/AdvancedSettingsFragment.kt"),
    """            getString(R.string.pref_key_allow_extensions_private) -> {""",
    """            getString(R.string.pref_key_ella_background_playback) -> {
                val suspend = !sharedPreferences.getBoolean(key, true)
                val components = requireComponents
                components.engineDefaultSettings.suspendMediaWhenInactive = suspend
                components.engine.settings.suspendMediaWhenInactive = suspend
                (components.store.state.tabs + components.store.state.customTabs)
                    .mapNotNull { it.engineState.engineSession }
                    .forEach { it.settings.suspendMediaWhenInactive = suspend }
            }

            getString(R.string.pref_key_allow_extensions_private) -> {""",
    "高级页后台播放即时生效",
)

# 4. 高级页顺序与新增开关。
advanced_xml = FOCUS / "app/src/main/res/xml/advanced_settings.xml"
old_items = """        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_ella_privacy_mode"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_privacy_mode_summary"
            android:title="@string/ella_privacy_mode_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_remote_debugging"
            android:layout="@layout/focus_preference_no_icon"
            android:title="@string/preference_remote_debugging" />

        <androidx.preference.SwitchPreference
            android:defaultValue="true"
            android:key="@string/pref_key_allow_extensions_private"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_addons_private_summary"
            android:title="@string/ella_addons_private_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_open_links_in_external_app"
            android:layout="@layout/focus_preference_no_icon"
            android:title="@string/preferences_open_links_in_apps" />
"""
new_items = """        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_ella_privacy_mode"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_privacy_mode_summary"
            android:title="@string/ella_privacy_mode_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="true"
            android:key="@string/pref_key_ella_background_playback"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_background_playback_summary"
            android:title="@string/ella_background_playback_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="true"
            android:key="@string/pref_key_allow_extensions_private"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_addons_private_summary"
            android:title="@string/ella_addons_private_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_open_links_in_external_app"
            android:layout="@layout/focus_preference_no_icon"
            android:title="@string/preferences_open_links_in_apps" />

        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_remote_debugging"
            android:layout="@layout/focus_preference_no_icon"
            android:title="@string/preference_remote_debugging" />
"""
patch(advanced_xml, old_items, new_items, "高级页顺序与后台播放开关")

# 5. 文案。
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_background_playback_title">在后台播放</string>
    <string name="ella_background_playback_summary">当您切换到 Ella Focus 或其他应用程序的另一个标签或设备屏幕关闭时，允许继续播放音频。</string>
</resources>""",
    "后台播放文案",
)

# 6. 顺序断言：五项可见开关严格按用户排的顺序。
xml = advanced_xml.read_text()
keys = [
    "pref_key_ella_privacy_mode",
    "pref_key_ella_background_playback",
    "pref_key_allow_extensions_private",
    "pref_key_open_links_in_external_app",
    "pref_key_remote_debugging",
]
positions = [xml.index(k) for k in keys]
assert positions == sorted(positions), positions
print("补丁OK 高级页顺序断言")
print("阶段20补丁完成：高级设置后台播放与重排")
