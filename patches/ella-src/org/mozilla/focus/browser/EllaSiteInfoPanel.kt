/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.browser

import android.app.Dialog
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.content.res.AppCompatResources
import mozilla.components.ui.icons.R as iconsR
import org.mozilla.focus.R

/** Connection state shown on the first row of [EllaSiteInfoPanel]. */
enum class EllaConnectionState {
    SECURE,
    INSECURE,
    UNKNOWN,
}

/**
 * Site information card opened from the address bar left icon: site host,
 * connection security, cookie policy and last visit, in the layout of the
 * reference browser's site info sheet. This is not the tracking protection
 * panel; that stays on the fox button. Every row shows a real value:
 * connection state from the tab security info, cookie summary from the
 * current cookie blocking setting, and last visit as this session because
 * Ella keeps no browsing history to report an earlier date from.
 */
class EllaSiteInfoPanel(
    context: Context,
    host: String,
    favicon: Bitmap?,
    connectionState: EllaConnectionState,
    cookieSummary: String,
    onConnectionClick: () -> Unit,
    onCookieClick: () -> Unit,
) : Dialog(context) {

    private fun dp(value: Int): Int =
        (value * context.resources.displayMetrics.density).toInt()

    private fun attrColor(attr: Int, fallback: Int): Int {
        val typed = TypedValue()
        return if (context.theme.resolveAttribute(attr, typed, true)) {
            if (typed.resourceId != 0) {
                androidx.core.content.ContextCompat.getColor(context, typed.resourceId)
            } else {
                typed.data
            }
        } else {
            fallback
        }
    }

    init {
        val primaryText = attrColor(R.attr.primaryText, 0xFF1C1B1F.toInt())
        val secondaryText = attrColor(R.attr.secondaryText, 0xFF49454F.toInt())
        val cardBackground = attrColor(R.attr.ellaCardBackground, 0xFFF4F4F4.toInt())

        val root =
            LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                background =
                    GradientDrawable().apply {
                        shape = GradientDrawable.RECTANGLE
                        setColor(cardBackground)
                        cornerRadii =
                            floatArrayOf(
                                0f, 0f, 0f, 0f,
                                dp(28).toFloat(), dp(28).toFloat(),
                                dp(28).toFloat(), dp(28).toFloat(),
                            )
                    }
                setPadding(0, dp(8), 0, dp(12))
            }

        // Header: favicon + host, centered.
        val header =
            LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                setPadding(dp(24), dp(16), dp(24), dp(16))
            }
        val faviconView =
            ImageView(context).apply {
                layoutParams = LinearLayout.LayoutParams(dp(28), dp(28))
                if (favicon != null) {
                    setImageBitmap(favicon)
                } else {
                    setImageDrawable(
                        AppCompatResources.getDrawable(context, iconsR.drawable.mozac_ic_globe_24)
                    )
                    setColorFilter(primaryText)
                }
            }
        val hostView =
            TextView(context).apply {
                text = host
                textSize = 20f
                setTextColor(primaryText)
                typeface = Typeface.create(Typeface.DEFAULT, Typeface.NORMAL)
                layoutParams =
                    LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                    ).apply { marginStart = dp(12) }
                maxLines = 1
                ellipsize = android.text.TextUtils.TruncateAt.END
            }
        header.addView(faviconView)
        header.addView(hostView)
        root.addView(header)
        root.addView(divider(secondaryText))

        val (connectionIcon, connectionTitle) =
            when (connectionState) {
                EllaConnectionState.SECURE ->
                    iconsR.drawable.mozac_ic_lock_24 to "连接是安全的"
                EllaConnectionState.INSECURE ->
                    R.drawable.ella_ic_warning_solid to "连接不安全"
                EllaConnectionState.UNKNOWN ->
                    iconsR.drawable.mozac_ic_globe_24 to "正在确认连接安全性"
            }
        val insecure = connectionState == EllaConnectionState.INSECURE
        root.addView(
            row(
                iconRes = connectionIcon,
                title = connectionTitle,
                subtitle =
                    if (insecure) {
                        "请勿在此网站上输入任何敏感信息（例如密码或信用卡信息），因为攻击者可能会盗取这些信息。"
                    } else {
                        null
                    },
                primaryText = primaryText,
                secondaryText = secondaryText,
                iconTint = if (insecure) 0 else primaryText,
                linkText = if (insecure) "了解详情" else null,
            ) {
                dismiss()
                onConnectionClick()
            }
        )
        root.addView(divider(secondaryText))
        root.addView(
            row(
                iconRes = R.drawable.ella_ic_cookie_solid,
                title = "Cookie 和网站数据",
                subtitle = cookieSummary,
                primaryText = primaryText,
                secondaryText = secondaryText,
            ) {
                dismiss()
                onCookieClick()
            }
        )
        if (!insecure) {
            root.addView(divider(secondaryText))
            root.addView(
                row(
                    iconRes = iconsR.drawable.mozac_ic_history_24,
                title = "上次访问时间：本次浏览",
                subtitle = null,
                primaryText = primaryText,
                secondaryText = secondaryText,
                    onClick = null,
                )
            )
        }

        setContentView(root)
        setCanceledOnTouchOutside(true)
        window?.apply {
            setBackgroundDrawableResource(android.R.color.transparent)
            setGravity(Gravity.TOP)
            setLayout(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
            )
            setDimAmount(0.35f)
        }
    }

    private fun divider(color: Int): View =
        View(context).apply {
            layoutParams =
                LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1))
            setBackgroundColor(color)
            alpha = 0.25f
        }

    private fun row(
        iconRes: Int,
        title: String,
        subtitle: String?,
        primaryText: Int,
        secondaryText: Int,
        iconTint: Int = primaryText,
        linkText: String? = null,
        onClick: (() -> Unit)?,
    ): View {
        val row =
            LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(28), dp(18), dp(28), dp(18))
                if (onClick != null) {
                    isClickable = true
                    isFocusable = true
                    val typed = TypedValue()
                    if (
                        context.theme.resolveAttribute(
                            android.R.attr.selectableItemBackground,
                            typed,
                            true,
                        )
                    ) {
                        setBackgroundResource(typed.resourceId)
                    }
                    setOnClickListener { onClick() }
                }
            }
        val icon =
            ImageView(context).apply {
                layoutParams = LinearLayout.LayoutParams(dp(28), dp(28))
                setImageDrawable(AppCompatResources.getDrawable(context, iconRes))
                if (iconTint != 0) setColorFilter(iconTint)
            }
        val texts =
            LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams =
                    LinearLayout.LayoutParams(
                        0,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        1f,
                    ).apply { marginStart = dp(28) }
            }
        texts.addView(
            TextView(context).apply {
                text = title
                textSize = 19f
                setTextColor(primaryText)
            }
        )
        if (subtitle != null) {
            texts.addView(
                TextView(context).apply {
                    text = subtitle
                    textSize = 16f
                    setTextColor(secondaryText)
                    setPadding(0, dp(4), 0, 0)
                }
            )
        }
        if (linkText != null) {
            texts.addView(
                TextView(context).apply {
                    text = linkText
                    textSize = 16f
                    setTextColor(0xFF7AB8FF.toInt())
                    paintFlags = paintFlags or android.graphics.Paint.UNDERLINE_TEXT_FLAG
                    setPadding(0, dp(6), 0, 0)
                }
            )
        }
        row.addView(icon)
        row.addView(texts)
        return row
    }
}
