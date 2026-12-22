#!/usr/bin/env python3
"""Ella 阶段7补丁：深黑主题档（机制照正式版 Firefox 的 OLED / Darkest 档，
配色改 Brave 深灰，不再纯黑）。

在上游稀疏取片根目录运行，前提是阶段3、4、5、6补丁已先行应用。
逐处断言锚点唯一，锚点对不上直接失败，避免上游升版后静默打错。

背景：Focus 原有浅色 / 深色 / 跟随系统三档，靠 AppCompat 夜模式 +
values-night/colors.xml 切色，夜模式只有开/关两态，没有第三套资源
限定符。正式版 Fenix 的深黑档（Theme.Oled，设置里叫 Darkest）做法是
夜模式照常开，另用一个布尔偏好 pref_key_oled_theme 区分深色与深黑，
再以 OledTheme 样式覆盖主题 attr（fenix OledThemeBase）+ Compose 的
acornOledColorScheme / oledColorPalette 实现。本补丁照此移植到 Focus：

1) 设置「通用」主题单选组在深色与跟随系统之间加第四档「深黑」
   （英文 Darkest，与正式版一致），偏好键同正式版 pref_key_oled_theme，
   与其余三档同组互斥、持久化。深色与深黑同为 MODE_NIGHT_YES，
   两档互切时夜模式不变，必须显式 recreate 才生效（照 Fenix
   CustomizationFragment.setNewTheme 的 isOledThemeApplied 判断）。
2) 档位机制照正式版，配色整套改 Brave 深灰阶梯，不再纯黑：
   底 #1B1B1F、低容器 #24242A、卡 #2A2A30、最高 #34343B、
   选中 #3A3A42、弱描边 #3D3D45。XML 层 ella_oled_* 直接写 hex；
   Compose 层以 acornOledColorScheme().copy(...) 覆盖同一阶梯，
   菜单 oledColorPalette.copy(...) 覆盖选中/弱描边/低容器。
   文字与强调容器仍取正式版 OLED 定义：文字 novaGray20 #D6D5DA，
   次要文字 novaGray40 #949297，强描边 novaGray50 #67666A，
   主容器 novaViolet70 #3E2976。搜索框抬浅到谷歌搜索框底色 #4D5055，单独
   ella_oled_url_background 与容器阶梯解耦，阶梯再变不带动它。
   与正式版的两处有意差异（保留 Focus 现深色档的品牌色，避免深黑档
   与深色档像两个软件）：XML 层强调色仍用 Focus 的 accentBright
   （photonPink40 #FF4AA2，开关/单选/链接），colorPrimary 在 Focus
   里被当表面色用（工具栏/设置栏背景），深黑档取底色 #1B1B1F
   而非正式版的 novaViolet20。
3) Focus 大量布局直引 @color、Compose 写死 Photon 色，单靠样式覆盖
   盖不住。主要表面（首页/浏览渐变底、工具栏、地址框、设置页、菜单、
   对话框、底部表、标签列表、Snackbar、证书卡）改走主题 attr：
   AppTheme 里 attr 值与原 @color 一一对应，浅色/深色/跟随系统三档
   像素不变；AppTheme.Oled 覆盖同一批 attr 为深黑参数。
4) 启动：MainActivity 在 installSplashScreen 前按偏好换
   Theme.App.Starting.Oled（启动屏深灰底、postSplash 为 AppTheme.Oled），
   EdgeToEdgeActivity 在 super.onCreate 前 setTheme(AppTheme.Oled)，
   覆盖 MainActivity 与 CustomTabActivity。网页内容偏好色方案仍报
   Dark（getPreferredColorScheme 把深黑归入 Dark，与正式版一致）。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
RES = FOCUS / "app/src/main/res"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def patch_all(path: pathlib.Path, old: str, new: str, label: str, expect: int) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == expect, f"{label}: 锚点出现 {count} 次（期望 {expect}）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}（{count} 处）")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


# ---------------------------------------------------------------------------
# 1. 偏好键与文案：键名同正式版 pref_key_oled_theme；英文 Darkest 同正式版，
#    简体中文按 Ella 叫法「深黑」（正式版简中译名是「极夜」）。
# ---------------------------------------------------------------------------
patch(
    RES / "values/preference_keys.xml",
    '    <string name="pref_key_dark_theme" translatable="false">pref_key_dark_theme</string>\n',
    '    <string name="pref_key_dark_theme" translatable="false">pref_key_dark_theme</string>\n'
    '    <string name="pref_key_oled_theme" translatable="false">pref_key_oled_theme</string>\n',
    "深黑偏好键",
)
patch(
    RES / "values/strings.xml",
    '    <string name="preference_dark_theme">Dark</string>\n',
    '    <string name="preference_dark_theme">Dark</string>\n'
    '    <!-- Preference for using darkest (OLED) theme, same wording as Firefox -->\n'
    '    <string name="preference_oled_theme">Darkest</string>\n',
    "深黑文案（英文）",
)
patch(
    RES / "values-zh-rCN/strings.xml",
    '<string name="preference_dark_theme">深色</string>',
    '<string name="preference_dark_theme">深色</string>\n'
    '  <string name="preference_oled_theme">深黑</string>',
    "深黑文案（简体中文）",
)

# ---------------------------------------------------------------------------
# 2. 设置界面：通用设置主题单选组加深黑档，排在深色与跟随系统之间
#    （正式版顺序 浅色/深色/Darkest/跟随系统）。
# ---------------------------------------------------------------------------
patch(
    RES / "xml/general_settings.xml",
    """        <org.mozilla.focus.settings.RadioButtonPreference
            android:key="@string/pref_key_dark_theme"
            android:title="@string/preference_dark_theme"
            android:layout="@layout/preference_radio_button" />
