#!/usr/bin/env python3
"""Ella 阶段4补丁：只留谷歌、包名 com.ella.focus、删搜索建议、首页狐狸按钮、去遥测。"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
TOOLBAR = ROOT / "mobile/android/android-components/components/browser/toolbar"
CONCEPT_TOOLBAR = ROOT / "mobile/android/android-components/components/concept/toolbar"
FEATURE_TOOLBAR = ROOT / "mobile/android/android-components/components/feature/toolbar"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


# ===== 阶段4片段 A =====
# Ella 阶段4子任务A补丁片段：将合并进 ella-stage4.py。
# 沿用 stage3 的 patch()/kt()/FOCUS/ROOT 约定，本片段不重复定义、不 import。
# 内容：1) 搜索引擎只留谷歌；2) 包名 com.ella.focus + 划词标签 Ella Focus。
# 每处锚点均已对上游源码逐处核对唯一性（shortcuts 每文件 targetPackage
# 出现 2 次，单独断言次数后整体替换）。

# ---------------------------------------------------------------------------
# 1. 搜索引擎只留谷歌
# ---------------------------------------------------------------------------

# 1.1 重写 SearchFilterMiddleware：白名单只留谷歌（id 以 google 开头，
# 覆盖 google / google-b-m / google-b-1-m / google-com-nocodes 等变体；
# 上游打包 list.json 每个 locale 的 visibleDefaultEngines 都含 google*），
# 并强制谷歌为默认（含隐私默认与地区默认），清空自定义/隐藏/附加列表。
# 改默认、加自定义、隐藏、恢复等动作一律不放行，设置入口删除后这里兜底。
patch(
    kt("search/SearchFilterMiddleware.kt"),
    """/** [Middleware] for modifying the loaded list of [SearchEngine]s. */
class SearchFilterMiddleware : Middleware<BrowserState, BrowserAction> {
    override fun invoke(
        store: Store<BrowserState, BrowserAction>,
        next: (BrowserAction) -> Unit,
        action: BrowserAction,
    ) {
        if (action is SearchAction.SetSearchEnginesAction) {
            val newAction = action.copy(regionSearchEngines = action.regionSearchEngines.filterBing())

            next(newAction)
        } else {
            next(action)
        }
    }
}

private fun List<SearchEngine>.filterBing(): List<SearchEngine> {
    return filter { searchEngine -> searchEngine.id != "bing" }
}
""",
    """/** [Middleware] for modifying the loaded list of [SearchEngine]s. Ella keeps Google only. */
class SearchFilterMiddleware : Middleware<BrowserState, BrowserAction> {
    override fun invoke(
        store: Store<BrowserState, BrowserAction>,
        next: (BrowserAction) -> Unit,
        action: BrowserAction,
    ) {
        when (action) {
            is SearchAction.SetSearchEnginesAction -> next(action.onlyGoogle())
            is SearchAction.ApplicationSearchEnginesLoaded ->
                next(action.copy(applicationSearchEngines = action.applicationSearchEngines.onlyGoogle()))
            // Ella 只有谷歌：不接受自定义/附加引擎，不允许隐藏、恢复或改默认。
            is SearchAction.UpdateCustomSearchEngineAction,
            is SearchAction.AddAdditionalSearchEngineAction,
            is SearchAction.ShowSearchEngineAction,
            is SearchAction.HideSearchEngineAction,
            is SearchAction.RestoreHiddenSearchEnginesAction,
            is SearchAction.UpdateDisabledSearchEngineIdsAction,
            is SearchAction.SelectSearchEngineAction,
            is SearchAction.SelectPrivateSearchEngineAction -> Unit
            else -> next(action)
        }
    }
}

private fun SearchEngine.isGoogle(): Boolean = id.startsWith("google")

private fun List<SearchEngine>.onlyGoogle(): List<SearchEngine> = filter { it.isGoogle() }

private fun SearchAction.SetSearchEnginesAction.onlyGoogle(): SearchAction.SetSearchEnginesAction {
    // 谷歌可能被用户隐藏或只在附加列表里，四个列表一起找。
    val google =
        (regionSearchEngines + hiddenSearchEngines + additionalSearchEngines + additionalAvailableSearchEngines)
            .firstOrNull { it.isGoogle() }
            // 打包配置每个地区都有谷歌；万一没有，退回地区列表第一个，避免无搜索引擎可用。
            ?: regionSearchEngines.firstOrNull()
            ?: return copy(
                customSearchEngines = emptyList(),
                hiddenSearchEngines = emptyList(),
                disabledSearchEngineIds = emptyList(),
                additionalSearchEngines = emptyList(),
                additionalAvailableSearchEngines = emptyList(),
            )
    return copy(
        regionSearchEngines = listOf(google),
        customSearchEngines = emptyList(),
        hiddenSearchEngines = emptyList(),
        disabledSearchEngineIds = emptyList(),
        additionalSearchEngines = emptyList(),
        additionalAvailableSearchEngines = emptyList(),
        userSelectedSearchEngineId = google.id,
        userSelectedSearchEngineName = google.name,
        userSelectedPrivateSearchEngineId = google.id,
        userSelectedPrivateSearchEngineName = google.name,
        regionDefaultSearchEngineId = google.id,
        regionSearchEnginesOrder = listOf(google.id),
    )
}
""",
    "SearchFilterMiddleware 只留谷歌",
)

# 1.2 过滤中间件移到 SearchMiddleware 之前：被拦截的动作不会再被
# SearchMiddleware 落盘（自定义引擎保存、默认选择持久化）。
patch(
    kt("Components.kt"),
    """                        SearchMiddleware(
                            context,
                            migration = SearchMigration(context),
                            searchEngineSelectorConfig = getSearchEngineSelectorConfig(context),
                        ),
                        SearchFilterMiddleware(),""",
    """                        SearchFilterMiddleware(),
                        SearchMiddleware(
                            context,
                            migration = SearchMigration(context),
                            searchEngineSelectorConfig = getSearchEngineSelectorConfig(context),
                        ),""",
    "SearchFilterMiddleware 提前",
)

# 1.3 不用远程搜索配置：getSearchEngineSelectorConfig 直接返回 null，
# 只走打包的 list.json（经 1.1 过滤后只剩谷歌）。连带删掉失效的 import。
patch(
    kt("Components.kt"),
    """/** Gets a [SearchEngineSelectorConfig] for the app and device. */
private fun getSearchEngineSelectorConfig(context: Context): SearchEngineSelectorConfig? {
    if (!context.settings.useRemoteSearchConfiguration && !context.settings.useSearchConfigV3) {
        return null
    }

    val updateChannel =
        when (BuildConfig.BUILD_TYPE) {
            "debug" -> SearchUpdateChannel.DEFAULT
            "nightly",
            "benchmark" -> SearchUpdateChannel.NIGHTLY
            "beta" -> SearchUpdateChannel.BETA
            "release" -> SearchUpdateChannel.RELEASE
            else -> {
                throw IllegalStateException("Unknown build type: ${BuildConfig.BUILD_TYPE}")
            }
        }

    val deviceType =
        if (context.isTablet()) {
            SearchDeviceType.TABLET
        } else {
            SearchDeviceType.SMARTPHONE
        }

    return SearchEngineSelectorConfig(
        appName = SearchApplicationName.FOCUS_ANDROID,
        appVersion = context.appVersionName,
        deviceType = deviceType,
        experiment = "",
        updateChannel = updateChannel,
        service = context.components.remoteSettingsService,
        useSearchConfigV3 = context.settings.useSearchConfigV3,
    )
}""",
    """/**
 * Ella 不使用远程搜索配置，始终返回 null，只用打包的搜索引擎列表。
 * 保留函数签名，调用处不用改。
 */
@Suppress("UNUSED_PARAMETER")
private fun getSearchEngineSelectorConfig(context: Context): SearchEngineSelectorConfig? = null""",
    "getSearchEngineSelectorConfig 返回 null",
)
for _s4a_import in [
    "import mozilla.components.feature.search.SearchApplicationName\n",
    "import mozilla.components.feature.search.SearchDeviceType\n",
    "import mozilla.components.feature.search.SearchUpdateChannel\n",
    "import mozilla.components.support.ktx.android.content.appVersionName\n",
    "import org.mozilla.focus.ext.isTablet\n",
]:
    patch(kt("Components.kt"), _s4a_import, "", f"删失效 import {_s4a_import.strip()}")

# 1.4 设置删入口：手动添加（search_engine_settings.xml 里的 Preference）。
patch(
    FOCUS / "app/src/main/res/xml/search_engine_settings.xml",
    """    <androidx.preference.Preference
        android:icon="@drawable/mozac_ic_plus_24"
        android:key="@string/pref_key_manual_add_search_engine"
        android:title="@string/preference_search_add3" />
""",
    "",
    "删手动添加搜索引擎入口",
)

# 1.5 设置删入口：已安装引擎页的菜单（删除/恢复默认）与手动添加点击处理、
# 语言变更时的恢复默认逻辑，一并删掉失效 import 与辅助函数。
# companion 的 languageChanged 保留：LanguageMiddleware 还会写它。
_s4a_installed = kt("settings/InstalledSearchEnginesSettingsFragment.kt")
patch(
    _s4a_installed,
    """import android.os.Bundle
import android.view.Menu
import android.view.MenuInflater
import android.view.MenuItem
import androidx.preference.Preference
import kotlin.collections.forEach as withEach
import mozilla.components.browser.state.state.SearchState
import mozilla.components.browser.state.state.availableSearchEngines
import mozilla.components.browser.state.state.searchEngines
import mozilla.components.browser.state.store.BrowserStore
import mozilla.components.feature.search.SearchUseCases
import mozilla.telemetry.glean.private.NoExtras
import org.mozilla.focus.GleanMetrics.SearchEngines
import org.mozilla.focus.R
import org.mozilla.focus.ext.requireComponents
import org.mozilla.focus.ext.showToolbar
import org.mozilla.focus.search.RadioSearchEngineListPreference
import org.mozilla.focus.state.AppAction
import org.mozilla.focus.state.Screen
""",
    """import android.os.Bundle
import org.mozilla.focus.R
import org.mozilla.focus.ext.showToolbar
import org.mozilla.focus.search.RadioSearchEngineListPreference
""",
    "InstalledSearchEngines 删失效 import",
)
patch(
    _s4a_installed,
    """        showToolbar(getString(R.string.preference_choose_search_engine))

        if (languageChanged) {
            restoreSearchEngines()
        } else {
            refetchSearchEngines()
        }
    }
""",
    """        showToolbar(getString(R.string.preference_choose_search_engine))

        // Ella 只有谷歌：语言变更只刷新列表，不再恢复默认引擎。
        languageChanged = false
        refetchSearchEngines()
    }
