package org.mozilla.focus.privacy

import android.widget.Toast
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import mozilla.components.concept.engine.Engine
import org.mozilla.focus.ext.requireComponents
import org.mozilla.focus.settings.BaseComposeFragment

/** 清理数据：照正式版 DeleteBrowsingDataController 的清理方式，本地执行，无账户/同步/遥测。 */
class EllaClearDataFragment : BaseComposeFragment() {
    override val titleText: String = "清理数据"

    @Composable
    override fun Content() {
        var cookies by remember { mutableStateOf(true) }
        var passwords by remember { mutableStateOf(false) }
        var autofill by remember { mutableStateOf(false) }
        var cache by remember { mutableStateOf(false) }
        var confirm by remember { mutableStateOf(false) }
        Column(Modifier.fillMaxSize().padding(16.dp)) {
            Text("选择要清理的数据", style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.height(16.dp))
            CheckRow("Cookie 和网站数据", "清除后网站登录状态会失效", cookies) { cookies = it }
            CheckRow("已保存的密码", "删除本地保存的全部密码", passwords) { passwords = it }
            CheckRow("缓存", "清除图片和网页文件，不影响登录", cache) { cache = it }
            CheckRow("自动填充表单数据", "删除保存的地址和银行卡", autofill) { autofill = it }
            Spacer(Modifier.height(24.dp))
            Button(
                onClick = { confirm = true },
                enabled = cookies || passwords || autofill || cache,
                modifier = Modifier.fillMaxWidth(),
            ) { Text("清理") }
        }
        if (confirm) {
            AlertDialog(
                onDismissRequest = { confirm = false },
                title = { Text("确认清理") },
                text = { Text("选中的数据将被删除，无法恢复。") },
                confirmButton = {
                    Button(onClick = {
                        confirm = false
                        lifecycleScope.launch {
                            val done = mutableListOf<String>()
                            if (cookies) {
                                requireComponents.engine.clearData(
                                    Engine.BrowsingData.select(
                                        Engine.BrowsingData.COOKIES,
                                        Engine.BrowsingData.AUTH_SESSIONS,
                                        Engine.BrowsingData.DOM_STORAGES,
                                    ),
                                )
                                done.add("Cookie 和网站数据")
                            }
                            if (cache) {
                                requireComponents.engine.clearData(Engine.BrowsingData.select(Engine.BrowsingData.ALL_CACHES))
                                done.add("缓存")
                            }
                            if (passwords) {
                                requireComponents.passwordsStorage.list().forEach {
                                    requireComponents.passwordsStorage.delete(it.guid)
                                }
                                done.add("已保存的密码")
                            }
                            if (autofill) {
                                requireComponents.autofillStorage.getAllCreditCards().forEach {
                                    requireComponents.autofillStorage.deleteCreditCard(it.guid)
                                }
                                requireComponents.autofillStorage.getAllAddresses().forEach {
                                    requireComponents.autofillStorage.deleteAddress(it.guid)
                                }
                                done.add("自动填充表单数据")
                            }
                            Toast.makeText(
                                requireContext(),
                                "已清理：" + done.joinToString("、"),
                                Toast.LENGTH_LONG,
                            ).show()
                        }
                    }) { Text("清理") }
                },
                dismissButton = { TextButton(onClick = { confirm = false }) { Text("取消") } },
            )
        }
    }

    @Composable
    private fun CheckRow(title: String, summary: String, checked: Boolean, onChange: (Boolean) -> Unit) {
        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = checked, onCheckedChange = onChange)
            Column {
                Text(title, style = MaterialTheme.typography.titleMedium)
                Text(summary)
            }
        }
    }
}