""",
    """        <org.mozilla.focus.settings.RadioButtonPreference
            android:key="@string/pref_key_dark_theme"
            android:title="@string/preference_dark_theme"
            android:layout="@layout/preference_radio_button" />

        <org.mozilla.focus.settings.RadioButtonPreference
            android:key="@string/pref_key_oled_theme"
            android:title="@string/preference_oled_theme"
            android:layout="@layout/preference_radio_button" />
""",
    "通用设置加深黑单选",
)

# ---------------------------------------------------------------------------
# 3. Settings：深黑偏好读写；网页偏好色方案把深黑归入 Dark。
# ---------------------------------------------------------------------------
patch(
    kt("utils/Settings.kt"),
    """    /** Reflects the user's explicit choice to use the dark theme. */
    var darkThemeSelected by
        booleanPreference(
            getPreferenceKey(R.string.pref_key_dark_theme),
            false,
        )
""",
    """    /** Reflects the user's explicit choice to use the dark theme. */
    var darkThemeSelected by
        booleanPreference(
            getPreferenceKey(R.string.pref_key_dark_theme),
            false,
        )

    /** Reflects the user's explicit choice to use the darkest (OLED) theme. */
    var oledThemeSelected by
        booleanPreference(
            getPreferenceKey(R.string.pref_key_oled_theme),
            false,
        )