""",
    "InstalledSearchEngines 语言变更不恢复",
)
patch(
    _s4a_installed,
    """    override fun onCreateMenu(menu: Menu, menuInflater: MenuInflater) {
        super.onCreateMenu(menu, menuInflater)
        menuInflater.inflate(R.menu.menu_search_engines, menu)
    }

    override fun onPrepareMenu(menu: Menu) {
        super.onPrepareMenu(menu)
        menu.findItem(R.id.menu_restore_default_engines)?.let {
            it.isEnabled = !requireComponents.store.state.search.hasDefaultSearchEnginesOnly()
        }
    }

    override fun onMenuItemSelected(menuItem: MenuItem): Boolean {
        val currentEnginesCount = requireComponents.store.state.search.searchEngines.size

        return when (menuItem.itemId) {
            R.id.menu_remove_search_engines -> {
                requireComponents.appStore.dispatch(AppAction.OpenSettings(Screen.Settings.Page.SearchRemove))
                SearchEngines.openRemoveScreen.record(SearchEngines.OpenRemoveScreenExtra(currentEnginesCount))

                true
            }
            R.id.menu_restore_default_engines -> {
                restoreSearchEngines()
                SearchEngines.restoreDefaultEngines.record(
                    SearchEngines.RestoreDefaultEnginesExtra(currentEnginesCount)
                )
                true
            }
            else -> false
        }
    }

    private fun restoreSearchEngines() {
        restoreSearchDefaults(requireComponents.store, requireComponents.searchUseCases)
        refetchSearchEngines()
        languageChanged = false
    }

    override fun onPreferenceTreeClick(preference: Preference): Boolean {
        return when (preference.key) {
            resources.getString(R.string.pref_key_manual_add_search_engine) -> {
                requireComponents.appStore.dispatch(AppAction.OpenSettings(page = Screen.Settings.Page.SearchAdd))
                SearchEngines.addEngineTapped.record(NoExtras())

                return true
            }
            else -> {
                super.onPreferenceTreeClick(preference)
            }
        }
    }

""",
    "",
    "InstalledSearchEngines 删删除/恢复/手动添加入口",
)
patch(
    _s4a_installed,
    """
private fun SearchState.hasDefaultSearchEnginesOnly(): Boolean {
    return availableSearchEngines.isEmpty() && additionalSearchEngines.isEmpty() && customSearchEngines.isEmpty()
}

private fun restoreSearchDefaults(store: BrowserStore, useCases: SearchUseCases) {
    store.state.search.customSearchEngines.withEach { searchEngine ->
        useCases.removeSearchEngine(searchEngine)
    }
    store.state.search.hiddenSearchEngines.withEach { searchEngine ->
        useCases.addSearchEngine(searchEngine)
    }
}
""",
    "",
    "InstalledSearchEngines 删恢复辅助函数",
)

# ---------------------------------------------------------------------------
# 2. 包名 com.ella.focus + 划词标签 Ella Focus
# ---------------------------------------------------------------------------

# 2.1 applicationId 改 com.ella.focus，并去掉 focus flavor 的 ".focus"
# 后缀，否则正式版包名会变成 com.ella.focus.focus。
# 改后：release=com.ella.focus，debug/beta/nightly 各带原后缀。
patch(
    FOCUS / "app/build.gradle",
    '        applicationId "org.mozilla"',
    '        applicationId "com.ella.focus"',
    "applicationId com.ella.focus",
)
patch(
    FOCUS / "app/build.gradle",
    """        focus {
            dimension "product"

            applicationIdSuffix ".focus"
""",
    """        focus {
            dimension "product"
""",
    "去掉 focus 包名后缀",
)

# 2.2 shortcuts.xml 的 targetPackage 跟新包名（每文件 2 处，断言后全替换）。
for _s4a_rel, _s4a_old_pkg, _s4a_new_pkg in [
    ("app/src/focusRelease/res/xml/shortcuts.xml", "org.mozilla.focus", "com.ella.focus"),
    ("app/src/focusDebug/res/xml/shortcuts.xml", "org.mozilla.focus.debug", "com.ella.focus.debug"),
    ("app/src/focusBeta/res/xml/shortcuts.xml", "org.mozilla.focus.beta", "com.ella.focus.beta"),
    ("app/src/focusNightly/res/xml/shortcuts.xml", "org.mozilla.focus.nightly", "com.ella.focus.nightly"),
]:
    _s4a_path = FOCUS / _s4a_rel
    _s4a_text = _s4a_path.read_text()
    _s4a_anchor = f'android:targetPackage="{_s4a_old_pkg}"'
    assert _s4a_text.count(_s4a_anchor) == 2, f"shortcuts targetPackage 锚点次数不对：{_s4a_rel}"
    _s4a_path.write_text(
        _s4a_text.replace(_s4a_anchor, f'android:targetPackage="{_s4a_new_pkg}"')
    )
    print(f"补丁OK shortcuts targetPackage {_s4a_rel}")

# 2.3 划词搜索标签改 Ella：默认 + 简体/繁体中文（focus/beta/nightly 三档）。
# klar 档与其它语言未动。
for _s4a_rel, _s4a_labels in [
    (
        "app/src/main/res/values/strings.xml",
        [
            ("text_selection_search_action_focus", "Search in Focus", "Search in Ella Focus"),
            ("text_selection_search_action_focus_beta", "Search in Focus Beta", "Search in Ella Focus Beta"),
            ("text_selection_search_action_focus_nightly", "Search in Focus Nightly", "Search in Ella Focus Nightly"),
        ],
    ),
    (
        "app/src/main/res/values-zh-rCN/strings.xml",
        [
            ("text_selection_search_action_focus", "Focus · 搜索", "Ella Focus · 搜索"),
            ("text_selection_search_action_focus_beta", "Focus Beta · 搜索", "Ella Focus Beta · 搜索"),
            ("text_selection_search_action_focus_nightly", "Focus Nightly · 搜索", "Ella Focus Nightly · 搜索"),
        ],
    ),
    (
        "app/src/main/res/values-zh-rTW/strings.xml",
        [
            ("text_selection_search_action_focus", "使用 Focus 搜尋", "使用 Ella Focus 搜尋"),
            ("text_selection_search_action_focus_beta", "使用 Focus Beta 搜尋", "使用 Ella Focus Beta 搜尋"),
            ("text_selection_search_action_focus_nightly", "使用 Focus Nightly 搜尋", "使用 Ella Focus Nightly 搜尋"),
        ],
    ),
    (
        "app/src/main/res/values-zh-rHK/strings.xml",
        [
            ("text_selection_search_action_focus", "喺 Focus 度搜尋", "喺 Ella Focus 度搜尋"),
            ("text_selection_search_action_focus_beta", "喺 Focus Beta 度搜尋", "喺 Ella Focus Beta 度搜尋"),
            ("text_selection_search_action_focus_nightly", "喺 Focus Nightly 度搜尋", "喺 Ella Focus Nightly 度搜尋"),
        ],
    ),
]:
    for _s4a_name, _s4a_old_label, _s4a_new_label in _s4a_labels:
        patch(
            FOCUS / _s4a_rel,
            f'<string name="{_s4a_name}" tools:ignore="BrandUsage,UnusedResources">{_s4a_old_label}</string>',
            f'<string name="{_s4a_name}" tools:ignore="BrandUsage,UnusedResources">{_s4a_new_label}</string>',
            f"划词标签 {_s4a_rel} {_s4a_name}",
        )

print("阶段4子任务A补丁片段应用完成")

# ===== 阶段4片段 B =====
# Ella 阶段4子任务B补丁片段（并入 ella-stage4.py 后运行，勿单独执行）：
# 3) 彻底删除「获取搜索建议」；4) 删首页 logo 字标，搜索框右侧加官方
#    紫色狐狸 ic_launcher 按钮打开扩展管理页。
# 前提：已按 stage3 约定定义 ROOT / FOCUS / patch() / kt()，且阶段3补丁
# 已先行应用（扩展管理页 Screen.Settings.Page.Addons 与文案
# R.string.ella_addons_title 来自阶段3）。锚点均对上游锁定版
# （FIREFOX_162_0_2_RELEASE）核实，逐处断言唯一，对不上直接失败。
import re as _re
import shutil as _shutil

# ---------------------------------------------------------------------------
# 3) 彻底删除获取搜索建议
# ---------------------------------------------------------------------------

# 3.1 设置行与键：search_settings.xml 的建议开关行 + preference_keys 键
patch(
    FOCUS / "app/src/main/res/xml/search_settings.xml",
    """    <org.mozilla.focus.searchsuggestions.ui.SearchSuggestionsPreference
        android:defaultValue="false"
        android:key="@string/pref_key_show_search_suggestions"
        android:title="@string/preference_show_search_suggestions"
        android:summary="@string/preference_show_search_suggestions_summary"/>

""",
    "",
    "删除搜索建议设置行",
)
patch(
    FOCUS / "app/src/main/res/values/preference_keys.xml",
    '    <string name="pref_key_show_search_suggestions" translatable="false">'
    '<xliff:g id="preference_key">pref_show_search_suggestions</xliff:g></string>\n',
    "",
    "删除 pref_key_show_search_suggestions",
)

# 3.2 Settings 方法：shouldShowSearchSuggestions / userHasToggled… /
#     userHasDismissed… 及 SearchSuggestionsPreferences import
_settings = kt("utils/Settings.kt")
patch(
    _settings,
    "import org.mozilla.focus.searchsuggestions.SearchSuggestionsPreferences\n",
    "",
    "Settings 删除建议 import",
)
patch(
    _settings,
    """    /** Checks if search suggestions are enabled. Defaults to false. */
    fun shouldShowSearchSuggestions(): Boolean =
        preferences.getBoolean(
            getPreferenceKey(R.string.pref_key_show_search_suggestions),
            false,
        )

""",
    "",
    "Settings 删除 shouldShowSearchSuggestions",
)
patch(
    _settings,
    """    /** Checks if the user has ever manually toggled the search suggestions setting. */
    fun userHasToggledSearchSuggestions(): Boolean =
        preferences.getBoolean(SearchSuggestionsPreferences.TOGGLED_SUGGESTIONS_PREF, false)

    /** Checks if the user has dismissed the "no suggestions" message in the search bar. */
    fun userHasDismissedNoSuggestionsMessage(): Boolean =
        preferences.getBoolean(SearchSuggestionsPreferences.DISMISSED_NO_SUGGESTIONS_PREF, false)

""",
    "",
    "Settings 删除建议 toggled/dismissed 方法",
)

# 3.3 SearchSettingsFragment 监听：OnSharedPreferenceChangeListener 全套
#     （接口、注册/注销、回调、相关 import），只留搜索设置页本体
_search_settings = kt("settings/SearchSettingsFragment.kt")
patch(
    _search_settings,
    "import android.content.SharedPreferences\n",
    "",
    "SearchSettingsFragment 删除 SharedPreferences import",
)
patch(
    _search_settings,
    "import org.mozilla.focus.GleanMetrics.ShowSearchSuggestions\n",
    "",
    "SearchSettingsFragment 删除 ShowSearchSuggestions import",
)
patch(
    _search_settings,
    "class SearchSettingsFragment : BaseSettingsFragment(), SharedPreferences.OnSharedPreferenceChangeListener {",
    "class SearchSettingsFragment : BaseSettingsFragment() {",
    "SearchSettingsFragment 删除监听接口",
)
patch(
    _search_settings,
    """    override fun onResume() {
        super.onResume()

        preferenceManager.sharedPreferences?.registerOnSharedPreferenceChangeListener(this)

        showToolbar(getString(R.string.preference_category_search))
    }

    override fun onPause() {
        preferenceManager.sharedPreferences?.unregisterOnSharedPreferenceChangeListener(this)
        super.onPause()
    }
""",
    """    override fun onResume() {
        super.onResume()

        showToolbar(getString(R.string.preference_category_search))
    }
""",
    "SearchSettingsFragment 删除监听注册/注销",
)
patch(
    _search_settings,
    """
    override fun onSharedPreferenceChanged(sharedPreferences: SharedPreferences, key: String?) {
        when (key) {
            resources.getString(R.string.pref_key_show_search_suggestions) ->
                ShowSearchSuggestions.changedFromSettings.record(
                    ShowSearchSuggestions.ChangedFromSettingsExtra(sharedPreferences.getBoolean(key, false))
                )
        }
    }
""",
    "",
    "SearchSettingsFragment 删除 onSharedPreferenceChanged",
)

# 3.4 SupportUtils SUMO 主题
patch(
    kt("utils/SupportUtils.kt"),
    '        SEARCH_SUGGESTIONS("search-suggestions-focus-android"),\n',
    "",
    "SupportUtils 删除 SEARCH_SUGGESTIONS SUMO",
)

# 3.5 UrlInputFragment 装配：import / ViewModel / setup+observe 三函数 /
#     setSearchQuery 调用 / searchViewContainer 全部引用 / 随之无调用方的
#     onSearch（其唯一调用方是建议选中观察者）。域名自动补全
#     （shipped/custom domains）与工具栏内联补全不属于搜索建议，保留。
_url_input = kt("fragment/UrlInputFragment.kt")
patch(
    _url_input,
    "import androidx.fragment.app.activityViewModels\n",
    "",
    "UrlInputFragment 删除 activityViewModels import",
)
patch(
    _url_input,
    """import org.mozilla.focus.searchsuggestions.SearchSuggestionsViewModel
import org.mozilla.focus.searchsuggestions.ui.SearchSuggestionsFragment
""",
    "",
    "UrlInputFragment 删除建议 import",
)
patch(
    _url_input,
    "    private val searchSuggestionsViewModel: SearchSuggestionsViewModel by activityViewModels()\n\n",
    "",
    "UrlInputFragment 删除建议 ViewModel",
)
patch(
    _url_input,
    """        if (binding.searchViewContainer.layoutParams is ViewGroup.MarginLayoutParams) {
            val marginParams = binding.searchViewContainer.layoutParams as ViewGroup.MarginLayoutParams
            marginParams.topMargin = topMargin
        }

""",
    "",
    "UrlInputFragment 删除 searchViewContainer 边距调整",
)
patch(
    _url_input,
    """        setupTopSitesView()
        setupSearchSuggestionsFragment()
        observeSearchSuggestions()
        observeAutocompleteSuggestions()
        setupToolbarAndFeatures()""",
    """        setupTopSitesView()
        setupToolbarAndFeatures()""",
    "UrlInputFragment 删除建议装配调用",
)
patch(
    _url_input,
    """    private fun setupSearchSuggestionsFragment() {
        childFragmentManager
            .beginTransaction()
            .replace(binding.searchViewContainer.id, SearchSuggestionsFragment.create())
            .commit()
    }

    private fun observeSearchSuggestions() {
        searchSuggestionsViewModel.selectedSearchSuggestion.observe(viewLifecycleOwner) { suggestion ->
            suggestion?.let {
                val isActualSuggestion = searchSuggestionsViewModel.searchQuery.value != it
                val alwaysSearchEnabled = searchSuggestionsViewModel.alwaysSearch
                val finalIsSuggestion = if (alwaysSearchEnabled) false else isActualSuggestion
                onSearch(it, isSuggestion = finalIsSuggestion, alwaysSearch = alwaysSearchEnabled)
                searchSuggestionsViewModel.clearSearchSuggestion()
            }
        }
    }

    private fun observeAutocompleteSuggestions() {
        searchSuggestionsViewModel.autocompleteSuggestion.observe(viewLifecycleOwner) { text ->
            if (text != null) {
                searchSuggestionsViewModel.clearAutocompleteSuggestion()
                binding.browserToolbar.setSearchTerms(text)
            }
        }
    }

""",
    "",
    "UrlInputFragment 删除建议 setup/observe 函数",
)
patch(
    _url_input,
    """            binding.searchViewContainer.isVisible = false
            binding.menuView.isVisible = false""",
    """            binding.menuView.isVisible = false""",
    "UrlInputFragment 删除 overlay 建议容器隐藏",
)
patch(
    _url_input,
    """    private fun onSearch(
        query: String,
        @Suppress("UNUSED_PARAMETER") isSuggestion: Boolean = false,
        alwaysSearch: Boolean = false,
    ) {
        if (alwaysSearch) {
            search(query)
        } else {
            if (URLStringUtils.isURLLike(query)) {
                openUrl(query)
            } else {
                search(query)
            }
        }

        val defaultSearchEngineName = requireComponents.store.defaultSearchEngineName().lowercase()
        BrowserSearch.searchCount["$defaultSearchEngineName.suggestion"].add()
    }

""",
    "",
    "UrlInputFragment 删除无调用方 onSearch",
)
# search() / openUrl() 末尾各一处 setSearchQuery("")，用上下文区分锚点
patch(
    _url_input,
    """                    },
            )
        }

        searchSuggestionsViewModel.setSearchQuery("")
    }

    private fun openUrl(url: String) {""",
    """                    },
            )
        }
    }

    private fun openUrl(url: String) {""",
    "UrlInputFragment search() 删除 setSearchQuery",
)
patch(
    _url_input,
    """                private = true,
                originalInput = url,
            )
        }

        searchSuggestionsViewModel.setSearchQuery("")
    }
