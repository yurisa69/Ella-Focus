#!/usr/bin/env python3
"""Ella 阶段14：软件层遥测删除。

删除 Focus 应用层的 Glean 使用统计、每日使用报告、标签统计、Nimbus 实验、
Remote Settings 接线、广告/搜索页统计与崩溃报告组件/界面/直接依赖/生成插件。
实验开关按 release 内置默认值写死（引导开、CFR/推广关、远程搜索关、PKI 不覆盖），
不改变扩展、书签、密码、历史与清理页。Gecko 内核为现成构件，内部统计代码
删不了：创建引擎后显式 notifyTelemetryPrefChanged(false)，且不接崩溃处理服务。
"""
import pathlib
import re
import shutil

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
APP = FOCUS / "app"
KT = APP / "src/main/java/org/mozilla/focus"

def read(p): return p.read_text()
def write(p, s): p.write_text(s)

def patch(p, old, new, label):
    s = read(p)
    assert s.count(old) == 1, (label, s.count(old), p)
    write(p, s.replace(old, new))
    print("补丁OK", label)

def remove_lines(p, needles, label, minimum=1):
    lines = read(p).splitlines(keepends=True)
    kept = [l for l in lines if not any(n in l for n in needles)]
    removed = len(lines) - len(kept)
    assert removed >= minimum, (label, removed, p)
    write(p, "".join(kept))
    print(f"补丁OK {label}（删 {removed} 行）")
    return removed

def remove_span(p, start, end, label, keep_end=False):
    """删除从 start 到 end 的文本；keep_end 时保留 end。"""
    s = read(p)
    assert s.count(start) == 1, (label, "start", s.count(start), p)
    i = s.index(start)
    j = s.index(end, i) + (0 if keep_end else len(end))
    write(p, s[:i] + s[j:])
    print("补丁OK", label)


def remove_braced(p, start, label):
    """删除从 start 到其首个 { 匹配 } 的整块（含尾随空行）。"""
    s = read(p)
    assert s.count(start) == 1, (label, s.count(start), p)
    i = s.index(start)
    brace = s.index("{", i)
    depth = 0
    k = brace
    while True:
        if s[k] == "{": depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                break
        k += 1
    end = k + 1
    if s[end:end+2] == "\n\n":
        end += 2
    elif s[end:end+1] == "\n":
        end += 1
    write(p, s[:i] + s[end:])
    print("补丁OK", label)

def kt(r): return KT / r

# ---------------------------------------------------------------------------
# 1. 纯统计函数/分支先整删，避免通用语句删除留下空 when 分支。
# ---------------------------------------------------------------------------
menu = kt("menu/MenuMiddleware.kt")
remove_lines(menu, ["recordBrowserMenuTelemetry(item)"], "菜单统计调用")
remove_span(menu, "    /** Defines constant string values used for telemetry",
            "    }\n\n", "菜单 TelemetryActions")
# 两个 record 函数在文件尾部：从首个函数注释删到类结束前最后一个 }
s = read(menu)
marker = "    /**\n     * Records telemetry for actions performed within the tab browser menu."
assert s.count(marker) == 1
i = s.index(marker)
tail = s[i:]
assert tail.rstrip().endswith("}")
write(menu, s[:i].rstrip() + "\n}\n")
print("补丁OK 菜单统计函数")

privacy = kt("settings/privacy/PrivacySecuritySettingsFragment.kt")
patch(privacy, "        key?.let {\n            recordTelemetry(it, sharedPreferences.all[key])\n        }\n", "", "隐私页统计调用")
remove_braced(privacy, "    private fun recordTelemetry(key: String, newValue: Any?) {", "隐私页 recordTelemetry 函数")

advanced = kt("settings/advanced/AdvancedSettingsFragment.kt")
remove_span(advanced,
            "            getString(R.string.pref_key_open_links_in_external_app) ->\n",
            "                )\n", "高级设置统计分支")

