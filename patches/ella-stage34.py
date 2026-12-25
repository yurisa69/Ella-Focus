#!/usr/bin/env python3
"""Ella 阶段34：恢复标签崩溃处理（本地化，不上报）。

根源：stage14 删遥测时连带删了 Gecko crashHandler 服务、MainActivity
崩溃 Intent 分发与 BrowserFragment.handleTabCrash。内容进程崩溃
（如篡改猴设置页 goBack）无人接管，整个应用进程死亡且无 Java 日志。

恢复正式版结构但本地化：lib-crash 只作崩溃接管通道，不接
CrashReporter 上报、不恢复遥测；标签崩溃写本地崩溃日志/面包屑，
弹本地对话框让用户重载或关闭标签（crashRecovery 恢复会话）。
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


# 1. lib-crash 依赖恢复（仅崩溃接管通道）。
patch(
    FOCUS / "app/build.gradle",
    "dependencies {\n    implementation project(':components:browser-domains')\n",
    "dependencies {\n    implementation project(':components:lib-crash')\n"
    "    implementation project(':components:browser-domains')\n",
    "恢复 lib-crash 依赖",
)

# 2. Gecko crashHandler 服务恢复。
engine = KT / "components/EngineProvider.kt"
patch(
    engine,
    "import mozilla.components.concept.fetch.Client\n",
    "import mozilla.components.concept.fetch.Client\n"
    "import mozilla.components.lib.crash.handler.CrashHandlerService\n",
    "EngineProvider 崩溃服务 import",
)
patch(
    engine,
    "            builder.proguardUuid(context.components.buildMetadata.proguardUuid)\n",
    "            builder.proguardUuid(context.components.buildMetadata.proguardUuid)\n"
    "            builder.crashHandler(CrashHandlerService::class.java)\n",
    "Gecko crashHandler 恢复",
)

# 3. MainActivity 崩溃 Intent 分发恢复。
main = KT / "activity/MainActivity.kt"
patch(
    main,
    "    override fun onNewIntent(unsafeIntent: Intent) {\n",
    "    override fun onNewIntent(unsafeIntent: Intent) {\n"
    "        if (mozilla.components.lib.crash.Crash.isCrashIntent(unsafeIntent)) {\n"
    "            val browserFragment =\n"
    "                supportFragmentManager.findFragmentByTag(BrowserFragment.FRAGMENT_TAG) as BrowserFragment?\n"
    "            val crash = mozilla.components.lib.crash.Crash.fromIntent(unsafeIntent)\n"
    "            browserFragment?.handleTabCrash(crash)\n"
    "        }\n",
    "MainActivity 崩溃 Intent 分发",
)

# 4. BrowserFragment 本地化标签崩溃处理：写日志 + 本地对话框重载/关闭。
browser = KT / "fragment/BrowserFragment.kt"
patch(
    browser,
    "import mozilla.components.feature.toolbar.ToolbarFeature\n",
    "import mozilla.components.feature.toolbar.ToolbarFeature\n"
    "import mozilla.components.lib.crash.Crash\n",
    "BrowserFragment Crash import",
)
patch(
    browser,
    "    companion object {\n        const val FRAGMENT_TAG = \"browser\"\n",
    """    /**
     * Ella：标签内容进程崩溃本地处理。不上报 Mozilla，写本地日志，
     * 用户选重载恢复会话或关闭标签。
     */
    fun handleTabCrash(crash: Crash) {
        context?.let { ctx ->
            org.mozilla.focus.crash.EllaCrashLog.breadcrumb(ctx, "标签崩溃 handleTabCrash")
        }
        val ctx = context ?: run {
            requireComponents.sessionUseCases.crashRecovery.invoke()
            return
        }
        androidx.appcompat.app.AlertDialog.Builder(ctx)
            .setTitle("页面已崩溃")
            .setMessage("这个页面刚刚崩溃了，可以重新加载。崩溃信息已保存在本地崩溃日志中，不会发送。")
            .setPositiveButton("重新加载") { _, _ ->
                requireComponents.sessionUseCases.crashRecovery.invoke()
            }
            .setNegativeButton("关闭标签") { _, _ ->
                requireComponents.sessionUseCases.crashRecovery.invoke()
                erase()
            }
            .setCancelable(false)
            .show()
    }

    companion object {
        const val FRAGMENT_TAG = "browser"
""",
    "handleTabCrash 本地化",
)
print("阶段34补丁完成：标签崩溃本地处理恢复")
