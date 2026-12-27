#!/usr/bin/env python3
"""Ella Focus 阶段3补丁：应用名 Ella Focus + WebExtensions 扩展最小闭环。

在上游稀疏取片根目录运行，逐处断言锚点唯一，锚点对不上直接失败，
避免上游升版后静默打错。新增 Kotlin 文件在 ella-src/ 下，由
fetch-upstream.sh 复制进 Focus 源码树。
"""
import pathlib
import sys

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


# 1. 应用名 Ella Focus（桌面名唯一决定处 app.xml，beta/nightly 覆盖同步；与正式版 Ella 并存）
for rel, old in [
    ("app/src/main/res/values/app.xml", "Firefox Focus"),
    ("app/src/focusBeta/res/values/app.xml", "Firefox Focus Beta"),
    ("app/src/focusNightly/res/values/app.xml", "Firefox Focus Nightly"),
]:
    p = FOCUS / rel
    text = p.read_text()
    text = text.replace(f">{old}<", ">Ella Focus<").replace(">Focus<", ">Ella Focus<")
    assert "Firefox" not in text, f"应用名残留：{rel}"
    p.write_text(text)
    print(f"补丁OK 应用名 {rel}")

# 2. feature-addons 依赖
patch(
    FOCUS / "app/build.gradle",
    "    implementation project(':components:feature-app-links')",
    "    implementation project(':components:feature-addons')\n"
    "    implementation project(':components:feature-app-links')",
    "feature-addons 依赖",
)

# 3. Components 四件套装配
components = kt("Components.kt")
patch(
    components,
    "import mozilla.components.feature.app.links.AppLinksInterceptor",
    "import mozilla.components.feature.addons.AddonManager\n"
    "import mozilla.components.feature.addons.amo.AMOAddonsProvider\n"
    "import mozilla.components.feature.addons.migration.DefaultSupportedAddonsChecker\n"
    "import mozilla.components.feature.addons.update.DefaultAddonUpdater\n"
    "import mozilla.components.feature.app.links.AppLinksInterceptor\n"
    "import org.mozilla.focus.addons.EllaAddonsProvider",
    "Components imports",
)
# Frequency 上游 Components.kt 已导入，不重复添加
patch(
    components,
    "    val sessionUseCases: SessionUseCases by lazy { SessionUseCases(store) }",
    """    val addonsProvider by lazy {
        val client = EngineProvider.createClient(context)
        EllaAddonsProvider(
            AMOAddonsProvider(
                context,
                client,
                collectionUser = "mozilla",
                collectionName = "Extensions-for-Android",
                maxCacheAgeInMinutes = 2 * 24 * 60L,
            ),
            client,
        )
    }

    val addonUpdater by lazy { DefaultAddonUpdater(context, Frequency(12, TimeUnit.HOURS), store) }

    val supportedAddonsChecker by lazy { DefaultSupportedAddonsChecker(context, Frequency(12, TimeUnit.HOURS)) }

    val addonManager by lazy { AddonManager(store, engine, addonsProvider, addonUpdater) }

    val sessionUseCases: SessionUseCases by lazy { SessionUseCases(store) }""",
    "Components addons 装配",
)

# 4. FocusApplication 初始化回调补全
app = kt("FocusApplication.kt")
patch(
    app,
    "import mozilla.components.support.webextensions.WebExtensionSupport",
    "import mozilla.components.concept.engine.webextension.isUnsupported\n"
    "import mozilla.components.feature.addons.update.GlobalAddonDependencyProvider\n"
    "import mozilla.components.support.webextensions.WebExtensionSupport",
    "FocusApplication import",
)
patch(
    app,
    """    internal open fun initializeWebExtensionSupport() {
        WebExtensionSupport.initialize(
            components.engine,
            components.store,
            isInPrivateBrowsingMode = { true },
            onNewTabOverride = { _, engineSession, url, selected, isPrivate ->
                components.tabsUseCases.addTab(
                    url = url,
                    selectTab = selected,
                    engineSession = engineSession,
                    private = isPrivate,
                )
            },
        )
    }""",
    """    internal open fun initializeWebExtensionSupport() {
        GlobalAddonDependencyProvider.initialize(
            components.addonManager,
            components.addonUpdater,
        )
        WebExtensionSupport.initialize(
            components.engine,
            components.store,
            isInPrivateBrowsingMode = { components.settings.ellaPrivacyMode },
            onNewTabOverride = { _, engineSession, url, selected, isPrivate ->
                components.tabsUseCases.addTab(
                    url = url,
                    selectTab = selected,
                    engineSession = engineSession,
                    private = isPrivate,
                )
            },
            onCloseTabOverride = { _, sessionId -> components.tabsUseCases.removeTab(sessionId) },
            onSelectTabOverride = { _, sessionId -> components.tabsUseCases.selectTab(sessionId) },
            onExtensionsLoaded = { extensions ->
                components.addonUpdater.registerForFutureUpdates(extensions)
                if (extensions.any { it.isUnsupported() }) {
                    components.supportedAddonsChecker.registerForChecks()
                } else {
                    components.supportedAddonsChecker.unregisterForChecks()
                }
            },
            onUpdatePermissionRequest = components.addonUpdater::onUpdatePermissionRequest,
        )
    }""",
    "FocusApplication 扩展初始化",
)