autocomplete = kt("autocomplete/AutocompleteSettingsFragment.kt")
remove_braced(autocomplete, "    override fun onSharedPreferenceChanged(sharedPreferences: SharedPreferences?, key: String?) {", "自动填充设置统计监听")
patch(autocomplete,
      "class AutocompleteSettingsFragment : BaseSettingsFragment(), SharedPreferences.OnSharedPreferenceChangeListener {",
      "class AutocompleteSettingsFragment : BaseSettingsFragment() {", "自动填充设置去监听接口")
remove_lines(autocomplete, [
    "import android.content.SharedPreferences",
    "registerOnSharedPreferenceChangeListener(this)",
    "unregisterOnSharedPreferenceChangeListener(this)",
], "自动填充设置监听注册")

# ---------------------------------------------------------------------------
# 2. 通用删除 Glean 指标语句与导入（应用层全部 Kotlin 文件）。
#    指标语句均为独立语句：以导入的指标名为首，含 .record/.accumulateSamples/.add。
# ---------------------------------------------------------------------------
metric_files = 0
metric_stmts = 0
for p in sorted(KT.rglob("*.kt")):
    if "/telemetry/" in str(p) or "/experiments/" in str(p):
        continue
    s = read(p)
    names = re.findall(r"^import org\.mozilla\.focus\.GleanMetrics\.([A-Za-z0-9_.]+)$", s, re.M)
    if not names:
        continue
    roots = sorted({n.split(".")[-1] for n in names})
    lines = s.splitlines(keepends=True)
    out = []
    i = 0
    removed = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        is_metric = any(
            re.match(rf"{re.escape(r)}(\.|\[)", stripped) for r in roots
        ) and (".record(" in line or ".accumulateSamples(" in line or ".add(" in line or ".set(" in line)
        if is_metric:
            balance = line.count("(") - line.count(")")
            i += 1
            while balance > 0 and i < len(lines):
                balance += lines[i].count("(") - lines[i].count(")")
                i += 1
            removed += 1
            continue
        out.append(line)
        i += 1
    s = "".join(out)
    s = re.sub(r"^import org\.mozilla\.focus\.GleanMetrics\.[^\n]*\n", "", s, flags=re.M)
    s = s.replace("import mozilla.telemetry.glean.private.NoExtras\n", "")
    write(p, s)
    metric_files += 1
    metric_stmts += removed
print(f"补丁OK Glean 指标语句删除（{metric_files} 文件 {metric_stmts} 条）")
assert metric_stmts >= 60, metric_stmts

# MainActivity 指标枚举与 tabCount 统计变量
main = kt("activity/MainActivity.kt")
remove_span(main, "    /**\n     * Represents the different ways an application can be opened",
            "    }\n\n", "AppOpenType 枚举")
remove_span(main, "    private val tabCount: Int\n", "\n\n", "MainActivity 标签统计变量")

# ---------------------------------------------------------------------------
# 3. Nimbus 实验：默认值写死，删初始化与曝光记录。
# ---------------------------------------------------------------------------
settings = kt("utils/Settings.kt")
remove_span(settings, "    /**\n     * Indicates whether or not to use remote server search configuration.",
            "        )\n\n", "远程搜索配置设置")
remove_span(settings, "    /**\n     * Indicates whether to read search configuration",
            "        )\n\n", "search-config-v3 设置")
remove_span(settings, "    /** Determines if the Nimbus preview channel",
            "        }\n\n", "Nimbus preview 设置")
remove_span(settings, "    /** Determines if the production server for remote settings",
            "        }\n\n", "Remote Settings 服务器设置")
remove_span(settings, "    /** Determines whether the daily usage ping",
            "        )\n\n", "每日使用报告设置")
remove_lines(settings, ["import org.mozilla.focus.nimbus.FocusNimbus"], "Settings Nimbus import")

# CFR 默认关（release 内置值）：中间件与启动 CFR 整删，隐私提示随之不显示。
components = kt("Components.kt")
remove_lines(components, ["CfrMiddleware(appStore, settings),",
                          "import org.mozilla.focus.cfr.CfrMiddleware"], "CFR 中间件装配")
shutil.rmtree(KT / "cfr")
print("补丁OK 删除 cfr 目录")
patch(privacy,
      "        if (\n            !FocusNimbus.features.onboarding.value().isCfrEnabled ||\n                !requireContext().settings.shouldShowPrivacySecuritySettingsToolTip\n        ) {",
      "        // Ella：无实验系统，CFR 恒关，隐私提示不显示。\n        if (true) {",
      "隐私提示恒不显示")