""",
    """                private = true,
                originalInput = url,
            )
        }
    }
""",
    "UrlInputFragment openUrl() 删除 setSearchQuery",
)
patch(
    _url_input,
    """    internal fun onStartEditing() {
        if (tab != null) {
            binding.searchViewContainer.isVisible = true
        }
    }
""",
    """    internal fun onStartEditing() {
        // Ella：搜索建议已删除，开始编辑无额外界面要显示（保留回调供工具栏调用）。
    }
""",
    "UrlInputFragment onStartEditing 去建议容器",
)
patch(
    _url_input,
    """    internal fun onTextChange(text: String) {
        searchSuggestionsViewModel.setSearchQuery(text)

        if (text.trim().isEmpty()) {
            binding.searchViewContainer.isVisible = false

            if (!isOverlay) {
                animateExit()
            }
        } else {
            binding.menuView.isVisible = false

            if (!isOverlay && !binding.dismissView.isVisible) {
                animateEnter()
                binding.dismissView.isVisible = true
            }

            binding.searchViewContainer.isVisible = true
        }
    }""",
    """    internal fun onTextChange(text: String) {
        if (text.trim().isEmpty()) {
            if (!isOverlay) {
                animateExit()
            }
        } else {
            binding.menuView.isVisible = false

            if (!isOverlay && !binding.dismissView.isVisible) {
                animateEnter()
                binding.dismissView.isVisible = true
            }
        }
    }""",
    "UrlInputFragment onTextChange 去建议容器",
)

# 3.6 文案 8 键全语言：values*/strings.xml 逐文件删（含紧邻上方注释）。
#     默认 values 每键必须恰好删 1 处；各语言译文可缺键，删后断言零残留。
_suggestion_string_keys = [
    "preference_show_search_suggestions",
    "preference_show_search_suggestions_summary",
    "enable_search_suggestion_title2",
    "enable_search_suggestion_description",
    "enable_search_suggestions_no",
    "enable_search_suggestions_yes",
    "no_suggestions_message",
    "dismiss_no_suggestions_prompt_button",
]
_removed_per_key = {key: 0 for key in _suggestion_string_keys}
for _strings in sorted((FOCUS / "app/src/main/res").glob("values*/strings.xml")):
    _text = _strings.read_text()
    _original = _text
    for _key in _suggestion_string_keys:
        # 先删紧贴该键上方的注释块（Mozilla 文案注释在字符串上一行）
        _text = _re.sub(
            r"[ \t]*<!--(?:(?!-->).)*-->[ \t]*\n(?=[ \t]*<string name=\""
            + _key
            + r"\")",
            "",
            _text,
            flags=_re.S,
        )
        _text, _count = _re.subn(
            r"[ \t]*<string name=\"" + _key + r"\"[^>]*>.*?</string>[ \t]*\n",
            "",
            _text,
        )
        if _strings.parent.name == "values":
            assert _count == 1, f"默认文案 {_key} 删除 {_count} 处（期望 1）"
        _removed_per_key[_key] += _count
    if _text != _original:
        _strings.write_text(_text)
for _key, _count in _removed_per_key.items():
    assert _count > 0, f"文案 {_key} 全语言一处未删，锚点失效"
print(f"补丁OK 搜索建议文案8键全语言删除 {_removed_per_key}")

# 3.7 颜色：values 与 values-night 各 5 个 searchSuggestionPrompt* + 注释
for _colors_rel in ["values/colors.xml", "values-night/colors.xml"]:
    _colors = FOCUS / "app/src/main/res" / _colors_rel
    _text = _colors.read_text()
    _text, _comment_count = _re.subn(r"[ \t]*<!-- Search Suggestions -->[ \t]*\n", "", _text)
    _text, _color_count = _re.subn(
        r"[ \t]*<color name=\"searchSuggestionPrompt[^\"]*\">[^<]*</color>[ \t]*\n",
        "",
        _text,
    )
    assert _comment_count == 1 and _color_count == 5, (
        f"{_colors_rel} 建议颜色删除异常：注释 {_comment_count}、颜色 {_color_count}（期望 1/5）"
    )
    _colors.write_text(_text)
    print(f"补丁OK 删除搜索建议颜色 {_colors_rel}")

# 3.8 legacy_metrics 指标：show_search_suggestions 与 search_suggestions
#     两个顶层类别整段删除（到下一个顶层类别为止），相邻类别须保留
_metrics = FOCUS / "app/legacy_metrics.yaml"
_metrics_lines = _metrics.read_text().splitlines(keepends=True)
for _category, _next_category in [
    ("show_search_suggestions", "downloads"),
    ("search_suggestions", "advanced_settings"),
]:
    _starts = [i for i, line in enumerate(_metrics_lines) if line == f"{_category}:\n"]
    assert len(_starts) == 1, f"legacy_metrics {_category} 出现 {len(_starts)} 次（期望 1）"
    _start = _starts[0]
    _end = _start + 1
    while _end < len(_metrics_lines) and not _re.match(r"^[a-z_]+:\s*$", _metrics_lines[_end]):
        _end += 1
    assert _end < len(_metrics_lines) and _metrics_lines[_end] == f"{_next_category}:\n", (
        f"legacy_metrics {_category} 后继类别异常："
        f"{_metrics_lines[_end] if _end < len(_metrics_lines) else 'EOF'}"
    )
    del _metrics_lines[_start:_end]
    print(f"补丁OK legacy_metrics 删除 {_category}")
_metrics.write_text("".join(_metrics_lines))

# 3.9 删文件：searchsuggestions 源码目录（5 个 kt，含 ui/）、其布局与
#     背景 drawable、对应单元测试目录
for _rel in [
    "app/src/main/java/org/mozilla/focus/searchsuggestions",
    "app/src/test/java/org/mozilla/focus/searchsuggestions",
]:
    _dir = FOCUS / _rel
    assert _dir.is_dir(), f"待删目录不存在：{_rel}"
    _shutil.rmtree(_dir)
    print(f"补丁OK 删除目录 {_rel}")
for _rel in [
    "app/src/main/res/layout/fragment_search_suggestions.xml",
    "app/src/main/res/drawable/background_search_suggestion_section.xml",
]:
    _file = FOCUS / _rel
    assert _file.is_file(), f"待删文件不存在：{_rel}"
    _file.unlink()
    print(f"补丁OK 删除文件 {_rel}")

# ---------------------------------------------------------------------------
# 4) 删首页 logo 字标 + 搜索框内右侧紫色狐狸（首页开扩展管理、
#    浏览页开跟踪保护面板）+ 浏览页删盾牌指示器
# ---------------------------------------------------------------------------

# 4.1 首页布局：删 logo 字标（wordmark2 本体保留，关于页/生物识别页还在用）
#     与已无装配方的 searchViewContainer
_home_layout = FOCUS / "app/src/main/res/layout/fragment_urlinput.xml"
patch(
    _home_layout,
    """
        <androidx.appcompat.widget.AppCompatImageView
            android:id="@+id/logo"
            android:layout_width="match_parent"
            android:layout_height="0dp"
            android:contentDescription="@string/app_name"
            android:focusable="false"
            android:paddingStart="24dp"
            android:paddingEnd="24dp"
            android:scaleType="centerInside"
            app:srcCompat="@drawable/wordmark2"
            app:layout_constraintEnd_toEndOf="parent"
            app:layout_constraintBottom_toBottomOf="parent"
            app:layout_constraintStart_toStartOf="parent"
            app:layout_constraintTop_toBottomOf="@id/topSites" />
