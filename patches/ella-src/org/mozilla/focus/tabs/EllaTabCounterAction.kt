/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.tabs

import android.view.View
import android.view.ViewGroup
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mozilla.components.browser.state.store.BrowserStore
import mozilla.components.concept.toolbar.Toolbar
import mozilla.components.lib.state.ext.observeAsComposableState
import org.mozilla.focus.R
import org.mozilla.focus.theme.resolveAttribute
import org.mozilla.focus.ui.theme.FocusTheme

/**
 * Ella 标签按钮：40dp 触摸区内 22dp（左右间隙各 9dp，真机反馈 48dp 间隙过大） 圆形描边数字（1.5dp 描边，
 * 数字 Bold：1 位 14sp、2 位 13sp、99+ 9.5sp），与框内 26dp 狐狸
 * 图标的视觉大小一致（狐狸本体只占画布约一半、放大后视觉约
 * 22dp）。描边与数字色走主题 attr primaryText 解析，与工具栏三点
 * 同色（深黑档随主题变，不写死颜色资源）。数字为全部标签数，
 * 无标签时默认显示 1（首页占位），超过 99 显示 99+。点击行为由调用方
 * 注入，与原 TabCounterToolbarButton 一致（收键盘后打开标签列表）。
 */
class EllaTabCounterAction(
    private val store: BrowserStore,
    override val weight: () -> Int = { -1 },
    private val onClick: () -> Unit,
) : Toolbar.Action {

    override fun createView(parent: ViewGroup): View =
        ComposeView(parent.context).apply {
            setContent {
                FocusTheme {
                    EllaTabCounterButton(store = store, onClick = onClick)
                }
            }
        }

    override fun bind(view: View) = Unit
}

@Composable
fun EllaTabCounterButton(store: BrowserStore, onClick: () -> Unit) {
    val tabCount by store.observeAsComposableState { state -> state.tabs.size }
    // Ella：打开浏览器尚无标签时首页默认显示 1，不显示 0；有标签显示实际数。
    val count = maxOf(1, tabCount)
    val label = if (count > 99) "99+" else count.toString()
    val description = stringResource(R.string.ella_tab_counter_description, count)
    val context = LocalContext.current
    val contentColor =
        colorResource(context.theme.resolveAttribute(R.attr.primaryText))

    Box(
        modifier =
            Modifier.size(40.dp)
                .clickable(
                    interactionSource = remember { MutableInteractionSource() },
                    indication = ripple(bounded = false, radius = 20.dp),
                    role = Role.Button,
                    onClick = onClick,
                )
                .clearAndSetSemantics {
                    contentDescription = description
                    role = Role.Button
                    onClick {
                        onClick()
                        true
                    }
                },
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier.size(22.dp).border(1.5.dp, contentColor, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            val fontSize =
                when (label.length) {
                    1 -> 14.sp
                    2 -> 13.sp
                    else -> 9.5.sp
                }
            Text(
                text = label,
                color = contentColor,
                fontSize = fontSize,
                lineHeight = fontSize,
                fontWeight = FontWeight.Bold,
                textAlign = TextAlign.Center,
                maxLines = 1,
            )
        }
    }
}