remove_lines(privacy, ["import org.mozilla.focus.nimbus.FocusNimbus"], "隐私页 Nimbus import")

# MainActivity 引导推广默认关：只留已清除反馈；启动 CFR 删除。
s = read(main)
start = "        val onboardingFeature = FocusNimbus.features.onboarding\n"
assert s.count(start) == 1
i = s.index(start)
end_marker = "            showBrandedFeedbackSnackbar()\n        }\n"
j = s.index(end_marker, i) + len(end_marker)
s = s[:i] + "        showBrandedFeedbackSnackbar()\n" + s[j:]
write(main, s)
print("补丁OK 清除后只显示反馈")
# 精确签名整删推广函数；勿用跨函数正则（曾吞 reactToEraseAction 函数头）。
remove_braced(main, "    private fun shouldShowWidgetPromo(\n"
                    "        onboardingFeature: FeatureHolder<Onboarding>,\n"
                    "        clearCount: Int,\n"
                    "    ): Boolean {", "shouldShowWidgetPromo 函数")
remove_braced(main, "    private fun showWidgetPromo(onboardingFeature: FeatureHolder<Onboarding>) {",
              "showWidgetPromo 函数")
patch(main, "                    showStartBrowsingCfr = ::showStartBrowsingCfr,\n",
      "                    showStartBrowsingCfr = {},\n", "启动 CFR 回调置空")
remove_span(main, "    /**\n     * Shows the \"Start Browsing\" CFR",
            "    }\n\n", "启动 CFR 函数")
remove_lines(main, ["showStartBrowsingCfr()",
                    "import org.mozilla.focus.nimbus.FocusNimbus",
                    "import org.mozilla.experiments.nimbus.internal.FeatureHolder",
                    "import org.mozilla.focus.nimbus.Onboarding",
                    "import org.mozilla.focus.searchwidget.SearchWidgetUtils"],
             "MainActivity Nimbus 残留", minimum=1)

nav = kt("navigation/MainActivityNavigation.kt")
remove_lines(nav, ["FocusNimbus.features.onboarding.recordExposure()",
                   "import org.mozilla.focus.nimbus.FocusNimbus"], "引导曝光记录")

# 隐藏设置整页只剩实验/远程配置开关：删页面与入口。
secret = kt("settings/advanced/SecretSettingsFragment.kt")
if secret.exists():
    secret.unlink()
    print("补丁OK 删除 SecretSettingsFragment")
for p in KT.rglob("*.kt"):
    s = read(p)
    if "SecretSettings" in s or "secret_settings" in s:
        print("残留 SecretSettings 引用:", p.relative_to(KT))

# ---------------------------------------------------------------------------
# 4. Components：删 metrics/usage/remoteSettings/experiments/ads/search 统计、
#    crashReporter 与本地桩、启动统计；PKI 模式写死 null（release 默认）。
# ---------------------------------------------------------------------------
patch(components, "            certificateTransparencyMode = FocusNimbus.features.pki.value().certificateTransparencyMode,",
      "            certificateTransparencyMode = null, // Ella：无实验系统，不覆盖内核默认", "PKI 模式写死")
remove_lines(components, ["AdsTelemetryMiddleware(adsTelemetry),"], "广告统计中间件")
remove_span(components, "    val appStartReasonProvider by lazy",
            "    val settings by lazy { Settings(context) }\n", "启动统计组件", keep_end=True)
remove_span(components, "    /**\n     * Retained so that its",
            "    val engineDefaultSettings by lazy {", "SERP/RemoteSettings 同步组件", keep_end=True)
remove_span(components, "    val crashReporter: CrashReporter by lazy",
            "    val icons by lazy { BrowserIcons(context, client) }\n", "崩溃/指标/实验/远程配置组件", keep_end=True)
remove_span(components, "private fun createCrashReporter(context: Context): CrashReporter {",
            "/**\n * Ella 不使用远程搜索配置", "崩溃报告构造与本地桩", keep_end=True)
