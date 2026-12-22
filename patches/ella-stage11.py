#!/usr/bin/env python3
"""Ella 本地密码：官方 logins 存储/委托/PromptFeature；无账户、无同步、无遥测。"""
import pathlib
ROOT=pathlib.Path.cwd(); FOCUS=ROOT/"mobile/android/focus-android"
def patch(p,old,new,label):
    s=p.read_text(); assert s.count(old)==1,(label,s.count(old),p); p.write_text(s.replace(old,new)); print("补丁OK",label)
def kt(r): return FOCUS/"app/src/main/java/org/mozilla/focus"/r
# deps
patch(FOCUS/"app/build.gradle","    implementation project(':components:feature-findinpage')\n",
"    implementation project(':components:feature-findinpage')\n    implementation project(':components:feature-logins')\n","feature-logins")
patch(FOCUS/"app/build.gradle","    implementation project(':components:service-location')\n",
"    implementation project(':components:service-location')\n    implementation project(':components:service-sync-logins')\n","service-sync-logins")
patch(FOCUS/"app/build.gradle","    implementation project(':components:lib-auth')\n",
"    implementation project(':components:lib-auth')\n    implementation project(':components:lib-dataprotect')\n","lib-dataprotect")
# Components storage (local only; Syncable class name is upstream storage impl, no sync engine/account wired)
patch(kt("Components.kt"),"import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\n",
"import mozilla.components.browser.storage.sync.PlacesBookmarksStorage\nimport mozilla.components.feature.logins.exceptions.LoginExceptionStorage\nimport mozilla.components.lib.dataprotect.SecureAbove22Preferences\nimport mozilla.components.service.sync.logins.SyncableLoginsStorage\n","Components logins imports")
patch(kt("Components.kt"),"    val bookmarksStorage by lazy { PlacesBookmarksStorage(context) }\n",
"""    val bookmarksStorage by lazy { PlacesBookmarksStorage(context) }

    // Ella local passwords only: no Firefox account, no sync engine, no telemetry.
    private val lazySecurePrefs = lazy {
        SecureAbove22Preferences(context = context, name = "ella_logins", forceInsecure = false, crashReporting = crashReporter)
    }
    val lazyPasswordsStorage = lazy { SyncableLoginsStorage(context, lazySecurePrefs) }
    val passwordsStorage: SyncableLoginsStorage get() = lazyPasswordsStorage.value
    val loginExceptionStorage by lazy { LoginExceptionStorage(context) }
""","Components passwordsStorage")
# EngineProvider delegate
patch(kt("components/EngineProvider.kt"),"import mozilla.components.browser.engine.gecko.GeckoEngine\n",
"""import mozilla.components.browser.engine.gecko.GeckoEngine
import mozilla.components.browser.engine.gecko.autofill.GeckoAutocompleteStorageDelegate
import mozilla.components.concept.storage.Address
import mozilla.components.concept.storage.CreditCard
import mozilla.components.concept.storage.CreditCardEntry
import mozilla.components.concept.storage.CreditCardsAddressesStorageDelegate
import mozilla.components.service.sync.logins.GeckoLoginStorageDelegate
""","EngineProvider logins imports")
patch(kt("components/EngineProvider.kt"),"            runtime = createRuntime(builder.build())\n",
"""            runtime = createRuntime(builder.build()).also { geckoRuntime ->
                // Local login autofill/save only. Credit-card/address storage is not wired.
                geckoRuntime.autocompleteStorageDelegate = GeckoAutocompleteStorageDelegate(
                    creditCardsAddressesStorageDelegate = object : CreditCardsAddressesStorageDelegate {
                        override suspend fun onAddressesFetch(): List<Address> = emptyList()
                        override suspend fun onAddressSave(address: Address) = Unit
                        override suspend fun onCreditCardsFetch(): List<CreditCard> = emptyList()
                        override suspend fun onCreditCardSave(creditCard: CreditCardEntry) = Unit
                    },
                    loginStorageDelegate = GeckoLoginStorageDelegate(
                        loginStorage = context.components.lazyPasswordsStorage,
                        isLoginAutofillEnabled = { true },
                    ),
                    applicationScope = context.components.applicationScope,
                )
            }
""","EngineProvider autocomplete delegate")
# BrowserFragment PromptFeature + LoginSelectBar overlay
patch(kt("fragment/BrowserFragment.kt"),"import mozilla.components.feature.prompts.PromptFeature\n",
"""import mozilla.components.feature.prompts.PromptFeature
import mozilla.components.feature.prompts.login.LoginDelegate
import mozilla.components.feature.prompts.login.LoginSelectBar
import mozilla.components.service.sync.logins.DefaultLoginValidationDelegate
import org.mozilla.focus.state.Screen as FocusScreen
""","BrowserFragment logins imports")
patch(kt("fragment/BrowserFragment.kt"),"                fileUploadsDirCleaner = requireComponents.fileUploadsDirCleaner,\n",
"""                fileUploadsDirCleaner = requireComponents.fileUploadsDirCleaner,
                loginValidationDelegate = DefaultLoginValidationDelegate(requireComponents.lazyPasswordsStorage),
                isLoginAutofillEnabled = { true },
                isSaveLoginEnabled = { true },
                loginExceptionStorage = requireComponents.loginExceptionStorage,
                loginDelegate = object : LoginDelegate {
                    override val loginPickerView = LoginSelectBar(requireContext()).apply {
                        visibility = View.GONE
                        (view as? android.view.ViewGroup)?.addView(
                            this,
                            android.widget.FrameLayout.LayoutParams(
                                android.view.ViewGroup.LayoutParams.MATCH_PARENT,
                                android.view.ViewGroup.LayoutParams.WRAP_CONTENT,
                                Gravity.BOTTOM,
                            ),
                        )
                    }
                    override val onManageLogins = {
                        requireComponents.appStore.dispatch(
                            AppAction.OpenSettings(page = FocusScreen.Settings.Page.Logins),
                        )
                    }
                },
""","PromptFeature logins")
# Settings navigation
patch(kt("state/AppState.kt"),"import org.mozilla.focus.bookmarks.EllaBookmarksFragment\n",
"import org.mozilla.focus.bookmarks.EllaBookmarksFragment\nimport org.mozilla.focus.logins.EllaLoginsFragment\n","AppState logins import")
patch(kt("state/AppState.kt"),"            Bookmarks(EllaBookmarksFragment::class.java),\n",
"            Bookmarks(EllaBookmarksFragment::class.java),\n            Logins(EllaLoginsFragment::class.java),\n","Page.Logins")
patch(kt("state/AppReducer.kt"),"        Screen.Settings.Page.Bookmarks to Screen.Settings.Page.Start,\n",
"        Screen.Settings.Page.Bookmarks to Screen.Settings.Page.Start,\n        Screen.Settings.Page.Logins to Screen.Settings.Page.Start,\n","Logins parent")
patch(kt("settings/SettingsScreen.kt"),"""        SettingItem(
            title = R.string.ella_bookmarks_title,
            summary = stringResource(id = R.string.ella_bookmarks_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Bookmarks) },
        )
""","""        SettingItem(
            title = R.string.ella_bookmarks_title,
            summary = stringResource(id = R.string.ella_bookmarks_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Bookmarks) },
        )
        SettingItem(
            title = R.string.ella_logins_title,
            summary = stringResource(id = R.string.ella_logins_summary),
            onClick = { onSettingClick(Screen.Settings.Page.Logins) },
        )
""","SettingsScreen logins row")
patch(FOCUS/"app/src/main/res/values/strings.xml","</resources>",
"""    <string name="ella_logins_title">密码</string>
    <string name="ella_logins_summary">本地保存和自动填充密码，不同步</string>
</resources>""","logins strings")
for token,path in [("SyncableLoginsStorage","Components.kt"),("GeckoLoginStorageDelegate","components/EngineProvider.kt"),
("DefaultLoginValidationDelegate","fragment/BrowserFragment.kt"),("Page.Logins","state/AppReducer.kt")]:
    assert token in kt(path).read_text(),token
print("本地密码补丁完成：无账户/同步/遥测接线")
