#!/usr/bin/env python3
"""Ella 高级隐私模式开关：默认普通模式，开关持久化；新标签统一按开关创建。"""
import pathlib
ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
TABS = ROOT / "mobile/android/android-components/components/feature/tabs/src/main/java/mozilla/components/feature/tabs/TabsUseCases.kt"

def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)

def kt(r):
    return FOCUS / "app/src/main/java/org/mozilla/focus" / r

# 1. 持久化偏好：SharedPreferences，默认 false（普通模式，保留登录 Cookie）。
patch(
    FOCUS / "app/src/main/res/values/preference_keys.xml",
    '    <string name="pref_key_remote_debugging" translatable="false"><xliff:g id="preference_key">pref_remote_debugging</xliff:g></string>\n',
    '    <string name="pref_key_remote_debugging" translatable="false"><xliff:g id="preference_key">pref_remote_debugging</xliff:g></string>\n'
    '    <string name="pref_key_ella_privacy_mode" translatable="false">ella_privacy_mode</string>\n',
    "隐私模式偏好键",
)
patch(
    kt("utils/Settings.kt"),
    "    /** Checks if remote debugging via USB is enabled. Defaults to false. */\n",
    """    /** Ella 隐私模式开关。默认 false=普通模式；持久保存，直到用户在高级设置手动切换。 */
    val ellaPrivacyMode: Boolean
        get() = preferences.getBoolean(getPreferenceKey(R.string.pref_key_ella_privacy_mode), false)

    /** Checks if remote debugging via USB is enabled. Defaults to false. */
""",
    "Settings.ellaPrivacyMode",
)

# 2. 高级设置页开关（入口已存在：设置 -> Advanced；标题改中文「高级」）。
patch(
    FOCUS / "app/src/main/res/xml/advanced_settings.xml",
    "        <androidx.preference.SwitchPreference\n            android:defaultValue=\"false\"\n            android:key=\"@string/pref_key_remote_debugging\"",
    """        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_ella_privacy_mode"
            android:layout="@layout/focus_preference_no_icon"
            android:summary="@string/ella_privacy_mode_summary"
            android:title="@string/ella_privacy_mode_title" />

        <androidx.preference.SwitchPreference
            android:defaultValue="false"
            android:key="@string/pref_key_remote_debugging\"""",
    "高级页隐私模式开关",
)
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_privacy_mode_title">隐私模式</string>
    <string name="ella_privacy_mode_summary">打开后新建标签使用隐私模式；关闭为普通模式，保留网站登录。已有标签不转换。</string>
</resources>""",
    "隐私模式文案",
)
# 设置首页高级入口中文标题/摘要
patch(
    kt("settings/SettingsScreen.kt"),
    "            title = R.string.preference_category_advanced,\n            summary = stringResource(id = R.string.preference_advanced_summary),",
    "            title = R.string.ella_advanced_title,\n            summary = stringResource(id = R.string.ella_advanced_summary),",
    "设置高级入口中文",
)
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_advanced_title">高级</string>
    <string name="ella_advanced_summary">隐私模式等高级选项</string>
</resources>""",
    "高级入口文案",
)

# 3. 中心控制：TabsUseCases 所有新建标签（addTab / selectOrAddTab）统一按开关，
#    覆盖地址栏搜索、书签、外部链接、标签弹窗、扩展选项页、window.open 等调用方。
patch(
    TABS,
    """class TabsUseCases(
    store: BrowserStore,
    private val mainDispatcher: CoroutineDispatcher = Dispatchers.Main,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
) {""",
    """class TabsUseCases(
    store: BrowserStore,
    private val mainDispatcher: CoroutineDispatcher = Dispatchers.Main,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    // Ella: when set, every newly created tab follows this provider (advanced privacy-mode switch),
    // regardless of the private flag passed by callers. Existing/restored tabs are not converted.
    private val ellaPrivateModeProvider: (() -> Boolean)? = null,
) {""",
    "TabsUseCases 模式提供者",
)
patch(
    TABS,
    "    class AddNewTabUseCase internal constructor(private val store: BrowserStore) : LoadUrlUseCase {",
    "    class AddNewTabUseCase internal constructor(\n        private val store: BrowserStore,\n        private val ellaPrivateModeProvider: (() -> Boolean)? = null,\n    ) : LoadUrlUseCase {",
    "AddNewTabUseCase 提供者",
)
patch(
    TABS,
    "            textDirectiveUserActivation: Boolean = false,\n        ): String {",
    "            textDirectiveUserActivation: Boolean = false,\n"
    "            // Ella: extension options pages pin the private partition (existing addon config lives there);\n"
    "            // exempt from the privacy-mode switch override below. Normal web tabs still follow the switch.\n"
    "            ellaForcePrivate: Boolean = false,\n        ): String {",
    "addTab 强制隐私参数",
)
patch(
    TABS,
    """            val tab =
                createTab(
                    url = url,
                    private = private,""",
    """            val tab =
                createTab(
                    url = url,
                    private = if (ellaForcePrivate) true else ellaPrivateModeProvider?.invoke() ?: private,""",
    "addTab 按开关（扩展选项页豁免）",
)
patch(
    TABS,
    "    class SelectOrAddUseCase(private val store: BrowserStore) {",
    "    class SelectOrAddUseCase(\n        private val store: BrowserStore,\n        private val ellaPrivateModeProvider: (() -> Boolean)? = null,\n    ) {",
    "SelectOrAddUseCase 提供者",
)
patch(
    TABS,
    """        ): String {
            val existingTab =
                if (ignoreFragment) {
                    store.state.findNormalOrPrivateTabByUrlIgnoringFragment(url, private)
                } else {
                    store.state.findNormalOrPrivateTabByUrl(url, private)
                }""",
    """        ): String {
            val ellaPrivate = ellaPrivateModeProvider?.invoke() ?: private
            val existingTab =
                if (ignoreFragment) {
                    store.state.findNormalOrPrivateTabByUrlIgnoringFragment(url, ellaPrivate)
                } else {
                    store.state.findNormalOrPrivateTabByUrl(url, ellaPrivate)
                }""",
    "selectOrAdd 查找按开关",
)
patch(
    TABS,
    """                val tab =
                    createTab(
                        url = url,
                        private = private,
                        source = source,""",
    """                val tab =
                    createTab(
                        url = url,
                        private = ellaPrivate,
                        source = source,""",
    "selectOrAdd 新建按开关",
)
patch(
    TABS,
    "    val addTab: AddNewTabUseCase by lazy { AddNewTabUseCase(store) }",
    "    val addTab: AddNewTabUseCase by lazy { AddNewTabUseCase(store, ellaPrivateModeProvider) }",
    "addTab 接线",
)
patch(
    TABS,
    "    val selectOrAddTab: SelectOrAddUseCase by lazy { SelectOrAddUseCase(store) }",
    "    val selectOrAddTab: SelectOrAddUseCase by lazy { SelectOrAddUseCase(store, ellaPrivateModeProvider) }",
    "selectOrAddTab 接线",
)
patch(
    kt("Components.kt"),
    "    val tabsUseCases: TabsUseCases by lazy { TabsUseCases(store) }",
    "    val tabsUseCases: TabsUseCases by lazy {\n        TabsUseCases(store, ellaPrivateModeProvider = { context.settings.ellaPrivacyMode })\n    }",
    "Components 接开关",
)