""",
    "",
    "删除首页 logo 字标",
)
patch(
    _home_layout,
    """
    <FrameLayout
        android:id="@+id/searchViewContainer"
        android:layout_width="match_parent"
        android:layout_height="match_parent"
        android:layout_marginTop="@dimen/urlinput_height"
        android:visibility="gone" />
""",
    "",
    "删除 searchViewContainer 布局",
)

# 4.2 生成工具栏狐狸图标：不能直接用 R.mipmap.ic_launcher——自适应图标
#     固有尺寸 108dp 且带深色方形背景层，按钮按固有尺寸撑开就是真机上
#     巨大黑方块。改从官方前景矢量（透明底）生成 26dp drawable（阶段5
#     定版尺寸，直接改生成源头、不在 stage5 二次覆盖）：狐狸本体只占
#     108 画布中央约一半，group 以中心为轴放大 2.0 倍填满，视觉约
#     26dp，与首页 G 视觉一致（22dp 真机看着比 G 小很多）。edit end（编辑态）/ page action（显示态）都在搜索框内右侧。
_foreground = FOCUS / "app/src/main/res/drawable/ic_launcher_foreground.xml"
_fox = _foreground.read_text()
assert _fox.count('android:width="108dp"') == 1, "前景矢量宽度锚点异常"
assert _fox.count('android:height="108dp"') == 1, "前景矢量高度锚点异常"
assert "<group" not in _fox, "前景矢量出现 group，需重新核对放大方式"
_fox = _fox.replace('android:width="108dp"', 'android:width="26dp"')
_fox = _fox.replace('android:height="108dp"', 'android:height="26dp"')
_fox_head, _fox_sep, _fox_body = _fox.partition('android:viewportHeight="108">\n')
assert _fox_sep, "前景矢量 vector 开标签异常"
_fox = (
    _fox_head
    + _fox_sep
    + '  <group\n'
    + '      android:pivotX="54"\n'
    + '      android:pivotY="54"\n'
    + '      android:scaleX="2.0"\n'
    + '      android:scaleY="2.0">\n'
    + _fox_body.replace("</vector>", "  </group>\n</vector>")
)
_fox_out = FOCUS / "app/src/main/res/drawable/ella_fox_toolbar.xml"
_fox_out.write_text(_fox)
print("补丁OK 生成 ella_fox_toolbar 26dp 透明狐狸图标")

# 4.2b 显示态狐狸挂官方 page action：page_actions 容器右缘贴地址框
#     背景右缘、origin 右缘接容器左缘，按钮在框内右侧（browser action
#     容器在框外，上一版狐狸被挤到框外即因此）。上游槽位 48dp，
#     收窄到 40dp 后内边距 7dp、40-14=26，FIT_CENTER 不缩放实显
#     26dp，图标右缘距框右缘 7dp，与编辑态 edit end 槽（40dp、
#     内边距 7dp）完全一致，所有页面两态狐狸边距统一。容器高
#     48dp 不动，槽位在其中垂直居中，与 40dp 框高同心。只改
#     page_actions 这一处槽宽，navigation/browser actions 的
#     48dp 不动；扩展 page action 目前未接线，将来接线时同用
#     40dp 槽。
patch(
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml",
    """        android:id="@+id/mozac_browser_toolbar_page_actions"
        android:layout_width="wrap_content"
        android:layout_height="@dimen/mozac_browser_toolbar_button_height"
        android:layout_marginTop="4dp"
        android:scaleType="center"
        app:layout_constraintEnd_toEndOf="@+id/mozac_browser_toolbar_background"
        app:layout_constraintTop_toTopOf="parent"
        mozac:actionContainerItemSize="@dimen/mozac_browser_toolbar_button_container_item_size"
        tools:layout_width="@dimen/mozac_browser_toolbar_button_width" />""",
    """        android:id="@+id/mozac_browser_toolbar_page_actions"
        android:layout_width="wrap_content"
        android:layout_height="@dimen/mozac_browser_toolbar_button_height"
        android:layout_marginTop="4dp"
        android:scaleType="center"
        app:layout_constraintEnd_toEndOf="@+id/mozac_browser_toolbar_background"
        app:layout_constraintTop_toTopOf="parent"
        mozac:actionContainerItemSize="40dp"
        tools:layout_width="40dp" />""",
    "DisplayToolbar page action 槽宽 40dp",
)

# 4.3 InputToolbarIntegration（首页）：编辑态挂 edit end、显示态挂
#     page action，两处都是 40dp 槽、内边距 7dp，40-14=26 实显
#     26dp、右缘距框右缘 7dp，两态都在搜索框内右侧且边距一致。
#     两处容器不同，故两个 action 对象，不共用。另把显示态胶囊
#     goneEnd 边距 0 改 8dp：首页无 browser actions 时胶囊右缘
#     距屏右缘 8dp，与编辑态胶囊 layout_marginEnd 8dp 一致，
#     狐狸绝对位置两态不跳。
#     图标用上面生成的 26dp 透明狐狸，不加 tint。
_input_toolbar = kt("input/InputToolbarIntegration.kt")
patch(
    _input_toolbar,
    "import androidx.appcompat.widget.AppCompatEditText",
    "import androidx.appcompat.content.res.AppCompatResources\n"
    "import androidx.appcompat.widget.AppCompatEditText",
    "InputToolbarIntegration AppCompatResources import",
)
patch(
    _input_toolbar,
    "import mozilla.components.support.base.feature.LifecycleAwareFeature",
    "import mozilla.components.support.base.android.Padding\n"
    "import mozilla.components.support.base.feature.LifecycleAwareFeature",
    "InputToolbarIntegration Padding import",
)
patch(
    _input_toolbar,
    "import org.mozilla.focus.state.AppAction",
    "import org.mozilla.focus.state.AppAction\n"
    "import org.mozilla.focus.state.Screen",
    "InputToolbarIntegration Screen import",
)
patch(
    _input_toolbar,
    "        toolbar.edit.setUrlBackground(urlBackground)\n    }",
    """        toolbar.edit.setUrlBackground(urlBackground)

        // Ella：搜索框内右侧紫色狐狸按钮，点击打开扩展管理页。编辑态
        // 挂 edit end（40dp 槽内边距 7dp），显示态挂 page action
        // （同为 40dp 槽内边距 7dp），两态都实显 26dp、右边距一致。
        val ellaAddonsEditAction =
            BrowserToolbar.Button(
                imageDrawable =
                    AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_fox_toolbar)!!,
                contentDescription = fragment.resources.getString(R.string.ella_addons_title),
                weight = { 0 },
                padding = Padding(7, 7, 7, 7),
            ) {
                fragment.components?.appStore?.dispatch(
                    AppAction.OpenSettings(page = Screen.Settings.Page.Addons)
                )
            }
        val ellaAddonsPageAction =
            BrowserToolbar.Button(
                imageDrawable =
                    AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_fox_toolbar)!!,
                contentDescription = fragment.resources.getString(R.string.ella_addons_title),
                weight = { 0 },
                padding = Padding(7, 7, 7, 7),
            ) {
                fragment.components?.appStore?.dispatch(
                    AppAction.OpenSettings(page = Screen.Settings.Page.Addons)
                )
            }
        toolbar.addEditActionEnd(ellaAddonsEditAction)
        toolbar.addPageAction(ellaAddonsPageAction)
    }""",
    "InputToolbarIntegration 狐狸扩展按钮",
)

patch(
    _input_toolbar,
    "        toolbar.display.setUrlBackgroundMargins(DisplayMargins(8.dpToPx(toolbar.resources.displayMetrics), 0))",
    "        toolbar.display.setUrlBackgroundMargins(\n"
    "            DisplayMargins(\n"
    "                8.dpToPx(toolbar.resources.displayMetrics),\n"
    "                8.dpToPx(toolbar.resources.displayMetrics),\n"
    "            )\n"
    "        )",
    "InputToolbarIntegration DisplayMargins goneEnd 8dp",
)

# 4.4 BrowserToolbarIntegration（浏览页/display 态）：挂官方 page
#     action 回地址框内右侧（40dp 槽、内边距 7dp，40-14=26 实显
#     26dp，与首页两态及编辑态边距一致），标签计数与菜单仍是框外 browser
#     action 不动。仅非自定义标签页随 setBrowserActionButtons 装配，
#     stop 时同步 removePageAction 移除。浏览页狐狸点击打开自带增强
#     型跟踪保护面板（原盾牌点击的面板，见 4.5 删盾牌）；首页狐狸
#     点击仍是扩展管理页，浏览页扩展管理改由菜单/设置进入（阶段3
#     已有菜单扩展项与设置扩展行）。
_browser_toolbar = kt("browser/integration/BrowserToolbarIntegration.kt")
patch(
    _browser_toolbar,
    "import mozilla.components.support.base.feature.LifecycleAwareFeature",
    "import mozilla.components.support.base.android.Padding\n"
    "import mozilla.components.support.base.feature.LifecycleAwareFeature",
    "BrowserToolbarIntegration Padding import",
)
patch(
    _browser_toolbar,
    """    private val menuAction =
        MenuToolbarAction(""",
    """    private val ellaFoxAction =
        BrowserToolbar.Button(
            imageDrawable =
                AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_fox_toolbar)!!,
            contentDescription =
                toolbar.context.getString(R.string.enhanced_tracking_protection),
            weight = { 0 },
            padding = Padding(7, 7, 7, 7),
        ) {
            fragment.showTrackingProtectionPanel()
        }
    private val menuAction =
        MenuToolbarAction(""",
    "BrowserToolbarIntegration 狐狸跟踪保护按钮定义",
)
patch(
    _browser_toolbar,
    """    private fun setBrowserActionButtons() {
        toolbar.addBrowserAction(menuAction)""",
    """    private fun setBrowserActionButtons() {
        toolbar.addPageAction(ellaFoxAction)
        toolbar.addBrowserAction(menuAction)""",
    "BrowserToolbarIntegration 装配狐狸按钮",
)
patch(
    _browser_toolbar,
    """        toolbar.removeBrowserAction(tabsAction)
        toolbar.removeBrowserAction(menuAction)""",
    """        toolbar.removeBrowserAction(tabsAction)
        toolbar.removePageAction(ellaFoxAction)
        toolbar.removeBrowserAction(menuAction)""",
    "BrowserToolbarIntegration 移除狐狸按钮",
)
# 自定义标签页不走 setBrowserActionButtons，单独装配狐狸，免得删盾牌后
# 自定义标签页失去跟踪保护面板入口（stop 的 removePageAction 通用）。
patch(
    _browser_toolbar,
    """        } else {
            toolbar.addBrowserAction(menuAction)
        }
""",
    """        } else {
            toolbar.addPageAction(ellaFoxAction)
            toolbar.addBrowserAction(menuAction)
        }
""",
    "BrowserToolbarIntegration 自定义标签装配狐狸按钮",
)

# 4.5 浏览页删盾牌 + 左侧站点信息图标 + 简短域名：
#     跟踪保护指示器（盾牌）整链删干净含加载态，跟踪保护面板改
#     由框内紫色狐狸点击打开（4.4）。删：盾牌装配/图标/点击
#     监听/CFR 及其 scope/启停/遥测、SECURITY 观察者
#     （observerSecurityIndicatorChanges）及其 scope/启停、随之
#     无用的 import。加载态漏口：ToolbarPresenter 加载时写
#     trackingProtection 状态，TrackingProtectionIconView.
#     updateIcon 会自行 isVisible=true 无视 indicators，故
#     DisplayToolbar.setTrackingProtectionState 写完强制 GONE。
#     地址框左侧改 Brave 式站点信息图标（复用 SECURITY 槽，
#     不用盾形）：安全=锁、加载/未知/非 http(s)=信息图标、
#     确认不安全=警告三角，点击打开站点信息面板。新增
#     SiteInfo.UNKNOWN 态承接加载中/安全信息未知，presenter
#     只在加载完成且确认不安全时才报 INSECURE，不误报。
#     site_info 布局默认 gone 免首帧闪、首页不显示。地址框
#     显示态只显示简短域名（去 scheme/www./路径，见 4.6），
#     编辑态仍是全网址。跟踪保护功能与面板不动。
patch(
    _browser_toolbar,
    "import org.mozilla.focus.GleanMetrics.TrackingProtection\n",
    "",
    "删盾牌遥测 import",
)
patch(
    _browser_toolbar,
    "import org.mozilla.focus.ext.settings\n",
    "",
    "删盾牌 CFR 后无用的 settings import",
)
patch(
    _browser_toolbar,
    "import org.mozilla.focus.nimbus.FocusNimbus\n",
    "",
    "删盾牌 CFR 后无用的 FocusNimbus import",
)
patch(
    _browser_toolbar,
    "import android.graphics.Color\n",
    "import android.graphics.Color\nimport android.net.Uri\n",
    "BrowserToolbarIntegration Uri import",
)
patch(
    _browser_toolbar,
    "import mozilla.components.browser.toolbar.display.DisplayToolbar.Indicators\n",
    "",
    "删 SECURITY 观察者后无用的 Indicators import",
)
patch(
    _browser_toolbar,
    "import kotlinx.coroutines.flow.distinctUntilChangedBy\n",
    "",
    "删 SECURITY 观察者后无用的 distinctUntilChangedBy import",
)
patch(
    _browser_toolbar,
    "    @VisibleForTesting internal var securityIndicatorScope: CoroutineScope? = null\n\n",
    "",
    "删 SECURITY 观察者 scope",
)
patch(
    _browser_toolbar,
    "                    siteInfoIconInsecure = Color.TRANSPARENT,\n",
    "                    // Ella: site-info icons keep their vector fill color\n"
    "                    // (mozac_ui_icons_fill = primaryText); TRANSPARENT\n"
    "                    // clears the tint instead of painting over it.\n"
    "                    siteInfoIconSecure = Color.TRANSPARENT,\n"
    "                    siteInfoIconInsecure = Color.TRANSPARENT,\n"
    "                    siteInfoIconLocalPdf = Color.TRANSPARENT,\n",
    "站点信息图标不染色",
)
patch(
    _browser_toolbar,
    "    @VisibleForTesting internal var trackingProtectionCfrScope: CoroutineScope? = null\n\n",
    "",
    "删盾牌 CFR scope",
)
patch(
    _browser_toolbar,
    """            addTrackingProtectionIndicator()

            displayIndicatorSeparator = false

            setOnSiteInfoClickedListener {
                TrackingProtection.toolbarShieldClicked.add()
                fragment.showTrackingProtectionPanel()
            }
""",
    """            // Ella: no shield indicator in any state (including
            // loading). The left slot is a Brave-style site-info icon
            // (lock / information / warning triangle, never a shield)
            // opening the site-info card (connection / cookies);
            // the fox page action opens the tracking protection panel.
            addSecurityIndicator()
            displayIndicatorSeparator = false

            setOnSiteInfoClickedListener {
                fragment.showEllaSiteInfoPanel()
            }

            // Ella: display mode shows the short domain only (no
            // scheme, www. or path); editing still shows the full URL
            // (UrlInputFragment is fed the tab URL directly).
            urlFormatter = { url -> ellaShortDomain(url) }
""",
    "删盾牌装配改站点信息图标",
)
patch(
    _browser_toolbar,
    """            icons =
                icons.copy(
                    trackingProtectionTrackersBlocked =
                        AppCompatResources.getDrawable(
                            context,
                            iconsR.drawable.mozac_ic_shield_checkmark_24,
                        )!!,
                    trackingProtectionNothingBlocked =
                        AppCompatResources.getDrawable(
                            context,
                            iconsR.drawable.mozac_ic_shield_checkmark_24,
                        )!!,
                    trackingProtectionException =
                        AppCompatResources.getDrawable(
                            context,
                            iconsR.drawable.mozac_ic_shield_slash_24,
                        )!!,
                )
""",
    "",
    "删盾牌图标资源",
)
patch(
    _browser_toolbar,
    """        toolbar.display.setOnTrackingProtectionClickedListener {
            TrackingProtection.toolbarShieldClicked.add()
            fragment.showTrackingProtectionPanel()
        }

""",
    "",
    "删盾牌点击监听",
)
patch(
    _browser_toolbar,
    """        navigationButtonsIntegration?.start()
        observerSecurityIndicatorChanges()
""",
    """        navigationButtonsIntegration?.start()
""",
    "删 SECURITY 观察者启动",
)
patch(
    _browser_toolbar,
    "        stopObserverSecurityIndicatorChanges()\n",
    "",
    "删 SECURITY 观察者停止调用",
)
patch(
    _browser_toolbar,
    """        observeTrackingProtectionCfr()
    }