patch(components, ", crashReporting = crashReporter)", ")", "密码库去崩溃报告参数")
remove_lines(components, [
    "import mozilla.components.feature.search.middleware.AdsTelemetryMiddleware",
    "import mozilla.components.feature.search.telemetry.",
    "import mozilla.components.lib.crash.",
    "import mozilla.components.concept.base.crash.Breadcrumb",
    "import mozilla.components.service.nimbus.NimbusApi",
    "import mozilla.components.support.remotesettings.",
    "import org.mozilla.focus.experiments.createNimbus",
    "import org.mozilla.focus.nimbus.FocusNimbus",
    "import org.mozilla.focus.telemetry.",
    "import android.app.PendingIntent",
    "import android.content.Intent",
    "import android.os.Build",
    "import org.mozilla.focus.activity.MainActivity",
], "Components 遥测 import", minimum=10)

# ---------------------------------------------------------------------------
# 5. FocusApplication：删 Nimbus/RemoteSettings/遥测/崩溃安装与启动统计注册。
#    Megazord 本地初始化保留（密码/书签等 Rust 组件需要），crashReporting=null。
# ---------------------------------------------------------------------------
app = kt("FocusApplication.kt")
remove_lines(app, [
    "components.crashReporter.install(this)",
    "            initializeTelemetry()",
    "ProfilerMarkerFactProcessor.create",
    "            initializeRemoteSettingsSupport()",
    "components.appStartReasonProvider.registerInAppOnCreate(this)",
    "components.startupActivityLog.registerInAppOnCreate(this)",
    "import mozilla.components.support.base.facts.register",
    "import mozilla.components.support.remotesettings.GlobalRemoteSettingsDependencyProvider",
    "import org.mozilla.focus.experiments.finishNimbusInitialization",
    "import org.mozilla.focus.nimbus.FocusNimbus",
    "import org.mozilla.focus.telemetry.ProfilerMarkerFactProcessor",
], "FocusApplication 遥测调用", minimum=10)
patch(app, "            initializeNimbus()", "            beginSetupMegazord()", "保留密码库初始化")
remove_braced(app, "    protected open fun initializeNimbus() {", "initializeNimbus 函数")
remove_braced(app, "    protected open fun initializeTelemetry() {", "initializeTelemetry 函数")
remove_braced(app, "    private fun initializeRemoteSettingsSupport() {", "initializeRemoteSettingsSupport 函数")
remove_braced(app, "    @VisibleForTesting\n    internal fun setupRefreshingSearchEngines(", "远程搜索配置刷新函数")
s = read(app)
s = s.replace("""        applicationScope.launch(dispatcher) {
            // Now viaduct (the RustHttp client) is initialized we can ask Nimbus to fetch
            // experiments recipes from the server.
            finishNimbusInitialization(components.experiments)
        }
""", "")
write(app, s)
assert "finishNimbusInitialization" not in read(app)

# ---------------------------------------------------------------------------
# 6. 崩溃报告界面与调用：删报告页/列表页/导航，标签崩溃只恢复不弹报告。
# ---------------------------------------------------------------------------
for rel in ["fragment/CrashReporterFragment.kt", "fragment/CrashListFragment.kt",
            "widget/DailyUsageReportingSwitchPreference.kt"]:
    p = kt(rel)
    assert p.exists(), rel
    p.unlink()
    print("补丁OK 删除", rel)
for rel in ["layout/fragment_crash_reporter.xml", "layout/fragment_crash_list.xml"]:
    p = APP / "src/main/res" / rel
    if p.exists():
        p.unlink()
        print("补丁OK 删除", rel)

browser = kt("fragment/BrowserFragment.kt")
remove_span(browser, "    private fun showCrashReporter(crash: Crash) {",
            "    private fun handleDownloadStopped(", "崩溃报告弹窗", keep_end=True)
patch(browser, "                crashReporting = components.crashReporter,\n", "", "画中画去崩溃报告")
remove_braced(browser, "    /**\n     * Handles a tab crash by showing the crash reporter.", "handleTabCrash 函数")
remove_lines(browser, ["import mozilla.components.lib.crash.Crash"], "BrowserFragment Crash import")

