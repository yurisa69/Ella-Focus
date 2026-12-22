/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.bookmarks

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

/** 文件夹选择器的一行：[depth] 用于缩进，[path] 是从顶层到该文件夹的完整路径。 */
data class EllaFolderChoice(
    val id: Long,
    val name: String,
    val depth: Int,
    val path: String,
)

/**
 * 新增 / 编辑书签对话框。网址没写协议时自动补 https:// 再校验，
 * 只接受 http/https（与数据层口径一致，校验走 [EllaBookmarkStorage.sanitizeUrl]）。
 * [folderName] 非空时显示所在文件夹一行，点击走 [onPickFolder] 打开选择器。
 */
@Composable
fun EllaBookmarkEditDialog(
    title: String,
    initialTitle: String,
    initialUrl: String,
    folderName: String?,
    onPickFolder: (() -> Unit)?,
    onDismiss: () -> Unit,
    onSave: (title: String, url: String) -> Unit,
) {
    var name by remember { mutableStateOf(initialTitle) }
    var url by remember { mutableStateOf(initialUrl) }
    var urlError by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column {
                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    label = { Text("标题") },
                    placeholder = { Text("留空则用网站域名") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Spacer(Modifier.height(12.dp))
                OutlinedTextField(
                    value = url,
                    onValueChange = {
                        url = it
                        urlError = null
                    },
                    label = { Text("网址") },
                    placeholder = { Text("example.com 或 https://example.com") },
                    singleLine = true,
                    isError = urlError != null,
                    supportingText = urlError?.let { error -> { Text(error) } },
                    modifier = Modifier.fillMaxWidth(),
                )
                if (folderName != null && onPickFolder != null) {
                    Spacer(Modifier.height(8.dp))
                    Row(
                        modifier =
                            Modifier.fillMaxWidth()
                                .clickable { onPickFolder() }
                                .padding(vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "文件夹",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Spacer(Modifier.weight(1f))
                        Text(
                            text = folderName,
                            style = MaterialTheme.typography.bodyMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(horizontal = 8.dp),
                        )
                        Text(text = "›", style = MaterialTheme.typography.bodyLarge)
                    }
                }
            }
        },
        confirmButton = {
            TextButton(
                onClick = {
                    val raw = url.trim()
                    val candidate =
                        if (raw.contains("://")) raw else "https://$raw"
                    val sanitized = EllaBookmarkStorage.sanitizeUrl(candidate)
                    if (raw.isEmpty() || sanitized == null) {
                        urlError = "只支持 http/https 网址，请检查后重试"
                    } else {
                        onSave(name.trim(), sanitized)
                    }
                },
            ) {
                Text("保存")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        },
    )
}

/** 新建 / 重命名文件夹对话框，名称不能为空。 */
@Composable
fun EllaFolderNameDialog(
    title: String,
    initialName: String,
    confirmLabel: String,
    onDismiss: () -> Unit,
    onSave: (name: String) -> Unit,
) {
    var name by remember { mutableStateOf(initialName) }
    var error by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            OutlinedTextField(
                value = name,
                onValueChange = {
                    name = it
                    error = null
                },
                label = { Text("文件夹名称") },
                singleLine = true,
                isError = error != null,
                supportingText = error?.let { message -> { Text(message) } },
                modifier = Modifier.fillMaxWidth(),
            )
        },
        confirmButton = {
            TextButton(
                onClick = {
                    if (name.trim().isEmpty()) {
                        error = "名称不能为空"
                    } else {
                        onSave(name.trim())
                    }
                },
            ) {
                Text(confirmLabel)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        },
    )
}

/**
 * 移动 / 选择文件夹选择器：树形缩进列表，含顶层「全部书签」。
 * [excludedIds] 里的文件夹不可选（移动文件夹时排除它自己与子文件夹，防成环）。
 * 底部可新建文件夹，新建在当前选中的文件夹下，建好后由调用方直接选它。
 */
