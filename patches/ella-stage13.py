#!/usr/bin/env python3
"""Ella 历史记录与清理页：正式版 Places 历史存储、自动填充存储、DeleteBrowsingData 清理方式。
普通模式关标签只关标签（不弹已清除、不删历史/登录）；隐私模式保持原清除提示。
无账户、无同步、无遥测；下载通知不做。"""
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

# 1. 普通模式关标签/回首页不触发 Focus 的清除反馈（浏览记录已清除提示与计数）；
#    历史与登录 Cookie 本就不随 removeTab 删除，隐私模式保持原行为。
patch(
    kt("activity/MainActivity.kt"),
    "    private fun reactToEraseAction() {\n",
    "    private fun reactToEraseAction() {\n"
    "        // Ella 普通模式：关标签只关标签，保留历史与登录，不弹已清除提示。\n"
    "        if (!components.settings.ellaPrivacyMode) return\n",
    "普通模式不弹清除提示",
)

# 2. 历史存储对外入口（stage12 已照正式版接 HistoryDelegate + PlacesHistoryStorage）。
patch(
    kt("Components.kt"),
    "    val lazyHistoryStorage = lazy { PlacesHistoryStorage(context) }\n",
    "    val lazyHistoryStorage = lazy { PlacesHistoryStorage(context) }\n"
    "    val historyStorage: PlacesHistoryStorage get() = lazyHistoryStorage.value\n",
    "historyStorage 入口",
)

# 3. 自动填充存储照正式版 Core.kt：AutofillCreditCardsAddressesStorage(context, lazySecurePrefs)，本地加密。
patch(
    FOCUS / "app/build.gradle",
    "    implementation project(':components:service-sync-logins')\n",
    "    implementation project(':components:service-sync-logins')\n"
    "    implementation project(':components:service-sync-autofill')\n",
    "service-sync-autofill",
)
patch(
    kt("Components.kt"),
    "import mozilla.components.service.sync.logins.SyncableLoginsStorage\n",
    "import mozilla.components.service.sync.logins.SyncableLoginsStorage\n"
    "import mozilla.components.service.sync.autofill.AutofillCreditCardsAddressesStorage\n",
    "autofill import",
)
patch(
    kt("Components.kt"),
    "    val passwordsStorage: SyncableLoginsStorage get() = lazyPasswordsStorage.value\n",
    "    val passwordsStorage: SyncableLoginsStorage get() = lazyPasswordsStorage.value\n"
    "    val lazyAutofillStorage = lazy { AutofillCreditCardsAddressesStorage(context, lazySecurePrefs) }\n"
    "    val autofillStorage: AutofillCreditCardsAddressesStorage get() = lazyAutofillStorage.value\n",
    "autofillStorage",
)
# EngineProvider 空委托换正式版 GeckoCreditCardsAddressesStorageDelegate（GeckoProvider.kt 同款）。
patch(
    kt("components/EngineProvider.kt"),
    """import mozilla.components.concept.storage.Address
import mozilla.components.concept.storage.CreditCard
import mozilla.components.concept.storage.CreditCardEntry
import mozilla.components.concept.storage.CreditCardsAddressesStorageDelegate
import mozilla.components.service.sync.logins.GeckoLoginStorageDelegate
""",
    """import mozilla.components.service.sync.autofill.GeckoCreditCardsAddressesStorageDelegate
import mozilla.components.service.sync.logins.GeckoLoginStorageDelegate
""",
    "EngineProvider autofill imports",
)
patch(
    kt("components/EngineProvider.kt"),
    """                // Local login autofill/save only. Credit-card/address storage is not wired.
                geckoRuntime.autocompleteStorageDelegate = GeckoAutocompleteStorageDelegate(
                    creditCardsAddressesStorageDelegate = object : CreditCardsAddressesStorageDelegate {
                        override suspend fun onAddressesFetch(): List<Address> = emptyList()
                        override suspend fun onAddressSave(address: Address) = Unit
                        override suspend fun onCreditCardsFetch(): List<CreditCard> = emptyList()
                        override suspend fun onCreditCardSave(creditCard: CreditCardEntry) = Unit
                    },""",
    """                // Local autofill only: logins + addresses/cards, no account/sync/telemetry.
                geckoRuntime.autocompleteStorageDelegate = GeckoAutocompleteStorageDelegate(
                    creditCardsAddressesStorageDelegate = GeckoCreditCardsAddressesStorageDelegate(
                        storage = context.components.lazyAutofillStorage,
                        isCreditCardAutofillEnabled = { true },
                        isAddressAutofillEnabled = { true },
                    ),""",
    "autofill 委托接线",
)