remove_span(main, "        if (Crash.isCrashIntent(unsafeIntent)) {",
            "        }\n", "MainActivity 崩溃 Intent")
remove_lines(main, ["import mozilla.components.lib.crash.Crash",
                    "crashReporter = components.crashReporter,"], "MainActivity 崩溃残留")

# 通知/媒体的 CrashReporting 参数整删（concept 接口不再接线）。
priv = kt("session/PrivateNotificationFeature.kt")
remove_lines(priv, ["import mozilla.components.concept.base.crash.CrashReporting",
                    " * @param crashReporter",
                    "    private val crashReporter: CrashReporting,",
                    "                                crashReporter,\n"], "PrivateNotification 去崩溃报告", minimum=3)
sess = kt("session/SessionNotificationService.kt")
remove_lines(sess, ["import mozilla.components.concept.base.crash.CrashReporting",
                    "            crashReporter: CrashReporting,"], "SessionNotification 去崩溃报告参数")
remove_span(sess, "                    val extraInfo = getImportanceInfo()\n",
            "                    crashReporter.submitCaughtException(sessionNotificationServiceException)\n",
            "SessionNotification 崩溃上报")
media = kt("media/MediaSessionService.kt")
patch(media, "    override val crashReporter: CrashReporting? by lazy { components.crashReporter }",
      "    override val crashReporter: CrashReporting? = null // Ella：无崩溃报告组件", "媒体服务无崩溃报告")

# ---------------------------------------------------------------------------
# 7. 启动统计引用（MainActivity/CustomTabActivity/Visibility 回调）。
# ---------------------------------------------------------------------------
for rel in ["activity/MainActivity.kt", "activity/CustomTabActivity.kt"]:
    p = kt(rel)
    remove_lines(p, ["import org.mozilla.focus.telemetry.startuptelemetry.",
                     "private val startupPathProvider",
                     "private lateinit var startupTypeTelemetry",
                     "startupPathProvider.attachOnActivityOnCreate",
                     "startupPathProvider.onIntentReceived"], f"{rel} 启动统计", minimum=3)
    remove_span(p, "        startupTypeTelemetry =\n",
                "                    attachOnMainActivityOnCreate(lifecycle)\n                }\n\n",
                f"{rel} 启动统计赋值")
    assert "startupTypeTelemetry" not in read(p), rel

vis = kt("session/VisibilityLifeCycleCallback.kt")
patch(vis, "import org.mozilla.focus.telemetry.startuptelemetry.DefaultActivityLifecycleCallbacks\n",
      "import android.app.Application\n", "Visibility 回调 import")
patch(vis, "class VisibilityLifeCycleCallback(private val context: Context) : DefaultActivityLifecycleCallbacks {",
      "class VisibilityLifeCycleCallback(private val context: Context) :\n      Application.ActivityLifecycleCallbacks, ComponentCallbacks2 {",
      "Visibility 回调接口")
# ActivityLifecycleCallbacks 其余方法补空实现
s = read(vis)
if "onActivityPaused" not in s:
    s = s.replace("    override fun onTrimMemory(level: Int) {",
                  "    override fun onActivityPaused(activity: Activity) = Unit\n\n"
                  "    override fun onActivityResumed(activity: Activity) = Unit\n\n"
                  "    override fun onActivitySaveInstanceState(activity: Activity, bundle: Bundle) = Unit\n\n"
                  "    override fun onActivityDestroyed(activity: Activity) = Unit\n\n"
                  "    override fun onConfigurationChanged(newConfig: android.content.res.Configuration) = Unit\n\n"
                  "    @Deprecated(\"Deprecated in Java\") override fun onLowMemory() = Unit\n\n"
                  "    override fun onTrimMemory(level: Int) {", 1)
    write(vis, s)


# 隐藏设置/崩溃列表状态与导航残留整删。
state = kt("state/AppState.kt")
remove_lines(state, ["import org.mozilla.focus.fragment.CrashListFragment",
                     "import org.mozilla.focus.settings.advanced.SecretSettingsFragment",
                     "            SecretSettings(SecretSettingsFragment::class.java),",
                     "            CrashList(CrashListFragment::class.java),"], "AppState 隐藏/崩溃页")