# 5. 菜单入口：ToolbarMenu Item + BrowserMenu 项 + MenuMiddleware 分发
patch(
    kt("menu/ToolbarMenu.kt"),
    """        /** Opens the application settings. */
        object Settings : Item()""",
    """        /** Opens the application settings. */
        object Settings : Item()

        /** Opens the add-ons manager. */
        object Addons : Item()""",
    "ToolbarMenu Addons",
)
browser_menu = kt("menu/browser/BrowserMenu.kt")
patch(
    browser_menu,
    "MenuItemsGroup.Row(id = SETTINGS_GROUP_ID, items = listOf(settingsItem())),",
    "MenuItemsGroup.Row(id = SETTINGS_GROUP_ID, items = listOf(addonsItem(), settingsItem())),",
    "BrowserMenu 扩展项",
)
patch(
    browser_menu,
    """private fun settingsItem(): MenuItem =""",
    """private fun addonsItem(): MenuItem =
    menuItem(
        title = R.string.ella_addons_title,
        icon = iconsR.drawable.mozac_ic_extension_24,
        item = ToolbarMenu.Item.Addons,
    )

private fun settingsItem(): MenuItem =""",
    "BrowserMenu addonsItem",
)
patch(
    kt("menu/MenuMiddleware.kt"),
    """            ToolbarMenu.Item.Settings ->
                BrowserMenu.browserMenuAction.record(BrowserMenu.BrowserMenuActionExtra(TelemetryActions.SETTINGS))""",
    """            ToolbarMenu.Item.Settings ->
                BrowserMenu.browserMenuAction.record(BrowserMenu.BrowserMenuActionExtra(TelemetryActions.SETTINGS))

            ToolbarMenu.Item.Addons -> {}""",
    "MenuMiddleware 遥测 when Addons 分支",
)
patch(
    kt("menu/MenuMiddleware.kt"),
    "            is ToolbarMenu.Item.Settings -> appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Start))",
    "            is ToolbarMenu.Item.Settings -> appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Start))\n"
    "            is ToolbarMenu.Item.Addons -> appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.Addons))",
    "MenuMiddleware Addons 分发",
)

# 6. 设置页注册扩展管理页
app_state = kt("state/AppState.kt")
patch(
    app_state,
    "import org.mozilla.focus.autocomplete.AutocompleteAddFragment",
    "import org.mozilla.focus.addons.EllaAddonsFragment\n"
    "import org.mozilla.focus.autocomplete.AutocompleteAddFragment",
    "AppState import",
)
patch(
    app_state,
    "            CrashList(CrashListFragment::class.java),",
    "            CrashList(CrashListFragment::class.java),\n"
    "            Addons(EllaAddonsFragment::class.java),",
    "AppState Page.Addons",
)
patch(
    kt("state/AppReducer.kt"),
    "        Screen.Settings.Page.General to Screen.Settings.Page.Start,",
    "        Screen.Settings.Page.General to Screen.Settings.Page.Start,\n"
    "        Screen.Settings.Page.Addons to Screen.Settings.Page.Start,",
    "AppReducer 父页面",
)
patch(
    kt("settings/SettingsScreen.kt"),
    """        SettingItem(
            title = R.string.preference_category_mozilla,""",
    """        SettingItem(
            title = R.string.ella_addons_title,
            summary = stringResource(id = R.string.ella_addons_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Addons) },
        )
        SettingItem(
            title = R.string.preference_category_mozilla,""",
    "SettingsScreen 扩展行",
)