""",
    "Settings 深黑偏好",
)
patch(
    kt("utils/Settings.kt"),
    """        return when {
            darkThemeSelected -> PreferredColorScheme.Dark
""",
    """        return when {
            oledThemeSelected -> PreferredColorScheme.Dark
            darkThemeSelected -> PreferredColorScheme.Dark
""",
    "getPreferredColorScheme 深黑归 Dark",
)

# ---------------------------------------------------------------------------
# 4. FocusApplication：启动时深黑档同样开夜模式（与深色档同为
#    MODE_NIGHT_YES，区别只在活动主题与 Compose 色板，见下）。
# ---------------------------------------------------------------------------
patch(
    kt("FocusApplication.kt"),
    """        when {
            settings.lightThemeSelected -> {
""",
    """        when {
            settings.oledThemeSelected -> {
                AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_YES)
            }

            settings.lightThemeSelected -> {
""",
    "FocusApplication 深黑开夜模式",
)

# ---------------------------------------------------------------------------
# 5. GeneralSettingsFragment：绑定深黑单选并入单选组；切换逻辑照正式版，
#    深色与深黑互切夜模式不变，靠 isOledThemeApplied 判断是否要 recreate。
#    跟随系统档原先不 recreate，从深黑切过去会残留深黑样式，一并走
#    setNewTheme 统一处理（其余档行为不变：模式变了才 recreate）。
# ---------------------------------------------------------------------------
general = kt("settings/GeneralSettingsFragment.kt")
patch(
    general,
    """    private lateinit var radioLightTheme: RadioButtonPreference
    private lateinit var radioDarkTheme: RadioButtonPreference
    private lateinit var radioDefaultTheme: RadioButtonPreference
""",
    """    private lateinit var radioLightTheme: RadioButtonPreference
    private lateinit var radioDarkTheme: RadioButtonPreference
    private lateinit var radioOledTheme: RadioButtonPreference
    private lateinit var radioDefaultTheme: RadioButtonPreference

    private var isOledThemeApplied = false
""",
    "通用设置深黑字段",
)
patch(
    general,
    """    private fun setupPreferences() {
        setupDefaultBrowserPreference()
        bindLocalePreference()
        bindLightTheme()
        bindDarkTheme()
        bindDefaultTheme()
        setupRadioGroups()
    }
""",
    """    private fun setupPreferences() {
        isOledThemeApplied = requireComponents.settings.oledThemeSelected
        setupDefaultBrowserPreference()
        bindLocalePreference()
        bindLightTheme()
        bindDarkTheme()
        bindOledTheme()
        bindDefaultTheme()
        setupRadioGroups()
    }
""",
    "通用设置绑定深黑",
)
patch(
    general,
    """    private fun bindDefaultTheme() {
""",
    """    private fun bindOledTheme() {
        radioOledTheme = requirePreference(R.string.pref_key_oled_theme)
        radioOledTheme.onClickListener {
            setNewTheme(AppCompatDelegate.MODE_NIGHT_YES, useOledTheme = true)
        }
    }

    private fun bindDefaultTheme() {
""",
    "通用设置深黑点击",
)
patch(
    general,
    """        addToRadioGroup(
            radioLightTheme,
            radioDarkTheme,
            radioDefaultTheme,
        )
""",
    """        addToRadioGroup(
            radioLightTheme,
            radioDarkTheme,
            radioOledTheme,
            radioDefaultTheme,
        )
""",
    "深黑并入主题单选组",
)
patch(
    general,
    """    private fun setNewTheme(mode: Int) {
        if (AppCompatDelegate.getDefaultNightMode() == mode) return
        AppCompatDelegate.setDefaultNightMode(mode)
        activity?.recreate()

        requireComponents.engine.settings.preferredColorScheme = requireComponents.settings.getPreferredColorScheme()
        requireComponents.sessionUseCases.reload.invoke()
    }

    private fun setDefaultTheme() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM)
        } else {
            AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_AUTO_BATTERY)
        }
    }
""",
    """    private fun setNewTheme(mode: Int, useOledTheme: Boolean = false) {
        // 深色与深黑同为 MODE_NIGHT_YES，两档互切时夜模式不变，
        // 必须靠 isOledThemeApplied 判断并显式 recreate（同正式版）。
        if (AppCompatDelegate.getDefaultNightMode() == mode && isOledThemeApplied == useOledTheme) return
        isOledThemeApplied = useOledTheme
        AppCompatDelegate.setDefaultNightMode(mode)
        activity?.recreate()

        requireComponents.engine.settings.preferredColorScheme = requireComponents.settings.getPreferredColorScheme()
        requireComponents.sessionUseCases.reload.invoke()
    }

    private fun setDefaultTheme() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            setNewTheme(AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM)
        } else {
            setNewTheme(AppCompatDelegate.MODE_NIGHT_AUTO_BATTERY)
        }
    }
""",
    "主题切换深黑 recreate",
)

# ---------------------------------------------------------------------------
# 6. 深黑配色资源：Brave 深灰阶梯直接写 hex（底 #1B1B1F、低容器
#    #24242A、卡 #2A2A30、最高 #34343B、选中 #3A3A42、弱描边
#    #3D3D45），不再纯黑；文字/强描边/强调容器仍引用 Nova 原色。
#    搜索框单独 ella_oled_url_background #4D5055（谷歌搜索框底色实测），与阶梯解耦。
# ---------------------------------------------------------------------------
patch(
    RES / "values/colors.xml",
    "</resources>",
    """    <!-- Ella 深黑配色：Brave 深灰阶梯（底 #1B1B1F、低容器 #24242A、
         卡 #2A2A30、最高 #34343B、选中 #3A3A42、弱描边 #3D3D45），
         不再纯黑；文字/强调容器仍为正式版 OLED 的 Nova 原色。
         只定义在 values（不分夜），由 AppTheme.Oled 引用。 -->
    <color name="ella_oled_background">#1B1B1F</color> <!-- 底 -->
    <color name="ella_oled_surface">#1B1B1F</color> <!-- 底 -->
    <color name="ella_oled_surface_container">#24242A</color> <!-- 低容器 -->
    <color name="ella_oled_surface_container_low">#24242A</color> <!-- 低容器 -->
    <color name="ella_oled_surface_container_high">#2A2A30</color> <!-- 卡 -->
    <color name="ella_oled_surface_container_highest">#34343B</color> <!-- 最高 -->
    <color name="ella_oled_surface_bright">#34343B</color> <!-- 最高 -->
    <color name="ella_oled_surface_variant">#2A2A30</color> <!-- 卡 -->
    <color name="ella_oled_on_surface">@color/novaGray20</color> <!-- #D6D5DA -->
    <color name="ella_oled_on_surface_variant">@color/novaGray40</color> <!-- #949297 -->
    <color name="ella_oled_outline">@color/novaGray50</color> <!-- #67666A 强描边 -->
    <color name="ella_oled_outline_variant">#3D3D45</color> <!-- 弱描边 -->
    <color name="ella_oled_primary_container">@color/novaViolet70</color> <!-- #3E2976 -->
    <color name="ella_oled_on_primary_container">@color/novaGray20</color> <!-- #D6D5DA -->
    <color name="ella_oled_secondary_container">@color/novaVioletDesaturated80</color> <!-- #281D44 -->
    <color name="ella_oled_on_secondary_container">@color/novaGray20</color> <!-- #D6D5DA -->
    <color name="ella_oled_tertiary_container">#2A2A30</color> <!-- 卡，跟 container_high -->
    <color name="ella_oled_on_tertiary_container">@color/novaGray20</color> <!-- #D6D5DA -->
    <color name="ella_oled_error_container">@color/novaRed80</color> <!-- #42121F -->
    <color name="ella_oled_on_error_container">@color/novaGray20</color> <!-- #D6D5DA -->
    <color name="ella_oled_selected">#3A3A42</color> <!-- 选中 surfaceContainerSelected -->
    <color name="ella_oled_url_background">#4D5055</color> <!-- 搜索框谷歌搜索框底色，与阶梯解耦 -->
</resources>""",
    "深黑配色资源",
)

# ---------------------------------------------------------------------------
# 7. 主题 attr：主要表面改走 attr。AppTheme 中 attr 值与原直引 @color
#    一一对应，现有三档不变；AppTheme.Oled 覆盖为深黑参数。
# ---------------------------------------------------------------------------
patch(
    RES / "values/attrs.xml",
    '    <attr name="primaryText" format="reference" />\n',
    '    <attr name="primaryText" format="reference" />\n'
    '    <!-- Ella 深黑档表面 attr：AppTheme 取原色，AppTheme.Oled 覆盖 -->\n'
    '    <attr name="ellaToolbarBackground" format="reference" />\n'
    '    <attr name="ellaUrlBackground" format="reference" />\n'
    '    <attr name="ellaDialogBackground" format="reference" />\n'
    '    <attr name="ellaSnackbarBackground" format="reference" />\n'
    '    <attr name="ellaSessionBackground" format="reference" />\n'
    '    <attr name="ellaActiveSessionBackground" format="reference" />\n'
    '    <attr name="ellaCardBackground" format="reference" />\n'
    '    <attr name="ellaHomeBackground" format="reference" />\n',
    "深黑表面 attr 定义",
)
patch(
    RES / "values/styles.xml",
    '        <item name="tabCounterTintColor">?primaryText</item>\n',
    """        <item name="tabCounterTintColor">?primaryText</item>
        <!-- Ella 深黑档表面 attr 的现行值，与原直引 @color 一一对应 -->
        <item name="ellaToolbarBackground">@color/colorPrimary</item>
        <item name="ellaUrlBackground">@color/toolbarUrlBackground</item>
        <item name="ellaDialogBackground">@color/modal_background</item>
        <item name="ellaSnackbarBackground">@color/snackbarBackground</item>
        <item name="ellaSessionBackground">@color/colorSession</item>
        <item name="ellaActiveSessionBackground">@color/colorActiveSession</item>
        <item name="ellaCardBackground">@color/certificate_details_card_background</item>
        <item name="ellaHomeBackground">@drawable/background_gradient</item>
""",
    "AppTheme 表面 attr 现行值",
)

# AppTheme.Oled 等样式追加到 styles.xml 末尾。Material3 attr 清单照
# 正式版 OledThemeBase，表面值改 Brave 深灰阶梯 ella_oled_*；
# 正式版的 colorInformationContainer 等 Acorn 自定义 attr 定义在
# Fenix 自己的 attrs.xml，Focus 资源里没有，Compose 层由菜单
# oledColorPalette.copy 覆盖，XML 层不写。popup/modal 走
# container_high 卡色，搜索框走解耦的 ella_oled_url_background。
patch(
    RES / "values/styles.xml",
    "</resources>",
    """    <!-- Ella 深黑主题：继承 AppTheme，只覆盖与深色档不同的项，
         表面走 Brave 深灰阶梯 ella_oled_*，不再纯黑。
         colorPrimary 在 Focus 里是表面色（工具栏/设置栏背景），取底色；
         强调色保留 Focus 的 accentBright 粉色，与深色档一致。 -->
    <style name="AppTheme.Oled" parent="AppTheme">
        <item name="android:windowBackground">@color/ella_oled_background</item>
        <!-- 背景用框架 android:colorBackground；Material colorBackground 等 6 项 Focus 主题不存在，构建 #52 红叉已删，Compose 层 oledColorPalette 覆盖 -->
        <item name="android:navigationBarColor">@color/ella_oled_background</item>
        <item name="android:windowLightStatusBar">false</item>
        <item name="colorPrimary">@color/ella_oled_surface</item>
        <item name="colorOnPrimary">@color/ella_oled_on_surface</item>
        <item name="colorPrimaryContainer">@color/ella_oled_primary_container</item>
        <item name="colorOnPrimaryContainer">@color/ella_oled_on_primary_container</item>
        <item name="colorSecondary">@color/novaGray20</item>
        <item name="colorOnSecondary">@color/novaGray80</item>
        <item name="colorSecondaryContainer">@color/ella_oled_secondary_container</item>
        <item name="colorOnSecondaryContainer">@color/ella_oled_on_secondary_container</item>
        <item name="colorTertiary">@color/novaViolet30</item>
        <item name="colorOnTertiary">@color/novaGray80</item>
        <item name="colorTertiaryContainer">@color/ella_oled_tertiary_container</item>
        <item name="colorOnTertiaryContainer">@color/ella_oled_on_tertiary_container</item>
        <item name="android:colorBackground">@color/ella_oled_background</item>
        <item name="colorOnBackground">@color/ella_oled_on_surface</item>
        <item name="colorSurface">@color/ella_oled_surface</item>
        <item name="colorOnSurface">@color/ella_oled_on_surface</item>
        <item name="colorSurfaceVariant">@color/ella_oled_surface_variant</item>
        <item name="colorOnSurfaceVariant">@color/ella_oled_on_surface_variant</item>
        <item name="colorError">@color/novaRed30</item>
        <item name="colorOnError">@color/novaGray80</item>
        <item name="colorErrorContainer">@color/ella_oled_error_container</item>
        <item name="colorOnErrorContainer">@color/ella_oled_on_error_container</item>
        <item name="colorOutline">@color/ella_oled_outline</item>
        <item name="colorOutlineVariant">@color/ella_oled_outline_variant</item>
        <item name="colorSurfaceBright">@color/ella_oled_surface_bright</item>
        <item name="colorSurfaceDim">@color/ella_oled_background</item>
        <item name="colorSurfaceContainer">@color/ella_oled_surface_container</item>
        <item name="colorSurfaceContainerLow">@color/ella_oled_surface_container_low</item>
        <item name="colorSurfaceContainerHigh">@color/ella_oled_surface_container_high</item>
        <item name="colorSurfaceContainerHighest">@color/ella_oled_surface_container_highest</item>
        <item name="colorSurfaceContainerLowest">@color/ella_oled_background</item>
        <item name="primaryText">@color/ella_oled_on_surface</item>
        <item name="secondaryText">@color/ella_oled_on_surface_variant</item>
        <item name="android:textColorPrimary">@color/ella_oled_on_surface</item>
        <item name="android:textColorSecondary">@color/ella_oled_on_surface_variant</item>
        <!-- colorControlNormal 是 Material/AppCompat attr，无 android: 前缀，
             与 AppTheme 现有写法一致 -->
        <item name="colorControlNormal">@color/ella_oled_on_surface</item>
        <item name="mozac_primary_text_color">@color/ella_oled_on_surface</item>
        <item name="mozac_caption_text_color">@color/ella_oled_on_surface_variant</item>
        <item name="mozac_widget_favicon_background_color">@color/ella_oled_surface_container_high</item>
        <item name="mozac_widget_favicon_border_color">@color/ella_oled_outline_variant</item>
        <item name="popupMenuBackground">@color/ella_oled_surface_container_high</item>
        <item name="android:itemBackground">@color/ella_oled_surface_container_high</item>
        <item name="preferenceTheme">@style/PreferenceTheme.Oled</item>
        <item name="alertDialogStyle">@style/DialogStyle.Oled</item>
        <item name="alertDialogTheme">@style/DialogStyle.Oled</item>
        <item name="materialAlertDialogTheme">@style/DialogStyle.Oled</item>
        <item name="bottomSheetDialogTheme">@style/AppBottomSheetDialogTheme.Oled</item>
        <item name="ellaToolbarBackground">@color/ella_oled_surface</item>
        <item name="ellaUrlBackground">@color/ella_oled_url_background</item>
        <item name="ellaDialogBackground">@color/ella_oled_surface_container_high</item>
        <item name="ellaSnackbarBackground">@color/ella_oled_surface_container_high</item>
        <item name="ellaSessionBackground">@color/ella_oled_surface</item>
        <item name="ellaActiveSessionBackground">@color/ella_oled_selected</item>
        <item name="ellaCardBackground">@color/ella_oled_surface_container_high</item>
        <item name="ellaHomeBackground">@drawable/ella_oled_home_background</item>
    </style>

    <!-- 深黑档启动屏：深灰底 #1B1B1F，启动后切 AppTheme.Oled -->
    <style name="Theme.App.Starting.Oled" parent="Theme.SplashScreen">
        <item name="windowSplashScreenBackground">@color/ella_oled_background</item>
        <item name="windowSplashScreenAnimatedIcon">@drawable/ic_splash_screen</item>
        <item name="postSplashScreenTheme">@style/AppTheme.Oled</item>
    </style>

    <style name="PreferenceTheme.Oled" parent="PreferenceTheme">
        <item name="android:textColor">@color/ella_oled_on_surface</item>
        <item name="titleTextColor">@color/ella_oled_on_surface</item>
    </style>

    <style name="DialogStyle.Oled" parent="DialogStyle">
        <item name="android:textColorPrimary">@color/ella_oled_on_surface</item>
        <item name="textColorAlertDialogListItem">@color/ella_oled_on_surface</item>
    </style>

    <style name="AppBottomSheetDialogTheme.Oled" parent="AppBottomSheetDialogTheme">
        <item name="bottomSheetStyle">@style/AppModalStyle.Oled</item>
    </style>

    <style name="AppModalStyle.Oled" parent="AppModalStyle">
        <item name="android:background">@color/ella_oled_surface_container_high</item>
    </style>
</resources>""",
    "AppTheme.Oled 样式",
)

# 深黑首页背景：深灰底（替代深色档的紫色渐变 home_background）。
(RES / "drawable/ella_oled_home_background.xml").write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<!-- Ella 深黑档首页/浏览底：深灰 #1B1B1F（ella_oled_background）。
     由 ella-stage7.py 生成，AppTheme.Oled 的 ellaHomeBackground 引用。 -->
<shape xmlns:android="http://schemas.android.com/apk/res/android">
    <solid android:color="@color/ella_oled_background" />
</shape>
"""
)
print("补丁OK 生成 ella_oled_home_background 深灰底")

