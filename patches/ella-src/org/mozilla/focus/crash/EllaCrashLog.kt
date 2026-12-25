/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.crash

import android.content.Context
import java.io.File
import java.io.PrintWriter
import java.io.StringWriter
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 本地崩溃日志：只写应用私有目录，不上报、不吞异常。 */
object EllaCrashLog {

    private const val FILE_NAME = "crash.log"
    private const val BREADCRUMB_FILE_NAME = "breadcrumb.log"

    fun file(context: Context): File = File(context.filesDir, FILE_NAME)

    fun read(context: Context): String =
        runCatching { file(context).takeIf { it.exists() }?.readText() }.getOrNull().orEmpty()

    fun clear(context: Context) {
        runCatching { file(context).delete() }
        runCatching { breadcrumbFile(context).delete() }
    }

    fun breadcrumbFile(context: Context): File = File(context.filesDir, BREADCRUMB_FILE_NAME)

    /** 同步追加面包屑并 flush 落盘：原生崩溃/进程被杀/finish 退出也能留下最后一步。 */
    @Synchronized
    fun breadcrumb(context: Context, step: String) {
        runCatching {
            val time =
                SimpleDateFormat("yyyy-MM-dd HH:mm:ss.SSS", Locale.getDefault()).format(Date())
            java.io.FileOutputStream(breadcrumbFile(context.applicationContext), true).use { out ->
                out.write("$time $step\n".toByteArray(Charsets.UTF_8))
                out.flush()
                out.fd.sync()
            }
        }
    }

    fun readBreadcrumb(context: Context): String =
        runCatching { breadcrumbFile(context).takeIf { it.exists() }?.readText() }
            .getOrNull().orEmpty()

    fun readCombined(context: Context): String {
        val crash = read(context)
        val crumbs = readBreadcrumb(context)
        return buildString {
            append("== 崩溃日志 ==\n")
            append(crash.ifEmpty { "暂无崩溃日志" })
            append("\n\n== 面包屑（返回链路） ==\n")
            append(crumbs.ifEmpty { "暂无面包屑" })
        }
    }

    fun install(context: Context) {
        val appContext = context.applicationContext
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
            // 只保留最近一次：定位当前闪退足够，避免日志无限增长。
            runCatching {
                val stack = StringWriter().also { throwable.printStackTrace(PrintWriter(it)) }
                val time =
                    SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.getDefault()).format(Date())
                file(appContext).writeText(
                    "崩溃时间：$time\n线程：${thread.name}\n异常：${throwable.javaClass.name}: ${throwable.message}\n\n$stack",
                )
            }
            // 链式调用原 handler，系统正常退出，不屏蔽问题。
            if (previous != null) {
                previous.uncaughtException(thread, throwable)
            } else {
                android.os.Process.killProcess(android.os.Process.myPid())
            }
        }
    }
}
