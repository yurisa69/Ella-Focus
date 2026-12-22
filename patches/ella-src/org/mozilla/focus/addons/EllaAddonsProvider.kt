/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.addons

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import mozilla.components.concept.fetch.Client
import mozilla.components.concept.fetch.Request
import mozilla.components.concept.fetch.isSuccess
import mozilla.components.feature.addons.Addon
import mozilla.components.feature.addons.AddonsProvider

/**
 * Ella 推荐列表：在 AMO 官方集合基础上合并篡改猴与沉浸式翻译，
 * 固定顺序 uBlock Origin、AdGuard、篡改猴、沉浸式翻译，其余保持原序。
 * 安装走 Addon.downloadUrl，权限弹窗由现有 EllaWebExtensionPromptFeature 处理。
 */
class EllaAddonsProvider(
    private val delegate: AddonsProvider,
    private val client: Client,
) : AddonsProvider {

    override suspend fun getFeaturedAddons(
        allowCache: Boolean,
        readTimeoutInSeconds: Long?,
        language: String?,
    ): List<Addon> = coroutineScope {
        val featuredDeferred = async {
            runCatching {
                delegate.getFeaturedAddons(allowCache, readTimeoutInSeconds, language)
            }.getOrDefault(emptyList())
        }
        val extraDeferred = EXTRA_IDS.map { id ->
            async {
                runCatching {
                    delegate.getAddonByID(id, readTimeoutInSeconds, language)?.withIcon()
                }.getOrNull()
            }
        }
        val featured = featuredDeferred.await()
        val extras = extraDeferred.awaitAll().filterNotNull()
        val merged = (featured + extras).distinctBy { it.id }
        val pinned = PINNED_IDS.mapNotNull { id -> merged.firstOrNull { it.id == id } }
        pinned + merged.filter { it.id !in PINNED_IDS }
    }

    override suspend fun getAddonByID(
        id: String,
        readTimeoutInSeconds: Long?,
        language: String?,
    ): Addon? = delegate.getAddonByID(id, readTimeoutInSeconds, language)

    /** getAddonByID 不带图标位图，单独拉 iconUrl 解码，避免列表显示默认图标。 */
    private suspend fun Addon.withIcon(): Addon {
        if (icon != null || iconUrl.isBlank()) return this
        val bitmap = runCatching {
            client.fetch(Request(url = iconUrl, useCaches = true, conservative = true)).use { response ->
                if (!response.isSuccess) {
                    null
                } else {
                    response.body.useStream { stream ->
                        BitmapFactory.decodeStream(stream)?.let { decoded ->
                            if (decoded.width > ICON_SIZE_PX) {
                                Bitmap.createScaledBitmap(decoded, ICON_SIZE_PX, ICON_SIZE_PX, true)
                            } else {
                                decoded
                            }
                        }
                    }
                }
            }
        }.getOrNull()
        return if (bitmap != null) copy(icon = bitmap) else this
    }

    companion object {
        private const val ICON_SIZE_PX = 96

        // 篡改猴 Tampermonkey（slug: tampermonkey）、沉浸式翻译（slug: immersive-translate）
        private val EXTRA_IDS = listOf(
            "firefox@tampermonkey.net",
            "{5efceaa7-f3a2-4e59-a54b-85319448e305}",
        )

        private val PINNED_IDS = listOf(
            "uBlock0@raymondhill.net",
            "adguardadblocker@adguard.com",
            "firefox@tampermonkey.net",
            "{5efceaa7-f3a2-4e59-a54b-85319448e305}",
        )
    }
}