# ---------------------------------------------------------------------------
# 8. drawable 直引色改走主题 attr（形状/圆角不变，只换 solid 色来源；
#    toolbar_url_background 的 20dp 胶囊圆角是阶段5改的，不动）。
# ---------------------------------------------------------------------------
patch(
    RES / "drawable/toolbar_url_background.xml",
    '<solid android:color="@color/toolbarUrlBackground" />',
    '<solid android:color="?attr/ellaUrlBackground" />',
    "地址框背景走 attr",
)
patch(
    RES / "drawable/dialog_background.xml",
    '<solid android:color="@color/modal_background" />',
    '<solid android:color="?attr/ellaDialogBackground" />',
    "对话框背景走 attr",
)
patch(
    RES / "drawable/focus_snackbar_background.xml",
    '<solid android:color="@color/snackbarBackground" />',
    '<solid android:color="?attr/ellaSnackbarBackground" />',
    "Snackbar 背景走 attr",
)
patch(
    RES / "drawable/certificate_details_card_background.xml",
    '<solid android:color="@color/certificate_details_card_background" />',
    '<solid android:color="?attr/ellaCardBackground" />',
    "证书卡背景走 attr",
)
for _name, _old, _attr in [
    ("background_list_item_session.xml", "@color/colorSession", "ellaSessionBackground"),
    (
        "background_list_item_current_session.xml",
        "@color/colorActiveSession",
        "ellaActiveSessionBackground",
    ),
]:
    patch(
        RES / "drawable" / _name,
        f'<item android:drawable="{_old}" />',
        f'<item><shape><solid android:color="?attr/{_attr}" /></shape></item>',
        f"标签列表行背景走 attr {_name}",
    )