""",
    """    }
""",
    "删盾牌 CFR 启动",
)
patch(
    _browser_toolbar,
    """        stopObserverTrackingProtectionCfrChanges()
""",
    "",
    "删盾牌 CFR 停止调用",
)
patch(
    _browser_toolbar,
    """    @VisibleForTesting
    internal fun stopObserverTrackingProtectionCfrChanges() {
        trackingProtectionCfrScope?.cancel()
    }

""",
    "",
    "删盾牌 CFR 停止函数",
)
patch(
    _browser_toolbar,
    """    @VisibleForTesting
    internal fun observeTrackingProtectionCfr() {
        trackingProtectionCfrScope =
            fragment.components?.appStore?.flowScoped(dispatcher = coroutineDispatcher) { flow ->
                flow
                    .mapNotNull { state -> state.showTrackingProtectionCfrForTab }
                    .distinctUntilChanged()
                    .collect { showTrackingProtectionCfrForTab ->
                        if (showTrackingProtectionCfrForTab[store.state.selectedTabId] == true) {
                            CFRPopup(
                                    anchor =
                                        toolbar.findViewById(
                                            toolbarR.id.mozac_browser_toolbar_tracking_protection_indicator
                                        ),
                                    properties =
                                        CFRPopupProperties(
                                            popupWidth = 256.dp,
                                            popupAlignment = CFRPopup.PopupAlignment.INDICATOR_CENTERED_IN_ANCHOR,
                                            popupBodyColors =
                                                CFRPopupBackground.Colors(
                                                    listOf(
                                                        ContextCompat.getColor(
                                                            fragment.requireContext(),
                                                            R.color.cfr_pop_up_shape_end_color,
                                                        ),
                                                        ContextCompat.getColor(
                                                            fragment.requireContext(),
                                                            R.color.cfr_pop_up_shape_start_color,
                                                        ),
                                                    )
                                                ),
                                            dismissButtonColor =
                                                ContextCompat.getColor(
                                                    fragment.requireContext(),
                                                    cardViewR.color.cardview_light_background,
                                                ),
                                            popupVerticalOffset = 0.dp,
                                        ),
                                    onDismiss = { onDismissTrackingProtectionCfr() },
                                    text = {
                                        Text(
                                            style = focusTypography.cfrTextStyle,
                                            text = fragment.getString(R.string.cfr_for_toolbar_shield_icon2),
                                            color = colorResource(R.color.cfr_text_color),
                                        )
                                    },
                                )
                                .apply {
                                    show()
                                }
                        }
                    }
            }
    }

    private fun onDismissTrackingProtectionCfr() {
        store.state.selectedTabId?.let {
            fragment.components?.appStore?.dispatch(AppAction.ShowTrackingProtectionCfrChange(mapOf(it to false)))
        }
        fragment.requireContext().settings.shouldShowCfrForTrackingProtection = false
        FocusNimbus.features.onboarding.recordExposure()
        fragment.components?.appStore?.dispatch(AppAction.ShowEraseTabsCfrChange(true))
    }

