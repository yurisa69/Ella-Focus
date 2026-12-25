/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.crash

import android.content.Context
import mozilla.components.concept.base.crash.Breadcrumb
import mozilla.components.lib.crash.Crash
import mozilla.components.lib.crash.service.CrashReporterService

/**
 * Ella 本地崩溃服务：CrashReporter 要求 services 与 telemetryServices
 * 不能同时为空，故注册此本地服务满足接管通道。只写本地面包屑，
 * 不联网、不上报 Mozilla/Sentry、无遥测。
 */
class EllaLocalCrashService(private val context: Context) : CrashReporterService {

    override val id: String = "ella-local"

    override val name: String = "Ella 本地崩溃日志"

    override fun createCrashReportUrl(identifier: String): String? = null

    override fun report(crash: Crash.UncaughtExceptionCrash): String? {
        EllaCrashLog.breadcrumb(
            context,
            "本地崩溃服务收到未捕获异常 ${crash.throwable.javaClass.name}: ${crash.throwable.message}",
        )
        return null
    }

    override fun report(crash: Crash.NativeCodeCrash): String? {
        EllaCrashLog.breadcrumb(
            context,
            "本地崩溃服务收到原生崩溃 processType=${crash.processType} " +
                "visibility=${crash.processVisibility}",
        )
        return null
    }

    override fun report(throwable: Throwable, breadcrumbs: ArrayList<Breadcrumb>): String? {
        EllaCrashLog.breadcrumb(
            context,
            "本地崩溃服务收到已捕获异常 ${throwable.javaClass.name}: ${throwable.message}",
        )
        return null
    }
}