# ---------------------------------------------------------------------------
# 9. 布局直引色改走主题 attr：渐变底、工具栏色、主/次文字色。
#    AppTheme 中 attr 与原色等值，现有三档不变。
# ---------------------------------------------------------------------------
patch_all(
    RES / "layout/fragment_browser.xml",
    'android:background="@drawable/background_gradient"',
    'android:background="?attr/ellaHomeBackground"',
    "浏览页底走 attr",
    expect=1,
)
patch_all(
    RES / "layout/fragment_browser.xml",
    'android:background="@color/colorPrimary"',
    'android:background="?attr/ellaToolbarBackground"',
    "浏览页工具栏/遮罩底走 attr",
    expect=3,
)
patch_all(
    RES / "layout/fragment_urlinput.xml",
    'android:background="@drawable/background_gradient"',
    'android:background="?attr/ellaHomeBackground"',
    "首页工具栏底走 attr",
    expect=2,
)
patch_all(
    RES / "layout/item_session.xml",
    'android:background="@drawable/background_gradient"',
    'android:background="?attr/ellaHomeBackground"',
    "标签行底走 attr",
    expect=1,
)
patch(
    RES / "layout/fragment_crash_reporter.xml",
    'android:background="@color/splash_screen_background"',
    'android:background="?attr/ellaToolbarBackground"',
    "崩溃页底走 attr",
)
patch(
    RES / "layout/fragment_crash_reporter.xml",
    'android:backgroundTint="@color/menuBackground"',
    'android:backgroundTint="?attr/ellaDialogBackground"',
    "崩溃页按钮底走 attr",
)
# 全部布局的主/次文字色改走已有 primaryText/secondaryText attr
# （AppTheme 里 attr 即 @color/primaryText 等值，深黑档覆盖为 Gray20/Gray40）。
for _layout in sorted((RES / "layout").glob("*.xml")):
    _text = _layout.read_text()
    _new = _text.replace('"@color/primaryText"', '"?attr/primaryText"').replace(
        '"@color/secondaryText"', '"?attr/secondaryText"'
    )
    if _new != _text:
        _layout.write_text(_new)
        print(f"补丁OK 布局文字色走 attr {_layout.name}")

