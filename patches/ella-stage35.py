#!/usr/bin/env python3
"""Ella 阶段35：注册本地 CrashReporter，修复 #145 崩溃服务启动闪退。

根源：stage34 恢复 lib-crash 与 Gecko crashHandler 服务，但 stage14
删遥测时删掉的 CrashReporter 构造与 FocusApplication.install() 没恢复。
内容进程崩溃时 CrashHandlerService 取 requireInstance 抛
IllegalStateException（须先 install 或 registerDeferredInitializer），
整个应用闪退，日志即证据。

修复照上游结构本地化：Components 恢复 crashReporter 属性，
services 只放 EllaLocalCrashService（上游 init 要求 services 与
telemetryServices 不能同时为空），telemetryServices 为空，
不接 Mozilla Socorro/Sentry、不恢复遥测；shouldPrompt=NEVER 且
useLegacyReporting=false，不弹上报提示不发通知；nonFatalCrashIntent
照上游指向 MainActivity，标签崩溃走 stage34 本地对话框。
FocusApplication 在 EllaCrashLog.install 之后、buildMetadata 后
install，异常链为 lib-crash ExceptionHandler -> Ella 本地日志 handler
-> 系统 handler，本地 crash.log 照常落盘。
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


# 1. Components 恢复 crashReporter（本地服务，无上报无遥测）。
#    锚点：stage14 删除崩溃/指标组件后保留的 icons 行，现写法唯一。
patch(
    KT / "Components.kt",
    "    val icons by lazy { BrowserIcons(context, client) }\n",
    """    // Ella：本地 CrashReporter，只作崩溃接管通道，不上报无遥测。
    val crashReporter: mozilla.components.lib.crash.CrashReporter by lazy {
        val intent =
            android.content.Intent(
                context,
                org.mozilla.focus.activity.MainActivity::class.java,
            ).apply {
                flags =
                    android.content.Intent.FLAG_ACTIVITY_NEW_TASK or
                        android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP
            }
        val pendingIntent =
            android.app.PendingIntent.getActivity(
                context,
                0,
                intent,
                if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.S) {
                    android.app.PendingIntent.FLAG_MUTABLE
                } else {
                    0
                },
            )
        mozilla.components.lib.crash.CrashReporter(
            context = context,
            services = listOf(org.mozilla.focus.crash.EllaLocalCrashService(context)),
            telemetryServices = emptyList(),
            shouldPrompt = mozilla.components.lib.crash.CrashReporter.Prompt.NEVER,
            enabled = true,
            nonFatalCrashIntent = pendingIntent,
            useLegacyReporting = false,
        )
    }

    val icons by lazy { BrowserIcons(context, client) }
""",
    "Components 本地 crashReporter",
)

# 2. FocusApplication 注册 install（上游原位置：buildMetadata 之后）。
#    锚点 components.buildMetadata 现写法唯一；stage32 的 EllaCrashLog
#    已在 super.onCreate() 后先注册，异常链不丢本地日志。
patch(
    KT / "FocusApplication.kt",
    "        components.buildMetadata\n",
    "        components.buildMetadata\n\n        components.crashReporter.install(this)\n",
    "FocusApplication crashReporter install",
)
print("阶段35补丁完成：本地 CrashReporter 注册")