# 7. 总开关「允许扩展在隐私页运行」默认开：key + 高级设置开关 + 读取 + 即时生效
patch(
    FOCUS / "app/src/main/res/values/preference_keys.xml",
    "</resources>",
    '    <string name="pref_key_allow_extensions_private" translatable="false">'
    '<xliff:g id="preference_key">pref_allow_extensions_private</xliff:g></string>\n</resources>',
    "preference key",
)
patch(
    FOCUS / "app/src/main/res/xml/advanced_settings.xml",
    """        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_open_links_in_external_app\"""",
    """        <androidx.preference.SwitchPreference
            android:defaultValue="true"
            android:key="@string/pref_key_allow_extensions_private"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_addons_private_summary"
            android:title="@string/ella_addons_private_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_open_links_in_external_app\"""",
    "高级设置总开关",
)
patch(
    kt("utils/Settings.kt"),
    """    /** Checks if remote debugging via USB is enabled. Defaults to false. */""",
    """    /** Whether extensions may run in private browsing. Ella is always private; defaults to true. */
    fun shouldAllowExtensionsInPrivateBrowsing(): Boolean =
        preferences.getBoolean(
            getPreferenceKey(R.string.pref_key_allow_extensions_private),
            true,
        )

    /** Checks if remote debugging via USB is enabled. Defaults to false. */""",
    "Settings 读取总开关",
)
advanced = kt("settings/advanced/AdvancedSettingsFragment.kt")
patch(
    advanced,
    "import org.mozilla.focus.ext.showToolbar",
    "import org.mozilla.focus.ext.showToolbar\n"
    "import mozilla.components.feature.addons.Addon\n"
    "import mozilla.components.support.webextensions.WebExtensionSupport",
    "AdvancedSettings imports",
)
patch(
    advanced,
    """            getString(R.string.pref_key_leakcanary) -> {""",
    """            getString(R.string.pref_key_allow_extensions_private) -> {
                val allowed = sharedPreferences.getBoolean(key, true)
                val addonManager = requireComponents.addonManager
                WebExtensionSupport.installedExtensions.values
                    .filter { !it.isBuiltIn() }
                    .forEach { extension ->
                        val addon =
                            Addon.newFromWebExtension(extension, addonManager.toInstalledState(extension))
                        addonManager.setAddonAllowedInPrivateBrowsing(addon, allowed)
                    }
            }

            getString(R.string.pref_key_leakcanary) -> {""",
    "总开关即时生效",
)

# 8. MainActivity 挂 popup/options 观察者 + 权限提示 feature
main = kt("activity/MainActivity.kt")
main_text = main.read_text()
print("MainActivity imports 锚点检查:", "lifecycle.addObserver(navigator)" in main_text)
patch(
    main,
    "        lifecycle.addObserver(navigator)",
    """        lifecycle.addObserver(navigator)

        lifecycle.addObserver(
            mozilla.components.support.webextensions.WebExtensionPopupObserver(components.store, { state ->
                // 状态已保存时提交事务必闪退；此时不打开，popupSession 保留在 store，
                // 回前台后再次点击扩展图标重新触发，不丢状态。
                if (!supportFragmentManager.isStateSaved) {
                supportFragmentManager
                    .beginTransaction()
                    .replace(
                        R.id.container,
                        org.mozilla.focus.addons.EllaAddonSessionFragment.popup(state.id),
                    )
                    .addToBackStack(null)
                    .commit()
                }
            })
        )
        lifecycle.addObserver(
            mozilla.components.support.webextensions.WebExtensionOptionsPageObserver(components.store, { page ->
                val extensionId =
                    components.store.state.extensions.values
                        .firstOrNull { it.activeOptionsPage == page }
                        ?.id
                if (extensionId != null) {
                    supportFragmentManager
                        .beginTransaction()
                        .replace(
                            R.id.container,
                            org.mozilla.focus.addons.EllaAddonSessionFragment.options(extensionId, page.url),
                        )
                        .addToBackStack(null)
                        .commit()
                }
            })
        )
        lifecycle.addObserver(
            org.mozilla.focus.addons.EllaWebExtensionPromptFeature(
                store = components.store,
                context = this,
                fragmentManager = supportFragmentManager,
            )
        )""",
    "MainActivity 扩展观察者",
)

# 9. Ella 文案
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_addons_title">扩展</string>
    <string name="ella_addons_summary">安装和管理扩展</string>
    <string name="ella_addons_private_title">允许扩展在隐私页运行</string>
    <string name="ella_addons_private_summary">关掉后所有扩展不在隐私页运行，广告拦截等扩展随之停用</string>
    <string name="ella_addons_downloading">正在下载扩展…</string>
    <string name="ella_addons_install_failed">扩展安装失败</string>
    <string name="ella_addons_enable">启用</string>
    <string name="ella_addons_disable">禁用</string>
    <string name="ella_addons_private_on">允许在隐私页运行</string>
    <string name="ella_addons_private_off">不允许在隐私页运行</string>
    <string name="ella_addons_options">扩展设置</string>
    <string name="ella_addons_uninstall">卸载</string>
</resources>""",
    "Ella 文案",
)

# 10. feature-addons 布局主题 attr：Focus AppTheme 未定义 mozac_* 四项，
# 推荐列表行 inflate 时 textColor 解析 ?attr/mozac_primary_text_color 抛
# UnsupportedOperationException 闪退（Fenix 主题有这四项，Focus 漏了）。
patch(
    FOCUS / "app/src/main/res/values/styles.xml",
    '        <item name="primaryText">@color/primaryText</item>',
    """        <item name="primaryText">@color/primaryText</item>
        <item name="android:textColorPrimary">@color/primaryText</item>
        <item name="mozac_primary_text_color">@color/primaryText</item>
        <item name="mozac_caption_text_color">@color/secondaryText</item>
        <item name="mozac_widget_favicon_background_color">@color/settings_background</item>
        <item name="mozac_widget_favicon_border_color">@color/secondaryText</item>""",
    "AppTheme mozac 主题 attr",
)

print("阶段3补丁全部应用完成")