# ---------------------------------------------------------------------------
# 10. 活动主题应用：EdgeToEdgeActivity（Main/CustomTab 共同基类）在
#     super.onCreate 前按偏好 setTheme；MainActivity 在启动屏前换
#     深黑启动主题，避免紫色启动屏闪一下。
# ---------------------------------------------------------------------------
edge = kt("activity/EdgeToEdgeActivity.kt")
patch(
    edge,
    "import mozilla.components.support.locale.LocaleAwareAppCompatActivity\n",
    "import mozilla.components.support.locale.LocaleAwareAppCompatActivity\n"
    "import org.mozilla.focus.R\n"
    "import org.mozilla.focus.ext.settings\n",
    "EdgeToEdgeActivity imports",
)
patch(
    edge,
    """    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
""",
    """    override fun onCreate(savedInstanceState: Bundle?) {
        // Ella 深黑档：夜模式与深色档相同，靠活动主题区分，必须在
        // super.onCreate 应用主题前 setTheme。
        if (settings.oledThemeSelected) {
            setTheme(R.style.AppTheme_Oled)
        }
        super.onCreate(savedInstanceState)
""",
    "EdgeToEdgeActivity 深黑主题",
)
patch(
    kt("activity/MainActivity.kt"),
    """    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
""",
    """    override fun onCreate(savedInstanceState: Bundle?) {
        // Ella 深黑档：启动屏也深灰底，postSplash 直接进 AppTheme.Oled。
        if (settings.oledThemeSelected) {
            setTheme(R.style.Theme_App_Starting_Oled)
        }
        installSplashScreen()
""",
    "MainActivity 深黑启动屏",
)

# ---------------------------------------------------------------------------
# 11. Compose：FocusTheme 深黑色板。Material 色板用正式版
#     acornOledColorScheme().copy(...) 覆盖 Brave 深灰阶梯（与 XML
#     ella_oled_* 同值）；Focus 自定义色文字仍 novaGray20/40，卡面
#     topSiteBackground/menuBackground 取卡色 #2A2A30，强调色保留
#     Focus 粉色（与深色档一致）。
#     ellaSettingsBackground 供设置类 Compose 页取底色（深黑档
#     ella_oled_background，其余档仍是 settings_background）。
# ---------------------------------------------------------------------------
focus_theme = kt("ui/theme/FocusTheme.kt")
patch(
    focus_theme,
    "import androidx.compose.ui.platform.LocalDensity\n",
    "import androidx.compose.ui.graphics.Color\n"
    "import androidx.compose.ui.platform.LocalContext\n"
    "import androidx.compose.ui.platform.LocalDensity\n",
    "FocusTheme imports 1",
)
patch(
    focus_theme,
    "import androidx.compose.ui.unit.sp\n",
    "import androidx.compose.ui.res.colorResource\n"
    "import androidx.compose.ui.unit.sp\n",
    "FocusTheme imports 2",
)
patch(
    focus_theme,
    "import mozilla.components.ui.colors.PhotonColors\n",
    "import mozilla.components.compose.base.theme.acornOledColorScheme\n"
    "import mozilla.components.ui.colors.NovaColors\n"
    "import mozilla.components.ui.colors.PhotonColors\n"
    "import org.mozilla.focus.R\n"
    "import org.mozilla.focus.ext.settings\n",
    "FocusTheme imports 3",
)
patch(
    focus_theme,
    """    val colorScheme =
        if (darkTheme) {
            darkColorPalette()
        } else {
            lightColorPalette()
        }
""",
    """    val oledTheme = LocalContext.current.settings.oledThemeSelected
    val colorScheme =
        when {
            oledTheme -> oledColorPalette()
            darkTheme -> darkColorPalette()
            else -> lightColorPalette()
        }
""",
    "FocusTheme 深黑分支",
)
patch(
    focus_theme,
    """/** Material baseline colors can be overridden here. */
private fun darkColorSchemeMaterial(): ColorScheme =
""",
    """/**
 * Ella 深黑色板：Material 色板用正式版 acornOledColorScheme() 打底，
 * copy 覆盖 Brave 深灰阶梯（底 #1B1B1F、低容器 #24242A、卡
 * #2A2A30、最高 #34343B、弱描边 #3D3D45，与 XML ella_oled_* 同值），
 * 不再纯黑；文字仍 novaGray20/40，强调色保留粉色。
 */
private fun oledColorPalette(): FocusColors =
    FocusColors(
        material =
            acornOledColorScheme().copy(
                background = Color(0xFF1B1B1F),
                surface = Color(0xFF1B1B1F),
                surfaceVariant = Color(0xFF2A2A30),
                surfaceBright = Color(0xFF34343B),
                surfaceDim = Color(0xFF1B1B1F),
                surfaceContainer = Color(0xFF24242A),
                surfaceContainerLow = Color(0xFF24242A),
                surfaceContainerHigh = Color(0xFF2A2A30),
                surfaceContainerHighest = Color(0xFF34343B),
                surfaceContainerLowest = Color(0xFF1B1B1F),
                tertiaryContainer = Color(0xFF2A2A30),
                outlineVariant = Color(0xFF3D3D45),
            ),
        dialogActiveControls = PhotonColors.Pink40,
        topSiteBackground = Color(0xFF2A2A30),
        topSiteFaviconText = NovaColors.Gray20,
        topSiteTitle = NovaColors.Gray20,
        menuBackground = Color(0xFF2A2A30),
        menuText = NovaColors.Gray20,
        aboutPageText = NovaColors.Gray20,
        aboutPageLink = PhotonColors.Pink70,
        radioButtonSelected = PhotonColors.Pink70,
        toolbarColor = NovaColors.Gray20,
        privacySecuritySettingsToolTip = NovaColors.Gray20,
        onboardingKeyFeatureImageTint = NovaColors.Gray20,
        onboardingButtonBackground = PhotonColors.Violet50,
        onboardingSemiBoldText = NovaColors.Gray20,
        onboardingNormalText = NovaColors.Gray40,
        settingsTextColor = NovaColors.Gray20,
        settingsTextSummaryColor = NovaColors.Gray40,
        closeIcon = NovaColors.Gray40,
        dialogTextColor = NovaColors.Gray20,
    )

/** 设置类 Compose 页底色：深黑档 ella_oled_background，其余档保持 settings_background。 */
@Composable
@ReadOnlyComposable
fun ellaSettingsBackground(): Color =
    if (LocalContext.current.settings.oledThemeSelected) {
        colorResource(R.color.ella_oled_background)
    } else {
        colorResource(R.color.settings_background)
    }

/** Material baseline colors can be overridden here. */
private fun darkColorSchemeMaterial(): ColorScheme =
""",
    "FocusTheme 深黑色板",
)

