/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.crash

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.mozilla.focus.settings.BaseComposeFragment

/** 崩溃日志查看页：全文、可复制、可清空。 */
class EllaCrashLogFragment : BaseComposeFragment() {

    override val titleText: String = "崩溃日志"

    @Composable
    override fun Content() {
        val context = LocalContext.current
        var log by remember { mutableStateOf(EllaCrashLog.read(context)) }
        Column(modifier = Modifier.fillMaxSize().padding(16.dp)) {
            Row {
                Button(
                    onClick = {
                        val clipboard =
                            context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        clipboard.setPrimaryClip(ClipData.newPlainText("Ella 崩溃日志", log))
                        Toast.makeText(context, "已复制崩溃日志", Toast.LENGTH_SHORT).show()
                    },
                    enabled = log.isNotEmpty(),
                ) {
                    Text("复制")
                }
                TextButton(
                    onClick = {
                        EllaCrashLog.clear(context)
                        log = ""
                    },
                    enabled = log.isNotEmpty(),
                ) {
                    Text("清空")
                }
            }
            SelectionContainer {
                Text(
                    text = log.ifEmpty { "暂无崩溃日志" },
                    fontFamily = FontFamily.Monospace,
                    fontSize = 12.sp,
                    modifier = Modifier.verticalScroll(rememberScrollState()).padding(top = 12.dp),
                )
            }
        }
    }
}