""",
    "",
    "删盾牌 CFR 函数",
)
patch(
    _browser_toolbar,
    """    @VisibleForTesting
    internal fun observerSecurityIndicatorChanges() {
        securityIndicatorScope =
            store.flowScoped(dispatcher = coroutineDispatcher) { flow ->
                flow
                    .mapNotNull { state -> state.findCustomTabOrSelectedTab(customTabId) }
                    .distinctUntilChangedBy { tab -> tab.content.securityInfo }
                    .collect {
                        val secure = it.content.securityInfo.isSecure
                        val url = it.content.url.trim()
                        when {
                            secure && Indicators.SECURITY in toolbar.display.indicators -> {
                                addTrackingProtectionIndicator()
                            }

                            secure || Indicators.SECURITY in toolbar.display.indicators || url.startsWith("about:") -> {
                                // do nothing
                            }

                            else -> {
                                addSecurityIndicator()
                            }
                        }
                    }
            }
    }

""",
    "",
    "删 SECURITY 观察者函数",
)
patch(
    _browser_toolbar,
    """    @VisibleForTesting
    internal fun stopObserverSecurityIndicatorChanges() {
        securityIndicatorScope?.cancel()
    }

    @VisibleForTesting
    internal fun addSecurityIndicator() {
        toolbar.display.indicators = listOf(Indicators.SECURITY)
    }

    @VisibleForTesting
    internal fun addTrackingProtectionIndicator() {
        toolbar.display.indicators = listOf(Indicators.TRACKING_PROTECTION)
    }
""",
    "",
    "删 SECURITY/盾牌指示器函数",
)

# 加载态漏口 (a)：presenter 写 trackingProtection 状态时
# TrackingProtectionIconView 会自行置 visible，写完强制 GONE。
patch(
    TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/DisplayToolbar.kt",
    """    internal fun setTrackingProtectionState(state: Toolbar.SiteTrackingProtection) {
        views.trackingProtectionIndicator.siteTrackingProtection = state
        updateSeparatorVisibility()
    }""",
    """    internal fun setTrackingProtectionState(state: Toolbar.SiteTrackingProtection) {
        views.trackingProtectionIndicator.siteTrackingProtection = state
        // Ella: no shield indicator in any state, including loading.
        // TrackingProtectionIconView.updateIcon sets itself visible when
        // the state is written, ignoring indicators, so force it gone.
        views.trackingProtectionIndicator.visibility = View.GONE
        updateSeparatorVisibility()
    }""",
    "DisplayToolbar 盾牌状态强制 GONE",
)

# 加载态漏口 (b)：site_info 布局默认 visible 改 gone，免首帧闪锁。
patch(
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml",
    """    <mozilla.components.browser.toolbar.display.SiteInfoIconView
        android:id="@+id/mozac_browser_toolbar_site_info_indicator"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:contentDescription="@string/mozac_browser_toolbar_content_description_site_info"
        android:scaleType="center"
        app:layout_constraintStart_toEndOf="@+id/mozac_browser_toolbar_separator\"""",
    """    <mozilla.components.browser.toolbar.display.SiteInfoIconView
        android:id="@+id/mozac_browser_toolbar_site_info_indicator"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:contentDescription="@string/mozac_browser_toolbar_content_description_site_info"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toEndOf="@+id/mozac_browser_toolbar_separator\"""",
    "site_info 布局默认 gone",
)
# 4.6 站点信息 UNKNOWN 态 + 非盾形选择器 + 简短域名函数。
#     UNKNOWN 承接加载中/安全信息未知/非 http(s)，显示信息图标，
#     不误报不安全；确认不安全（加载完成 + Insecure）才警告三角。
patch(
    _browser_toolbar,
    """    // Use the same background for display/edit modes.
    private fun setUrlBackground() {""",
    """    // Ella: registrable domain only for display mode, e.g.
    // https://jing.matrix-transformation.dev/a -> matrix-transformation.dev
    // and https://www.example.co.uk/a -> example.co.uk. Common public
    // suffixes (co.uk, com.cn, github.io, ...) keep one extra label;
    // IPs, localhost and non-http(s) URLs pass through unchanged.
    private fun ellaShortDomain(url: CharSequence): CharSequence {
        val uri = Uri.parse(url.toString())
        if (uri.scheme != "http" && uri.scheme != "https") {
            return url
        }
        val host = uri.host?.lowercase() ?: return url
        val labels = host.split(".").filter { it.isNotEmpty() }
        if (labels.size <= 2 || labels.all { it.all(Char::isDigit) }) {
            return if (uri.port != -1) "$host:${uri.port}" else host
        }
        val multiSuffixes =
            setOf(
                "ac.uk", "co.uk", "gov.uk", "org.uk", "com.cn", "net.cn",
                "org.cn", "gov.cn", "edu.cn", "com.hk", "com.tw", "com.au",
                "net.au", "org.au", "co.jp", "co.kr", "com.br", "com.mx",
                "github.io", "gitlab.io", "pages.dev", "vercel.app",
                "netlify.app", "blogspot.com", "wordpress.com",
            )
        val suffixLabels =
            if (labels.takeLast(2).joinToString(".") in multiSuffixes) 3 else 2
        val domain = labels.takeLast(suffixLabels).joinToString(".")
        return if (uri.port != -1) "$domain:${uri.port}" else domain
    }

    // Use the same background for display/edit modes.
    private fun setUrlBackground() {""",
    "ellaShortDomain 简短域名",
)
patch(
    CONCEPT_TOOLBAR / "src/main/java/mozilla/components/concept/toolbar/Toolbar.kt",
    """    enum class SiteInfo {
        INSECURE,
        SECURE,
        LOCAL_PDF,
    }""",
    """    enum class SiteInfo {
        INSECURE,
        SECURE,
        LOCAL_PDF,

        // Ella: security not known yet (e.g. still loading); shown as a
        // neutral information icon, never as insecure.
        UNKNOWN,
    }""",
    "SiteInfo.UNKNOWN",
)
_display_toolbar_kt = (
    TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/DisplayToolbar.kt"
)
patch(
    _display_toolbar_kt,
    "    internal var siteInfo: Toolbar.SiteInfo = Toolbar.SiteInfo.INSECURE",
    "    internal var siteInfo: Toolbar.SiteInfo = Toolbar.SiteInfo.UNKNOWN",
    "DisplayToolbar siteInfo 默认 UNKNOWN",
)
patch(
    _display_toolbar_kt,
    """                Toolbar.SiteInfo.INSECURE -> colors.siteInfoIconInsecure
                Toolbar.SiteInfo.SECURE -> colors.siteInfoIconSecure
                Toolbar.SiteInfo.LOCAL_PDF -> colors.siteInfoIconLocalPdf""",
    """                Toolbar.SiteInfo.INSECURE -> colors.siteInfoIconInsecure
                Toolbar.SiteInfo.SECURE -> colors.siteInfoIconSecure
                Toolbar.SiteInfo.LOCAL_PDF -> colors.siteInfoIconLocalPdf
                Toolbar.SiteInfo.UNKNOWN -> colors.siteInfoIconInsecure""",
    "DisplayToolbar UNKNOWN 图标色",
)
_site_info_view = (
    TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/SiteInfoIconView.kt"
)
patch(
    _site_info_view,
    "    var siteInfo: SiteInfo? = SiteInfo.INSECURE",
    "    var siteInfo: SiteInfo? = SiteInfo.UNKNOWN",
    "SiteInfoIconView 默认 UNKNOWN",
)
patch(
    _site_info_view,
    """            SiteInfo.INSECURE,
            null -> super.onCreateDrawableState(extraSpace)
            SiteInfo.SECURE -> {""",
    """            SiteInfo.INSECURE,
            null -> super.onCreateDrawableState(extraSpace)
            SiteInfo.UNKNOWN -> {
                val drawableState = super.onCreateDrawableState(extraSpace + 1)
                View.mergeDrawableStates(drawableState, intArrayOf(R.attr.state_site_unknown))
                drawableState
            }
            SiteInfo.SECURE -> {""",
    "SiteInfoIconView UNKNOWN 状态",
)
patch(
    TOOLBAR / "src/main/res/values/attrs_browser_toolbar.xml",
    """  <declare-styleable name="BrowserToolbarSiteSecurityState">
    <attr name="state_site_secure" format="boolean"/>
  </declare-styleable>""",
    """  <declare-styleable name="BrowserToolbarSiteSecurityState">
    <attr name="state_site_secure" format="boolean"/>
    <attr name="state_site_unknown" format="boolean"/>
  </declare-styleable>""",
    "state_site_unknown attr",
)
# 选择器换非盾形：安全=锁、未知=信息、本地 PDF=页面、默认（确认
# 不安全）=警告三角。上游 secure/insecure 都是盾形，必须整表换。
_site_info_selector = TOOLBAR / "src/main/res/drawable/mozac_ic_site_info.xml"
assert "mozac_ic_shield" in _site_info_selector.read_text(), (
    "mozac_ic_site_info 上游形态已变，需重新核对"
)
# 地址栏左侧是调节滑杆（tune）图标，上游图标库没有，自绘矢量：
# 细线描边两条横线各带一个空心圆钮（上钮偏左、下钮偏右），
# 线宽 1.7、图形内收，与参考浏览器地址栏滑杆一致；旧版填充粗线
# 圆钮太小、整图偏大偏粗，真机反馈未还原。
(TOOLBAR / "src/main/res/drawable/ella_ic_tune_24.xml").write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24"
    android:tint="?attr/colorControlNormal">
    <path
        android:fillColor="@android:color/transparent"
        android:strokeColor="@android:color/white"
        android:strokeWidth="1.7"
        android:strokeLineCap="round"
        android:pathData="M9.6,8H20M4,16h10.4" />
    <path
        android:fillColor="@android:color/transparent"
        android:strokeColor="@android:color/white"
        android:strokeWidth="1.7"
        android:pathData="M6.8,5.2a2.8,2.8 0,1 0,0 5.6a2.8,2.8 0,1 0,0 -5.6zM17.2,13.2a2.8,2.8 0,1 0,0 5.6a2.8,2.8 0,1 0,0 -5.6z" />