# 首页/引导/生物识别的渐变底：深黑档深灰底，不走紫色渐变。
modifier = kt("ui/theme/Modifier.kt")
patch(
    modifier,
    "import androidx.compose.ui.res.colorResource\n",
    "import androidx.compose.ui.platform.LocalContext\n"
    "import androidx.compose.ui.res.colorResource\n",
    "gradientBackground imports",
)
patch(
    modifier,
    "import org.mozilla.focus.R\n",
    "import org.mozilla.focus.R\n"
    "import org.mozilla.focus.ext.settings\n",
    "gradientBackground settings import",
)
patch(
    modifier,
    """fun Modifier.gradientBackground() = composed {
    val gradient =
""",
    """fun Modifier.gradientBackground() = composed {
    // Ella 深黑档：深灰底，不走深色档的紫色渐变。
    if (LocalContext.current.settings.oledThemeSelected) {
        return@composed background(color = colorResource(R.color.ella_oled_background))
    }
    val gradient =
""",
    "gradientBackground 深黑深灰底",
)

# 菜单：深黑档用正式版 oledColorPalette + acornOledColorScheme 打底，
# 两者都 copy 覆盖 Brave 深灰阶梯（菜单项卡 #2A2A30、选中 #3A3A42、
# 弱描边 #3D3D45），不再纯黑，也不再是深色档的紫色。
menu_theme = kt("menu/MenuTheme.kt")
patch(
    menu_theme,
    """import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.res.colorResource
import mozilla.components.compose.base.theme.AcornTheme
import org.mozilla.focus.R
""",
    """import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import mozilla.components.compose.base.theme.AcornTheme
import mozilla.components.compose.base.theme.acornOledColorScheme
import mozilla.components.compose.base.theme.oledAcornGradientScheme
import mozilla.components.compose.base.theme.oledColorPalette
import org.mozilla.focus.R
import org.mozilla.focus.ext.settings
""",
    "MenuTheme imports",
)
patch(
    menu_theme,
    """@Composable
fun MenuTheme(content: @Composable () -> Unit) {
    val colorScheme =
""",
    """@Composable
fun MenuTheme(content: @Composable () -> Unit) {
    // Ella 深黑档：正式版 OLED 色板打底，copy 覆盖 Brave 深灰阶梯。
    if (LocalContext.current.settings.oledThemeSelected) {
        AcornTheme(
            colors =
                oledColorPalette.copy(
                    surfaceDimVariant = Color(0xFF24242A),
                    surfaceContainerSelected = Color(0xFF3A3A42),
                    sheetOutline = Color(0xFF3D3D45),
                ),
            colorScheme =
                acornOledColorScheme().copy(
                    background = Color(0xFF1B1B1F),
                    surface = Color(0xFF1B1B1F),
                    surfaceVariant = Color(0xFF2A2A30),
                    surfaceBright = Color(0xFF34343B),
                    surfaceDim = Color(0xFF1B1B1F),
                    surfaceContainer = Color(0xFF24242A),
                    surfaceContainerLow = Color(0xFF24242A),
                    surfaceContainerHigh = Color(0xFF2A2A30),
                    surfaceContainerHighest = Color(0xFF34343B),
                    surfaceContainerLowest = Color(0xFF1B1B1F),
                    tertiaryContainer = Color(0xFF2A2A30),
                    outlineVariant = Color(0xFF3D3D45),
                ),
            gradients = oledAcornGradientScheme,
            content = content,
        )
        return
    }
    val colorScheme =
""",
    "MenuTheme 深黑色板",
)