# 4. 历史页与清理页导航注册。
patch(
    kt("state/AppState.kt"),
    "import org.mozilla.focus.logins.EllaLoginsFragment\n",
    "import org.mozilla.focus.logins.EllaLoginsFragment\n"
    "import org.mozilla.focus.history.EllaHistoryFragment\n"
    "import org.mozilla.focus.privacy.EllaClearDataFragment\n",
    "AppState history/clear imports",
)
patch(
    kt("state/AppState.kt"),
    "            Logins(EllaLoginsFragment::class.java),\n",
    "            Logins(EllaLoginsFragment::class.java),\n"
    "            History(EllaHistoryFragment::class.java),\n"
    "            ClearData(EllaClearDataFragment::class.java),\n",
    "Page.History/ClearData",
)
patch(
    kt("state/AppReducer.kt"),
    "        Screen.Settings.Page.Logins to Screen.Settings.Page.Start,\n",
    "        Screen.Settings.Page.Logins to Screen.Settings.Page.Start,\n"
    "        Screen.Settings.Page.History to Screen.Settings.Page.Start,\n"
    "        Screen.Settings.Page.ClearData to Screen.Settings.Page.Privacy,\n",
    "History/ClearData parent",
)
patch(
    kt("settings/SettingsScreen.kt"),
    """        SettingItem(
            title = R.string.ella_logins_title,
            summary = stringResource(id = R.string.ella_logins_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Logins) },
        )
""",
    """        SettingItem(
            title = R.string.ella_logins_title,
            summary = stringResource(id = R.string.ella_logins_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Logins) },
        )
        SettingItem(
            title = R.string.ella_history_title,
            summary = stringResource(id = R.string.ella_history_summary),
            onClick = { onSettingClick(Screen.Settings.Page.History) },
        )
""",
    "设置历史记录入口",
)

# 5. 清理页入口：隐私和安全 -> Cookie 类别下，紧跟 Cookie 和网站数据选项。
patch(
    FOCUS / "app/src/main/res/values/preference_keys.xml",
    '    <string name="pref_key_ella_privacy_mode" translatable="false">ella_privacy_mode</string>\n',
    '    <string name="pref_key_ella_privacy_mode" translatable="false">ella_privacy_mode</string>\n'
    '    <string name="pref_key_ella_clear_data" translatable="false">ella_clear_data</string>\n',
    "清理页偏好键",
)
patch(
    FOCUS / "app/src/main/res/xml/privacy_security_settings.xml",
    '            android:negativeButtonText="@string/action_cancel"/>\n',
    '            android:negativeButtonText="@string/action_cancel"/>\n'
    '        <androidx.preference.Preference\n'
    '            android:key="@string/pref_key_ella_clear_data"\n'
    '            android:layout="@layout/focus_preference_no_icon"\n'
    '            android:summary="@string/ella_clear_data_summary"\n'
    '            android:title="@string/ella_clear_data_title" />\n',
    "Cookie 下清理入口",
)
patch(
    kt("settings/privacy/PrivacySecuritySettingsFragment.kt"),
    """            resources.getString(R.string.pref_key_site_permissions) ->
                requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.SitePermissions))
""",
    """            resources.getString(R.string.pref_key_site_permissions) ->
                requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.SitePermissions))
            resources.getString(R.string.pref_key_ella_clear_data) ->
                requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.ClearData))
""",
    "清理页点击",
)
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_history_title">历史记录</string>
    <string name="ella_history_summary">普通模式保留的浏览历史</string>
    <string name="ella_clear_data_title">清理数据</string>
    <string name="ella_clear_data_summary">清理 Cookie、已保存的密码和自动填充表单数据</string>
</resources>""",
    "历史/清理文案",
)

for token, path in [
    ("ellaPrivacyMode) return", kt("activity/MainActivity.kt")),
    ("GeckoCreditCardsAddressesStorageDelegate", kt("components/EngineProvider.kt")),
    ("Page.ClearData", kt("settings/privacy/PrivacySecuritySettingsFragment.kt")),
    ("pref_key_ella_clear_data", FOCUS / "app/src/main/res/xml/privacy_security_settings.xml"),
]:
    assert token in path.read_text(), token
print("历史记录与清理页补丁完成：无账户/同步/遥测，下载通知未做")
