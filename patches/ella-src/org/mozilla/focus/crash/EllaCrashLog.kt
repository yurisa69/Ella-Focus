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

    fun file(context: Context): File = File(context.filesDir, FILE_NAME)

    fun read(context: Context): String =
        runCatching { file(context).takeIf { it.exists() }?.readText() }.getOrNull().orEmpty()

    fun clear(context: Context) {
        runCatching { file(context).delete() }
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