remove_span(state, "    /** Screen to show content on about:crashes */\n",
            "    object CrashListScreen : Screen()\n\n", "CrashListScreen")
s = read(state)
s = re.sub(r"    val secretSettingsEnabled: Boolean = false,\n", "", s)
s = re.sub(r" \* @property secretSettingsEnabled[^\n]*\n", "", s)
write(state, s)
reducer = kt("state/AppReducer.kt")
remove_span(reducer, "            is AppAction.SecretSettingsStateChange ->\n",
            "            is AppAction.ShowEraseTabsCfrChange", "Reducer 隐藏设置分支", keep_end=True)
remove_lines(reducer, ["            is AppAction.OpenCrashList -> openCrashlist(state)",
                       "        Screen.Settings.Page.SecretSettings to Screen.Settings.Page.Advanced,",
                       "        Screen.Settings.Page.CrashList to Screen.Settings.Page.Mozilla,"], "Reducer 崩溃列表")
remove_span(reducer, "private fun openCrashlist(state: AppState): AppState {",
            "}\n\n", "openCrashlist 函数")
remove_span(reducer, "/** The state of secret settings has changed. */\n",
            "}\n\n", "secretSettingsStateChanged 函数")
action = kt("state/AppAction.kt")
remove_span(action, "    /** Show the content of about:crashes */\n",
            "    internal object OpenCrashList : AppAction()\n\n", "OpenCrashList 动作")
remove_span(action, "    /** State of secret settings has changed. */\n",
            "    data class SecretSettingsStateChange(val enabled: Boolean) : AppAction()\n\n", "SecretSettingsStateChange 动作")
navigator = kt("navigation/Navigator.kt")
remove_lines(navigator, ["            is Screen.CrashListScreen -> navigation.showCrashList()",
                         "    fun showCrashList()"], "Navigator 崩溃列表")
remove_span(navigator, "    /** Navigates to the crash list screen. */\n",
            "    fun showCrashList()\n", "showCrashList 声明") if "showCrashList" in read(navigator) else None
mainnav = kt("navigation/MainActivityNavigation.kt")
remove_lines(mainnav, ["import org.mozilla.focus.fragment.CrashListFragment"], "MainActivityNavigation CrashList import")
remove_braced(mainnav, "    /** Show content of about:crashes */\n    override fun showCrashList() {", "showCrashList 实现")
mozilla = kt("settings/MozillaSettingsFragment.kt")
remove_span(mozilla, "            resources.getString(R.string.pref_key_crash_reports) -> {\n",
            "            }\n", "Mozilla 设置崩溃报告入口")
adv2 = kt("settings/advanced/AdvancedSettingsFragment.kt")
remove_lines(adv2, ["        findPreference<Preference>(getPreferenceKey(R.string.pref_key_secret_settings))?.isVisible =",
                    "            requireComponents.appStore.state.secretSettingsEnabled"], "高级设置隐藏入口可见性")
remove_braced(adv2, "    override fun onPreferenceTreeClick(preference: Preference): Boolean {", "高级设置隐藏入口点击")
about = kt("fragment/about/AboutFragment.kt")
remove_span(about, "        val secretSettingsUnlocker = remember {\n",
            "        }\n\n", "关于页隐藏设置解锁器")
patch(about, "            onLogoClick = secretSettingsUnlocker::increment,\n", "            onLogoClick = {},\n", "关于页 logo 点击置空")
unlocker = kt("fragment/about/SecretSettingsUnlocker.kt")
if unlocker.exists():
    unlocker.unlink()
    print("补丁OK 删除 SecretSettingsUnlocker")
interceptor = kt("engine/AppContentInterceptor.kt")
remove_span(interceptor, '            "about:crashes" -> {\n',
            "            }\n\n", "about:crashes 拦截")
# components 仍供 appLinksInterceptor 使用，只删 AppAction。
remove_lines(interceptor, ["import org.mozilla.focus.state.AppAction"], "AppContentInterceptor AppAction import")