# 4. 地址栏隐私视觉跟随开关（不再写死隐私样式）。
patch(
    kt("fragment/UrlInputFragment.kt"),
    "        binding.browserToolbar.private = true",
    "        binding.browserToolbar.private = requireContext().settings.ellaPrivacyMode",
    "地址栏隐私视觉",
)
patch(
    kt("input/InputToolbarIntegration.kt"),
    "        toolbar.private = true",
    "        toolbar.private = settings.ellaPrivacyMode",
    "输入工具栏隐私视觉",
)

# 5. 扩展薄页面（options）固定隐私分区：已有扩展配置在隐私分区，
#    随开关变分区会让 uBlock Origin 等导入备份写新分区重编译卡死。不打补丁，
#    ella-src 原样 createSession(private = true)，此处断言防回归。
assert "createSession(private = true)" in kt("addons/EllaAddonSessionFragment.kt").read_text(), "扩展薄页面须固定隐私分区"
print("补丁OK 扩展薄页面固定隐私分区")

for token, path in [
    ("ellaPrivacyMode", kt("utils/Settings.kt")),
    ("ellaPrivateModeProvider", TABS),
    ("pref_key_ella_privacy_mode", FOCUS / "app/src/main/res/xml/advanced_settings.xml"),
]:
    assert token in path.read_text(), token
print("高级隐私模式开关补丁完成：默认普通，已有标签不转换")

# 6. Focus 的 SanityCheckMiddleware 禁止普通标签（normalTabs 非空抛 IllegalStateException），
#    普通模式建标签即闪退。正式版无此中间件，移除。
patch(kt("Components.kt"), "                        SanityCheckMiddleware(),\n", "", "移除禁止普通标签中间件")
# 7. 标签弹窗只列隐私标签，普通标签看不见。改列全部标签。
patch(kt("session/ui/TabsPopup.kt"),
      "import mozilla.components.browser.state.selector.privateTabs\n", "", "TabsPopup import")
patch(kt("session/ui/TabsPopup.kt"),
      "tabList = components.store.state.privateTabs,", "tabList = components.store.state.tabs,", "TabsPopup 全部标签")
# 8. 历史委托照正式版 Core.kt：DefaultSettings.historyTrackingDelegate = HistoryDelegate(lazyHistoryStorage)。
patch(kt("Components.kt"),
      "import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\n",
      "import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\n"
      "import mozilla.components.browser.storage.sync.PlacesHistoryStorage\n"
      "import mozilla.components.feature.session.HistoryDelegate\n", "历史委托 imports")
patch(kt("Components.kt"),
      "    val bookmarksStorage by lazy { PlacesBookmarksStorage(context) }\n",
      "    val bookmarksStorage by lazy { PlacesBookmarksStorage(context) }\n"
      "    val lazyHistoryStorage = lazy { PlacesHistoryStorage(context) }\n", "历史存储")
patch(kt("Components.kt"),
      "        DefaultSettings(\n            requestInterceptor = AppContentInterceptor(context),",
      "        DefaultSettings(\n            historyTrackingDelegate = HistoryDelegate(lazyHistoryStorage),\n"
      "            requestInterceptor = AppContentInterceptor(context),", "历史委托接线")
print("普通模式闪退修复补丁完成")

# 9. 添加新标签页直接进首页，不预建空白标签：预建空标签选中变化异步
#    迟到会覆盖 ShowHomeScreen 变成空白页，且留空白孤儿标签占数。
patch(kt("session/ui/TabsPopup.kt"), """    private fun addNewTab() {
        val openedTabs = components.store.state.tabs.size

        val tabId = components.tabsUseCases.addTab(url = "", private = true)

        components.appStore.dispatch(AppAction.EditAction(tabId))

        TabCount.sessionAddNewTabTapped.record(TabCount.SessionAddNewTabTappedExtra(openedTabs))
        dismiss()
    }""", """    private fun addNewTab() {
        components.appStore.dispatch(AppAction.ShowHomeScreen())
        dismiss()
    }""", "添加新标签直接首页不建空白标签")