@Composable
fun EllaFolderPickerDialog(
    title: String,
    folders: List<EllaFolderChoice>,
    excludedIds: Set<Long>,
    initialSelectedId: Long,
    confirmLabel: String,
    onDismiss: () -> Unit,
    onPick: (folderId: Long) -> Unit,
    onCreateFolder: (parentId: Long, name: String) -> Unit,
) {
    var selectedId by remember { mutableStateOf(initialSelectedId) }
    var creating by remember { mutableStateOf(false) }
    var newName by remember { mutableStateOf("") }
    var createError by remember { mutableStateOf<String?>(null) }

    val rootChoice =
        EllaFolderChoice(
            id = EllaBookmarkStorage.ROOT_ID,
            name = "全部书签（顶层）",
            depth = 0,
            path = "全部书签",
        )
    val choices = listOf(rootChoice) + folders

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column {
                LazyColumn(modifier = Modifier.heightIn(max = 360.dp)) {
                    items(choices, key = { it.id }) { choice ->
                        val excluded = choice.id in excludedIds
                        Row(
                            modifier =
                                Modifier.fillMaxWidth()
                                    .clickable(enabled = !excluded) {
                                        selectedId = choice.id
                                    }
                                    .padding(
                                        start = (choice.depth * 20).dp,
                                        top = 6.dp,
                                        bottom = 6.dp,
                                        end = 4.dp,
                                    ),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(
                                selected = selectedId == choice.id,
                                onClick = { selectedId = choice.id },
                                enabled = !excluded,
                            )
                            Column(modifier = Modifier.padding(start = 4.dp)) {
                                Text(
                                    text = choice.name,
                                    style = MaterialTheme.typography.bodyLarge,
                                    fontWeight =
                                        if (selectedId == choice.id) {
                                            FontWeight.SemiBold
                                        } else {
                                            FontWeight.Normal
                                        },
                                    color =
                                        if (excluded) {
                                            MaterialTheme.colorScheme.onSurfaceVariant
                                        } else {
                                            MaterialTheme.colorScheme.onSurface
                                        },
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                if (choice.depth > 0) {
                                    Text(
                                        text = choice.path,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }
                }
                Spacer(Modifier.height(8.dp))
                if (creating) {
                    val parentName =
                        choices.firstOrNull { it.id == selectedId }?.name ?: "全部书签"
                    Text(
                        text = "在「$parentName」下新建",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.height(6.dp))
                    OutlinedTextField(
                        value = newName,
                        onValueChange = {
                            newName = it
                            createError = null
                        },
                        label = { Text("新文件夹名称") },
                        singleLine = true,
                        isError = createError != null,
                        supportingText = createError?.let { message ->
                            { Text(message) }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(modifier = Modifier.fillMaxWidth()) {
                        Spacer(Modifier.weight(1f))
                        TextButton(onClick = { creating = false }) { Text("取消新建") }
                        TextButton(
                            onClick = {
                                if (newName.trim().isEmpty()) {
                                    createError = "名称不能为空"
                                } else {
                                    onCreateFolder(selectedId, newName.trim())
                                }
                            },
                        ) {
                            Text("新建并选择")
                        }
                    }
                } else {
                    TextButton(onClick = { creating = true }) {
                        Text("＋ 新建文件夹")
                    }
                }
            }
        },
        confirmButton = {
            TextButton(
                onClick = { onPick(selectedId) },
                enabled = selectedId !in excludedIds,
            ) {
                Text(confirmLabel)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        },
    )
}

/** 通用二次确认对话框（删子树、清空全部、批量删除等）；导入对账也复用。 */
@Composable
fun EllaConfirmDialog(
    title: String,
    text: String,
    confirmLabel: String,
    onDismiss: () -> Unit,
    onConfirm: () -> Unit,
    dismissLabel: String = "取消",
    confirmIsDestructive: Boolean = true,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = { Text(text) },
        confirmButton = {
            TextButton(onClick = onConfirm) {
                Text(
                    confirmLabel,
                    color =
                        if (confirmIsDestructive) {
                            MaterialTheme.colorScheme.error
                        } else {
                            MaterialTheme.colorScheme.primary
                        },
                )
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(dismissLabel) }
        },
    )
}