# ---------------------------------------------------------------------------
# 8. 删除 telemetry/experiments 目录与指标/实验定义文件。
# ---------------------------------------------------------------------------
for d in ["telemetry", "experiments"]:
    p = KT / d
    assert p.exists(), d
    shutil.rmtree(p)
    print("补丁OK 删除目录", d)
for name in ["metrics.yaml", "legacy_metrics.yaml", "pings.yaml", "legacy_pings.yaml",
             "tags.yaml", "nimbus.fml.yaml"]:
    p = APP / name
    assert p.exists(), name
    p.unlink()
    print("补丁OK 删除", name)
secret_xml = APP / "src/main/res/xml/secret_settings.xml"
if secret_xml.exists():
    secret_xml.unlink()
    print("补丁OK 删除 secret_settings.xml")

# ---------------------------------------------------------------------------
# 9. build.gradle：删 Glean/Nimbus 插件与配置、直接依赖、Nimbus endpoint。
# ---------------------------------------------------------------------------
gradle = APP / "build.gradle"
remove_lines(gradle, [
    "    id 'org.mozilla.nimbus-gradle-plugin'\n",
    "    implementation project(':components:lib-crash')\n",
    "    implementation project(\":components:service-glean\")\n",
    "    implementation project(':components:service-nimbus')\n",
    "    implementation project(':components:support-remotesettings')\n",
    "    implementation libs.mozilla.glean\n",
    "    testImplementation libs.mozilla.glean.forUnitTests\n",
], "build.gradle 遥测依赖", minimum=6)
remove_span(gradle, "// -------------------------------------------------------------------------------------------------\n// Generate Kotlin code for the Focus Glean metrics.",
            "dependencies {\n", "Glean/Nimbus Gradle 配置", keep_end=True)
remove_span(gradle, "// -------------------------------------------------------------------------------------------------\n// Nimbus: Read endpoint",
            "abstract class GenerateLocaleList", "Nimbus endpoint 配置", keep_end=True)

# ---------------------------------------------------------------------------
# 10. Gecko 内核统计只能关闭：引擎创建后显式关遥测偏好，不接崩溃处理服务。
# ---------------------------------------------------------------------------
engine = kt("components/EngineProvider.kt")
remove_lines(engine, ["import mozilla.components.lib.crash.handler.CrashHandlerService",
                      "builder.crashHandler(CrashHandlerService::class.java)"], "Gecko 崩溃处理服务")
patch(engine, "    fun createEngine(context: Context, defaultSettings: DefaultSettings): Engine {\n"
              "        val runtime = getOrCreateRuntime(context)\n\n"
              "        return GeckoEngine(context, defaultSettings, runtime)\n    }",
      "    fun createEngine(context: Context, defaultSettings: DefaultSettings): Engine {\n"
      "        val runtime = getOrCreateRuntime(context)\n\n"
      "        // Ella：Gecko 内核统计代码在现成构件里删不了，显式关闭不发送。\n"
      "        runtime.notifyTelemetryPrefChanged(false)\n"
      "        return GeckoEngine(context, defaultSettings, runtime)\n    }",
      "Gecko 遥测关闭")

# 菜单/通知统计残留与设置入口、预览文案。
remove_braced(menu, "    /**\n     * Records telemetry data for a browser menu interaction.", "菜单统计分发函数")
s = read(menu)
s = s.replace("handling their actions and telemetry.", "handling their actions.")
s = s.replace("     * This function triggers telemetry recording for the interaction and then performs the corresponding action based\n     * on the type of menu item selected.\n",
              "     * This function performs the corresponding action based on the type of menu item selected.\n")
write(menu, s)
sess2 = kt("session/SessionNotificationService.kt")
remove_lines(sess2, ["    private var shouldSendTaskRemovedTelemetry = true",
                     "                shouldSendTaskRemovedTelemetry = false",
                     "        // Do not double send telemetry for notification erase event",
                     "        if (shouldSendTaskRemovedTelemetry) {",
                     "        }\n\n        components.tabsUseCases.removeAllTabs()"], "通知统计变量", minimum=3)