</vector>
"""
)
_site_info_selector.write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<!-- Ella site-info icons (Brave-style, never a shield or lock):
     secure/unknown = tune sliders, local PDF = page, insecure =
     warning triangle. Written by ella-stage4.py. -->
<selector xmlns:android="http://schemas.android.com/apk/res/android" xmlns:ac="http://schemas.android.com/apk/res-auto">
    <item
        android:drawable="@drawable/ella_ic_tune_24"
        ac:state_site_secure="true" />
    <item
        android:drawable="@drawable/ella_ic_tune_24"
        ac:state_site_unknown="true" />
    <item
        android:drawable="@drawable/mozac_ic_page_portrait_24"
        ac:state_local_pdf="true" />
    <item
        android:drawable="@drawable/mozac_ic_warning_24" />
</selector>
"""
)
print("补丁OK 站点信息选择器 Brave滑杆/警告三角（非盾非锁）")
# presenter：加载中/未知/非 http(s) 报 UNKNOWN（信息图标），加载
# 完成且确认不安全才 INSECURE（警告三角），安全报 SECURE（锁）。
_presenter = FEATURE_TOOLBAR / "src/main/java/mozilla/components/feature/toolbar/ToolbarPresenter.kt"
patch(
    _presenter,
    "import mozilla.components.browser.state.selector.findCustomTabOrSelectedTab",
    "import mozilla.components.browser.state.selector.findCustomTabOrSelectedTab\n"
    "import mozilla.components.browser.state.state.SecurityInfo",
    "ToolbarPresenter SecurityInfo import",
)
patch(
    _presenter,
    """            toolbar.siteInfo =
                if (tab.content.url.isContentUrl()) {
                    Toolbar.SiteInfo.LOCAL_PDF
                } else if (tab.content.securityInfo.isSecure) {
                    Toolbar.SiteInfo.SECURE
                } else {
                    Toolbar.SiteInfo.INSECURE
                }""",
    """            // Ella: while loading or before security details are known,
            // report UNKNOWN (neutral information icon) instead of
            // INSECURE, so a secure site never flashes a warning.
            toolbar.siteInfo =
                if (tab.content.url.isContentUrl()) {
                    Toolbar.SiteInfo.LOCAL_PDF
                } else if (tab.content.securityInfo.isSecure) {
                    Toolbar.SiteInfo.SECURE
                } else if (
                    tab.content.loading ||
                        tab.content.securityInfo is SecurityInfo.Unknown ||
                        !(tab.content.url.startsWith("http://") ||
                            tab.content.url.startsWith("https://"))
                ) {
                    Toolbar.SiteInfo.UNKNOWN
                } else {
                    Toolbar.SiteInfo.INSECURE
                }""",
    "ToolbarPresenter 加载不误报不安全",
)
patch(
    _presenter,
    "        toolbar.siteInfo = Toolbar.SiteInfo.INSECURE",
    "        toolbar.siteInfo = Toolbar.SiteInfo.UNKNOWN",
    "ToolbarPresenter clear UNKNOWN",
)

# 跟踪保护面板盾牌换紫狐狸：开关行图标与布局默认图标都换
# ella_fox_toolbar（本阶段已生成），关状态也不再用盾斜杠。
patch(
    kt("settings/privacy/TrackingProtectionPanel.kt"),
    """            updateIcon(
                icon =
                    if (siteInfo.isTrackingProtectionOn) {
                        iconsR.drawable.mozac_ic_shield_24
                    } else {
                        iconsR.drawable.mozac_ic_shield_slash_24
                    },""",
    """            updateIcon(
                icon = R.drawable.ella_fox_toolbar,""",
    "跟踪保护面板盾牌换紫狐狸",
)
patch(
    FOCUS / "app/src/main/res/layout/dialog_tracking_protection_sheet.xml",
    'app:switchIcon="@drawable/mozac_ic_shield_24"',
    'app:switchIcon="@drawable/ella_fox_toolbar"',
    "跟踪保护面板布局盾牌换紫狐狸",
)
assert "mozac_ic_shield" not in kt(
    "settings/privacy/TrackingProtectionPanel.kt"
).read_text(), "跟踪保护面板仍有盾牌"
print("补丁OK 跟踪保护面板紫狐狸断言通过")

_browser_shield_text = _browser_toolbar.read_text()
for _token in [
    "mozac_ic_shield",
    "TRACKING_PROTECTION",
    "addTrackingProtectionIndicator",
    "setOnTrackingProtectionClickedListener",
    "observeTrackingProtectionCfr",
    "trackingProtectionCfrScope",
    "toolbarShieldClicked",
    "trackingProtectionTrackersBlocked",
    "trackingProtectionNothingBlocked",
    "trackingProtectionException",
    "cfr_for_toolbar_shield",
    "observerSecurityIndicatorChanges",
    "securityIndicatorScope",
    "stopObserverSecurityIndicatorChanges",
    "Indicators",
]:
    assert _token not in _browser_shield_text, f"盾牌残留：{_token}"
assert "fragment.showTrackingProtectionPanel()" in _browser_shield_text, "狐狸未接跟踪保护面板"
assert "addSecurityIndicator()" in _browser_shield_text, "站点信息指示器未装配"
assert "setOnSiteInfoClickedListener" in _browser_shield_text, "站点信息点击未接线"
assert "urlFormatter = { url -> ellaShortDomain(url) }" in _browser_shield_text, (
    "简短域名 formatter 未接线"
)
assert "matrix-transformation" in _browser_shield_text, "简短域名未收敛到可注册域"
_selector_text = (TOOLBAR / "src/main/res/drawable/mozac_ic_site_info.xml").read_text()
for _icon in ["ella_ic_tune_24", "mozac_ic_warning_24"]:
    assert _icon in _selector_text, f"站点信息图标缺失：{_icon}"
assert "mozac_ic_shield" not in _selector_text, "站点信息选择器仍有盾形"
assert "SiteInfo.UNKNOWN" in _presenter.read_text(), "presenter UNKNOWN 未接线"
_display_shield_text = (
    TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/DisplayToolbar.kt"
).read_text()
assert (
    "views.trackingProtectionIndicator.visibility = View.GONE" in _display_shield_text
), "DisplayToolbar 盾牌未强制 GONE（加载态会漏）"
_layout_shield_text = (
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml"
).read_text()
_site_info_block = _layout_shield_text.split(
    "mozac_browser_toolbar_site_info_indicator", 1
)[1].split("/>", 1)[0]
assert 'android:visibility="gone"' in _site_info_block, "site_info 布局默认不是 gone"
print("补丁OK 浏览页盾牌删除/站点信息/简短域名断言通过（含加载态）")

# ---------------------------------------------------------------------------
# 收尾断言：main 源码与 legacy_metrics 内搜索建议零残留
# ---------------------------------------------------------------------------
_residue_tokens = [
    "searchsuggestions",
    "SearchSuggestions",
    "ShowSearchSuggestions",
    "show_search_suggestions",
    "search_suggestions",
    "enable_search_suggestion",
    "no_suggestions_message",
    "dismiss_no_suggestions",
    "searchSuggestionPrompt",
    "SEARCH_SUGGESTIONS",
    "shouldShowSearchSuggestions",
    "userHasToggledSearchSuggestions",
    "userHasDismissedNoSuggestionsMessage",
    "fragment_search_suggestions",
    "background_search_suggestion",
    "searchViewContainer",
]
_residue = []
for _path in sorted((FOCUS / "app/src/main").rglob("*")):
    if not _path.is_file():
        continue
    try:
        _content = _path.read_text()
    except (UnicodeDecodeError, ValueError):
        continue
    for _token in _residue_tokens:
        if _token in _content:
            _residue.append(f"{_path.relative_to(FOCUS)}: {_token}")
_metrics_text = _metrics.read_text()
for _token in ["show_search_suggestions", "search_suggestions"]:
    if _token in _metrics_text:
        _residue.append(f"app/legacy_metrics.yaml: {_token}")
assert not _residue, "搜索建议残留：\n" + "\n".join(_residue)
print("补丁OK 阶段4B 搜索建议零残留断言通过")

# ===== 阶段4片段 C =====
# 阶段4子任务C：遥测 P0+P1 关闭（片段，沿用 stage3 的 patch()/kt()/FOCUS/ROOT 约定，
# 在上游稀疏取片根目录运行，锚点唯一断言由 patch() 保证）

# C1. daily usage ping 默认关：Settings 默认值写死 false，不再跟随旧 telemetry 偏好；
#     GleanMetricsService import 在 Settings.kt 仅此一处使用，一并删。
patch(
    kt("utils/Settings.kt"),
    "            default = GleanMetricsService.shouldTelemetryBeEnabledByDefault(context),",
    "            default = false, // Ella：daily usage ping 默认关",
    "daily usage ping 默认关",
)
patch(
    kt("utils/Settings.kt"),
    "import org.mozilla.focus.telemetry.GleanMetricsService\n",
    "",
    "Settings 删 GleanMetricsService import",
)

# C2. 停指标/FactsProcessor/daily usage start：initializeTelemetry 改空转。
#     metrics.initialize 不再调用 => Glean 不初始化、ActivationPing/collectPrefMetrics
#     不跑、usageReportingMetricsService 不 start。保留 open 方法签名供子类/测试。
app = kt("FocusApplication.kt")
patch(
    app,
    """    protected open fun initializeTelemetry() {
        components.metrics.initialize(this)
        FactsProcessor.initialize()
        if (components.settings.isDailyUsagePingEnabled) {
            components.usageReportingMetricsService.start()
        }
    }""",
    """    protected open fun initializeTelemetry() {
        // Ella：遥测全关。不初始化 Glean 指标、不注册 FactsProcessor、
        // 不 start daily usage ping，故 ActivationPing 亦永不发送。
    }""",
    "initializeTelemetry 空转",
)
patch(
    app,
    "import org.mozilla.focus.telemetry.FactsProcessor\n",
    "",
    "FocusApplication 删 FactsProcessor import",
)

# C3. ActivationPing 双保险：即便将来有人重新接上 metrics.initialize，
#     也不构造/发送 activation ping（字段与调用点一并删，避免未用警告）。
glean_metrics = kt("telemetry/GleanMetricsService.kt")
patch(
    glean_metrics,
    "    private val activationPing = ActivationPing(context, serviceScope, ioDispatcher)\n",
    "",
    "删 ActivationPing 字段",
)
patch(
    glean_metrics,
    "                activationPing.checkAndSend()\n",
    "",
    "删 ActivationPing 发送",
)

# C4. 删隐私设置里的 daily usage 开关行（该分类下只有这一行，整类一并删，
#     不留空分类）；开关控件类本身保留编译，但 onClick 只 stop、永不 start。
patch(
    FOCUS / "app/src/main/res/xml/privacy_security_settings.xml",
    """
    <androidx.preference.PreferenceCategory
        android:layout="@layout/preference_section_header_layout"
        android:title="@string/preference_category_data_choices">

        <org.mozilla.focus.widget.DailyUsageReportingSwitchPreference
            android:layout="@layout/focus_preference"
            android:key="@string/pref_key_daily_usage_ping"
            android:summary="@string/preference_daily_usage_ping_description"
            android:title="@string/preference_daily_usage_ping_title" />

    </androidx.preference.PreferenceCategory>
""",
    "",
    "删隐私页 daily usage 开关行",
)
patch(
    kt("widget/DailyUsageReportingSwitchPreference.kt"),
    """        if (isChecked) {
            context.components.usageReportingMetricsService.start()
        } else {
            context.components.usageReportingMetricsService.stop()
        }""",
    """        // Ella：daily usage ping 永不 start，只确保停掉。
        context.components.usageReportingMetricsService.stop()""",
    "daily usage 开关永不 start",
)

# C5. 停 TelemetryMiddleware：从 BrowserStore middleware 列表与 import 中删。
components = kt("Components.kt")
patch(
    components,
    "                        TelemetryMiddleware(),\n",
    "",
    "删 TelemetryMiddleware 装配",
)
patch(
    components,
    "import org.mozilla.focus.telemetry.TelemetryMiddleware\n",
    "",
    "删 TelemetryMiddleware import",
)