# ---------------------------------------------------------------------------
# 12. 直引 settings_background / home_background 的代码点改深黑深灰底
#     （ella_oled_background，不写死纯黑）。
# ---------------------------------------------------------------------------
base_compose = kt("settings/BaseComposeFragment.kt")
patch(
    base_compose,
    "import org.mozilla.focus.ui.theme.FocusTheme\n",
    "import org.mozilla.focus.ext.settings\n"
    "import org.mozilla.focus.ui.theme.FocusTheme\n"
    "import org.mozilla.focus.ui.theme.ellaSettingsBackground\n",
    "BaseComposeFragment imports",
)
patch(
    base_compose,
    "                            Modifier.background(colorResource(id = backgroundColorResource)).padding(paddingValues)\n",
    "                            Modifier.background(\n"
    "                                if (backgroundColorResource == R.color.settings_background) {\n"
    "                                    ellaSettingsBackground()\n"
    "                                } else {\n"
    "                                    colorResource(id = backgroundColorResource)\n"
    "                                }\n"
    "                            ).padding(paddingValues)\n",
    "BaseComposeFragment 底色深黑",
)
patch(
    base_compose,
    "                setBackgroundColor(ContextCompat.getColor(requireContext(), backgroundColorResource))\n",
    "                setBackgroundColor(\n"
    "                    if (\n"
    "                        backgroundColorResource == R.color.settings_background &&\n"
    "                        requireContext().settings.oledThemeSelected\n"
    "                    ) {\n"
    "                        ContextCompat.getColor(requireContext(), R.color.ella_oled_background)\n"
    "                    } else {\n"
    "                        ContextCompat.getColor(requireContext(), backgroundColorResource)\n"
    "                    }\n"
    "                )\n",
    "BaseComposeFragment 视图底色深黑",
)
patch_all(
    base_compose,
    "colorResource(R.color.settings_background)",
    "ellaSettingsBackground()",
    "BaseComposeFragment 顶栏底色深黑",
    expect=2,
)

site_perm = kt("settings/permissions/permissionoptions/SitePermissionOptionsFragmentCompose.kt")
patch(
    site_perm,
    "import org.mozilla.focus.ui.theme.FocusTheme\n",
    "import org.mozilla.focus.ui.theme.FocusTheme\n"
    "import org.mozilla.focus.ui.theme.ellaSettingsBackground\n",
    "SitePermissionOptions imports",
)
patch_all(
    site_perm,
    "colorResource(R.color.settings_background)",
    "ellaSettingsBackground()",
    "SitePermissionOptions 底色深黑",
    expect=2,
)

# 首页背景图：深色档是紫色渐变 vector，深黑档换深灰底 drawable（两处）。
patch_all(
    kt("fragment/UrlInputFragment.kt"),
    "                    R.drawable.home_background,\n",
    "                    if (requireContext().settings.oledThemeSelected) {\n"
    "                        R.drawable.ella_oled_home_background\n"
    "                    } else {\n"
    "                        R.drawable.home_background\n"
    "                    },\n",
    "首页背景深黑深灰底",
    expect=2,
)

# 支持页自定义标签的工具栏色：深黑档深灰底 ella_oled_background。
support = kt("utils/SupportUtils.kt")
patch(
    support,
    "import org.mozilla.focus.ext.components\n",
    "import org.mozilla.focus.ext.components\n"
    "import org.mozilla.focus.ext.settings\n",
    "SupportUtils settings import",
)
patch(
    support,
    "            ContextCompat.getColor(activity, R.color.settings_background),\n",
    "            if (activity.settings.oledThemeSelected) {\n"
    "                ContextCompat.getColor(activity, R.color.ella_oled_background)\n"
    "            } else {\n"
    "                ContextCompat.getColor(activity, R.color.settings_background)\n"
    "            },\n",
    "SupportUtils 工具栏色深黑",
)

# ---------------------------------------------------------------------------
# 13. 工具栏文字/图标色走主题 attr（深黑档 Gray20/Gray40，
#     其余档 attr 即原色不变）。resolveAttribute 返回颜色资源 id。
# ---------------------------------------------------------------------------
patch(
    kt("browser/integration/BrowserToolbarIntegration.kt"),
    "import org.mozilla.focus.state.AppAction\n",
    "import org.mozilla.focus.state.AppAction\n"
    "import org.mozilla.focus.theme.resolveAttribute\n",
    "BrowserToolbarIntegration resolveAttribute import",
)
patch(
    kt("input/InputToolbarIntegration.kt"),
    "import org.mozilla.focus.ui.theme.focusTypography\n",
    "import org.mozilla.focus.theme.resolveAttribute\n"
    "import org.mozilla.focus.ui.theme.focusTypography\n",
    "InputToolbarIntegration resolveAttribute import",
)
for _rel, _primary_count, _secondary_count in [
    ("browser/integration/BrowserToolbarIntegration.kt", 3, 1),
    ("input/InputToolbarIntegration.kt", 3, 0),
]:
    _p = kt(_rel)
    patch_all(
        _p,
        "ContextCompat.getColor(toolbar.context, R.color.primaryText)",
        "ContextCompat.getColor(\n"
        "                            toolbar.context,\n"
        "                            toolbar.context.theme.resolveAttribute(R.attr.primaryText),\n"
        "                        )",
        f"{_rel} 主文字色走 attr",
        expect=_primary_count,
    )
    if _secondary_count:
        patch_all(
            _p,
            "ContextCompat.getColor(toolbar.context, R.color.secondaryText)",
            "ContextCompat.getColor(\n"
            "                            toolbar.context,\n"
            "                            toolbar.context.theme.resolveAttribute(R.attr.secondaryText),\n"
            "                        )",
            f"{_rel} 次文字色走 attr",
            expect=_secondary_count,
        )

# 擦除按钮图标 tint 同样走 attr。
patch(
    kt("browser/integration/BrowserToolbarIntegration.kt"),
    "            iconTintColorResource = R.color.primaryText,\n",
    "            iconTintColorResource =\n"
    "                toolbar.context.theme.resolveAttribute(R.attr.primaryText),\n",
    "擦除按钮图标色走 attr",
)

print("阶段7补丁全部应用完成")