# 上面最后一行模式不会命中，单独删空 if 的闭合行
s = read(sess2)
s = s.replace("    override fun onTaskRemoved(rootIntent: Intent) {\n        }\n", "    override fun onTaskRemoved(rootIntent: Intent) {\n")
write(sess2, s)
moz_xml = APP / "src/main/res/xml/mozilla_settings.xml"
remove_span(moz_xml, "    <androidx.preference.Preference\n        android:key=\"@string/pref_key_crash_reports\"",
            "        android:title=\"@string/preference_crashes\" />\n\n", "Mozilla 设置崩溃入口 XML")
adv_xml = APP / "src/main/res/xml/advanced_settings.xml"
remove_span(adv_xml, "        <androidx.preference.Preference\n            android:key=\"@string/pref_key_secret_settings\"",
            "            app:isPreferenceVisible=\"false\" />\n", "高级设置隐藏入口 XML")
layout = APP / "src/main/res/layout/preference_switch_learn_more.xml"
patch(layout, "            tools:text=\"@string/preference_mozilla_telemetry2\" />", "            />", "LearnMore 标题预览文案")
patch(layout, "            tools:text=\"@string/preference_mozilla_telemetry_summary2\" />", "            />", "LearnMore 摘要预览文案")
# 无引用字符串资源（各语言）整删；preference_mozilla_telemetry_summary 是通用“详细了解”链接文案，保留。
dead_strings = ["preference_mozilla_telemetry2", "preference_mozilla_telemetry_summary2",
                "preference_use_nimbus_preview", "pref_key_telemetry", "pref_key_daily_usage_ping",
                "pref_key_use_nimbus_preview", "pref_key_remote_server_prod",
                "pref_key_use_remote_search_configuration", "pref_key_use_search_config_v3",
                "pref_key_crash_reports", "preference_crashes", "pref_key_secret_settings",
                "preference_secret_settings", "preference_daily_usage_ping"]
removed_strings = 0
for xml in (APP / "src/main/res").rglob("*.xml"):
    if "/xml/" in str(xml) or "/layout/" in str(xml):
        continue
    lines = read(xml).splitlines(keepends=True)
    kept = [l for l in lines if not any(f'name="{n}"' in l for n in dead_strings)]
    if len(kept) != len(lines):
        removed_strings += len(lines) - len(kept)
        write(xml, "".join(kept))
print(f"补丁OK 无引用遥测字符串删除（{removed_strings} 行）")

# 收尾断言：应用层源码与构建配置零残留（Gecko 关闭调用与通用链接文案除外）。
residue = []
for p in list(KT.rglob("*.kt")) + [APP / "build.gradle"]:
    text = read(p)
    for token in ["GleanMetrics", "FocusNimbus", "RemoteSettings", "CrashReporter",
                  "DailyUsage", "UsageReporting", "AdsTelemetry", "InContentTelemetry",
                  "SerpTelemetry", "SecretSettings", "secretSettings", "recordExposure",
                  "org.mozilla.focus.telemetry", "org.mozilla.focus.experiments",
                  "service-glean", "service-nimbus", "support-remotesettings", "lib-crash",
                  "mozilla.glean", "nimbus-gradle", "glean-gradle", "NIMBUS_ENDPOINT"]:
        if token in text:
            residue.append(f"{p.relative_to(FOCUS)}: {token}")
assert not residue, "遥测残留:\n" + "\n".join(residue)
print("补丁OK 阶段14 零残留断言通过")

remove_lines(app, ["import mozilla.components.browser.state.store.BrowserStore",
                   "import org.mozilla.focus.utils.Settings"], "FocusApplication 未用 import")
remove_lines(main, ["import mozilla.components.browser.state.selector.privateTabs"], "MainActivity 未用 import", minimum=0)
remove_lines(adv2, ["import org.mozilla.focus.state.AppAction",
                    "import org.mozilla.focus.state.Screen"], "高级设置未用 import", minimum=0)
browser_xml = APP / "src/main/res/layout/fragment_browser.xml"
s = read(browser_xml)
s = re.sub(r"\n\s*<FrameLayout\n\s*android:id=\"@\+id/crash_container\"[\s\S]*?/>", "", s, count=1)
write(browser_xml, s)
assert "crash_container" not in read(browser_xml)
print("补丁OK 删除 crash_container 布局")

print("阶段14补丁全部应用完成")