# C6. Nimbus 不连服务器：serverSettings 写死 null（createNimbus 不再收
#     RemoteSettingsService，调用方传参同步删），finishNimbusInitialization
#     不再 fetchExperiments（连带首跑 observer 一并删，函数保留空转）。
nimbus_setup = kt("experiments/NimbusSetup.kt")
patch(
    nimbus_setup,
    "fun createNimbus(context: Context, urlString: String?, remoteSettingsService: RemoteSettingsService?): NimbusApi {",
    "fun createNimbus(context: Context, urlString: String?): NimbusApi {",
    "createNimbus 删 RemoteSettingsService 参数",
)
patch(
    nimbus_setup,
    """    val serverSettings: NimbusServerSettings? = remoteSettingsService?.let { service ->
        NimbusServerSettings(
            rsService = service,
            collectionName =
                if (context.settings.shouldUseNimbusPreview) {
                    "nimbus-preview"
                } else {
                    "nimbus-mobile-experiments"
                },
        )
    }""",
    """    // Ella：不连 Nimbus 服务器，只用内置 initial_experiments。
    val serverSettings: NimbusServerSettings? = null""",
    "Nimbus serverSettings null",
)
patch(
    nimbus_setup,
    """internal fun finishNimbusInitialization(experiments: NimbusApi) = experiments.run {
    // We fetch experiments in all cases,
    if (context.settings.isFirstRun) {
        // … however on first run, we immediately apply pending experiments.
        // We also want to measure how long this will take, with Glean.
        register(
            object : NimbusInterface.Observer {
                override fun onExperimentsFetched() {
                    applyPendingExperiments()
                    // Remove lingering observer when we're done fetching experiments on startup.
                    unregister(this)
                }
            }
        )
    }
    fetchExperiments()
}""",
    """internal fun finishNimbusInitialization(experiments: NimbusApi) {
    // Ella：不 fetch 实验配置，Nimbus 只用内置默认值。
}""",
    "Nimbus 删 fetch",
)
patch(
    nimbus_setup,
    "import mozilla.appservices.remotesettings.RemoteSettingsService\n",
    "",
    "NimbusSetup 删 RemoteSettingsService import",
)
patch(
    nimbus_setup,
    "import org.mozilla.experiments.nimbus.NimbusInterface\n",
    "",
    "NimbusSetup 删 NimbusInterface import",
)
patch(
    components,
    "        createNimbus(context, BuildConfig.NIMBUS_ENDPOINT, remoteSettingsService.remoteSettingsService)",
    "        createNimbus(context, BuildConfig.NIMBUS_ENDPOINT)",
    "createNimbus 调用方删参",
)

# C7. Remote Settings 不再注册周期同步：启动处删 registerForSync；
#     隐藏设置里切远程搜索配置也只注销、不注册（本地集合仍可读）。
patch(
    app,
    "        components.remoteSettingsSyncScheduler.registerForSync()\n",
    "",
    "启动删 Remote Settings registerForSync",
)
patch(
    kt("settings/advanced/SecretSettingsFragment.kt"),
    """                        if (newValue as? Boolean == true) {
                            context.components.remoteSettingsSyncScheduler.registerForSync()
                        } else {
                            context.components.remoteSettingsSyncScheduler.unregisterForSync()
                        }""",
    """                        // Ella：Remote Settings 永不注册同步。
                        context.components.remoteSettingsSyncScheduler.unregisterForSync()""",
    "隐藏设置删 registerForSync",
)

# C8. AppServices 不挂 crashReporting（Config.crashReporting 可空，
#     上游 init 对 null 跳过 initializeRustErrors，Rust 错误不上报）。
patch(
    app,
    "        AppServicesInitializer.init(AppServiceConfig(components.crashReporter))",
    "        AppServicesInitializer.init(AppServiceConfig(crashReporting = null))",
    "AppServices crashReporting null",
)

# C9. 崩溃只留本地桩：删 Sentry 构造、Socorro、GleanCrashReporterService，
#     services/telemetryServices 都只挂 EllaLocalCrashService（report 全返回
#     null、record 空转，零上传）。CrashReporter 构造要求 services 与
#     telemetryServices 至少一个非空（require 断言），本地桩正好满足，
#     crashReporter 本身保持非空，现有调用方（install/submitCaughtException 等）
#     全部照常工作。shouldPrompt 改 NEVER：桩不上传，不弹「发送崩溃报告」误导用户。
patch(
    components,
    """import mozilla.components.lib.crash.sentry.SentryService
import mozilla.components.lib.crash.service.CrashReporterService
import mozilla.components.lib.crash.service.GleanCrashReporterService
import mozilla.components.lib.crash.service.MozillaSocorroService""",
    """import mozilla.components.concept.base.crash.Breadcrumb
import mozilla.components.lib.crash.Crash
import mozilla.components.lib.crash.service.CrashReporterService
import mozilla.components.lib.crash.service.CrashTelemetryService""",
    "Components 崩溃 import 换本地桩",
)
patch(
    components,
    "import java.util.Locale\n",
    "",
    "Components 删 Locale import",
)
patch(
    components,
    "import mozilla.components.support.locale.LocaleManager\n",
    "",
    "Components 删 LocaleManager import",
)
patch(
    components,
    """    val services = mutableListOf<CrashReporterService>()

    if (BuildConfig.SENTRY_TOKEN.isNotEmpty()) {
        val sentryService =
            SentryService(
                context,
                BuildConfig.SENTRY_TOKEN,
                tags =
                    mapOf(
                        "build_flavor" to BuildConfig.FLAVOR,
                        "build_type" to BuildConfig.BUILD_TYPE,
                        "locale_lang_tag" to getLocaleTag(context),
                    ),
                environment = BuildConfig.BUILD_TYPE,
                sendEventForNativeCrashes = false, // Do not send native crashes to Sentry
                sendCaughtExceptions = false, // Do not send diagnostic logs
            )

        services.add(sentryService)
    }

    val socorroService =
        MozillaSocorroService(
            context,
            appName = "Focus",
            version = org.mozilla.geckoview.BuildConfig.MOZ_APP_VERSION,
            buildId = org.mozilla.geckoview.BuildConfig.MOZ_APP_BUILDID,
            vendor = org.mozilla.geckoview.BuildConfig.MOZ_APP_VENDOR,
            releaseChannel = org.mozilla.geckoview.BuildConfig.MOZ_UPDATE_CHANNEL,
        )
    services.add(socorroService)
""",
    """    // Ella：只挂本地桩，不构造 Sentry/Socorro，崩溃零上传。
    val services = listOf<CrashReporterService>(EllaLocalCrashService)
""",
    "删 Sentry/Socorro 构造",
)
patch(
    components,
    """        telemetryServices =
            listOf(
                GleanCrashReporterService(
                    context,
                    appChannel = org.mozilla.geckoview.BuildConfig.MOZ_UPDATE_CHANNEL,
                    appVersion = org.mozilla.geckoview.BuildConfig.MOZ_APP_VERSION,
                    appBuildId = org.mozilla.geckoview.BuildConfig.MOZ_APP_BUILDID,
                    // There's no need to call `CrashReporter.setTelemetryEnabled`: there's no path for the telemetry
                    // setting to change (it is always false).
                    isUploadEnabled = GleanMetricsService.isTelemetryEnabled(context),
                )
            ),""",
    """        telemetryServices = listOf(EllaLocalCrashService),""",
    "GleanCrashReporter 换本地桩",
)
patch(
    components,
    "        shouldPrompt = CrashReporter.Prompt.ALWAYS,",
    "        shouldPrompt = CrashReporter.Prompt.NEVER, // Ella：本地桩不上传，不弹发送确认",
    "崩溃不弹发送确认",
)
# getLocaleTag 仅 Sentry tags 在用，删函数原地放本地桩定义。
patch(
    components,
    """private fun getLocaleTag(context: Context): String {
    val currentLocale = LocaleManager.getCurrentLocale(context)
    return if (currentLocale != null) {
        currentLocale.toLanguageTag()
    } else {
        Locale.getDefault().toLanguageTag()
    }
}""",
    """/**
 * Ella 本地崩溃桩：实现 [CrashReporterService] 与 [CrashTelemetryService]，
 * 所有 report 返回 null、record 空转，崩溃只留本地、零上传。它的存在同时满足
 * [CrashReporter]「services 与 telemetryServices 至少一个非空」的构造断言。
 */
private object EllaLocalCrashService : CrashReporterService, CrashTelemetryService {
    override val id: String = "ella-local"
    override val name: String = "Ella (local only)"

    override fun createCrashReportUrl(identifier: String): String? = null

    override fun report(crash: Crash.UncaughtExceptionCrash): String? = null

    override fun report(crash: Crash.NativeCodeCrash): String? = null

    override fun report(throwable: Throwable, breadcrumbs: ArrayList<Breadcrumb>): String? = null

    override fun setTelemetryEnabled(enabled: Boolean) = Unit

    override fun record(crash: Crash.UncaughtExceptionCrash) = Unit

    override fun record(crash: Crash.NativeCodeCrash) = Unit

    override fun record(throwable: Throwable) = Unit
}""",
    "本地崩溃桩定义",
)

# C10. 删 Sentry 依赖（lib-crash-sentry 组件 + sentry 库本体）。
#      build.gradle 里 SENTRY_TOKEN 的 buildConfigField 保留无害，不动。
patch(
    FOCUS / "app/build.gradle",
    "    implementation project(':components:lib-crash-sentry')\n",
    "",
    "删 lib-crash-sentry 依赖",
)
patch(
    FOCUS / "app/build.gradle",
    "    implementation libs.sentry\n",
    "",
    "删 libs.sentry 依赖",
)

print("阶段4子任务C补丁全部应用完成")

# ---------------------------------------------------------------------------
# 收尾修复（构建 #25）：MainActivity / SettingsFragment 里
# SettingsPrivacyNoticeSection、TelemetryUtils 未解析引用残留清理。
# 这两个符号在锁定上游 162.0.2 源码中不存在（git grep 零命中），
# 属删遥测/隐私区块后残留的 import 与调用行；逐行删除含符号的行
# （import 与单行调用），删后断言两文件零残留。R 导入校正为
# namespace 对应的 org.mozilla.focus.R（applicationId 改
# com.ella.focus 不影响 R 所在包）。
# ---------------------------------------------------------------------------
for _rel in ["activity/MainActivity.kt", "settings/SettingsFragment.kt"]:
    _path = kt(_rel)
    _lines = _path.read_text().splitlines(keepends=True)
    _kept = [
        line for line in _lines
        if "SettingsPrivacyNoticeSection" not in line
        and "TelemetryUtils" not in line
    ]
    _text = "".join(_kept)
    _text = _text.replace(
        "import com.ella.focus.R\n", "import org.mozilla.focus.R\n"
    )
    assert "SettingsPrivacyNoticeSection" not in _text, f"{_rel} 残留 SettingsPrivacyNoticeSection"
    assert "TelemetryUtils" not in _text, f"{_rel} 残留 TelemetryUtils"
    if "R." in _text:
        assert "import org.mozilla.focus.R\n" in _text, f"{_rel} 缺 R 导入"
    _path.write_text(_text)
    print(f"补丁OK 收尾清理 {_rel}（删 {len(_lines) - len(_kept)} 行残留引用）")
