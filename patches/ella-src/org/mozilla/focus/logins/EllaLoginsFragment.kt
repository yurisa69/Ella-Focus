package org.mozilla.focus.logins

import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import mozilla.components.concept.storage.Login
import mozilla.components.concept.storage.LoginEntry
import mozilla.components.lib.auth.AuthenticationDelegate
import mozilla.components.lib.auth.BiometricPromptAuth
import mozilla.components.lib.auth.canUseBiometricFeature
import org.mozilla.focus.ext.requireComponents
import org.mozilla.focus.settings.BaseComposeFragment

/** 本地密码管理：官方 SyncableLoginsStorage 仅作本机加密库，不登录账户、不启用同步。 */
class EllaLoginsFragment : BaseComposeFragment(), AuthenticationDelegate {
    override val titleText: String = "密码"
    private var unlocked by mutableStateOf(false)
    private var authError by mutableStateOf("")
    private var auth: BiometricPromptAuth? = null
    private var importTick by mutableStateOf(0)
    private var adding by mutableStateOf(false)
    private var plusMenu by mutableStateOf(false)
    private val importLauncher = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) lifecycleScope.launch {
            val text = runCatching { requireContext().contentResolver.openInputStream(uri)?.bufferedReader()?.readText() }.getOrNull()
            var count = 0
            text?.lines()?.drop(1)?.forEach { line ->
                val cols = parseCsv(line.trim().trim('\uFEFF'))
                if (cols.size >= 4 && cols[1].isNotBlank() && cols[3].isNotEmpty()) {
                    runCatching { requireComponents.passwordsStorage.add(LoginEntry(origin = if (cols[1].contains("://")) cols[1] else "https://" + cols[1], formActionOrigin = if (cols[1].contains("://")) cols[1] else "https://" + cols[1], username = cols[2], password = cols[3])) }.onSuccess { count++ }
                }
            }
            Toast.makeText(requireContext(), "已导入 $count 条密码", Toast.LENGTH_LONG).show(); importTick++
        }
    }

    private val exportLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
        if (uri != null) lifecycleScope.launch {
            val logins = runCatching { requireComponents.passwordsStorage.list() }.getOrDefault(emptyList())
            val csv = buildString {
                appendLine("name,url,username,password")
                logins.forEach { login ->
                    val name = runCatching { Uri.parse(login.origin).host }.getOrNull() ?: login.origin
                    appendLine(listOf(name, login.origin, login.username, login.password).joinToString(",") { csvEscape(it) })
                }
            }
            val ok = runCatching {
                requireContext().contentResolver.openOutputStream(uri)?.bufferedWriter()?.use { it.write(csv) }
            }.isSuccess
            Toast.makeText(requireContext(), if (ok) "已导出 ${logins.size} 条密码" else "导出失败", Toast.LENGTH_LONG).show()
        }
    }

    override val topBarActions: (@Composable () -> Unit)? = {
        if (unlocked) {
            Box {
                IconButton(onClick = { plusMenu = true }) {
                    Icon(imageVector = PlusIcon, contentDescription = "添加", tint = MaterialTheme.colorScheme.onSurface)
                }
                DropdownMenu(expanded = plusMenu, onDismissRequest = { plusMenu = false }, modifier = Modifier.width(126.dp)) {
                    DropdownMenuItem(text = { Text("添加密码") }, onClick = { plusMenu = false; adding = true })
                    DropdownMenuItem(text = { Text("导入密码") }, onClick = { plusMenu = false; importLauncher.launch(arrayOf("*/*")) })
                    DropdownMenuItem(text = { Text("导出密码") }, onClick = { plusMenu = false; exportLauncher.launch("ella-passwords.csv") })
                }
            }
        }
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        auth = BiometricPromptAuth(requireContext(), this, this).also { it.start() }
        if (requireContext().canUseBiometricFeature()) {
            auth?.requestAuthentication("验证身份", "查看已保存的密码")
        }
    }
    override fun onDestroyView() { auth?.stop(); auth = null; unlocked = false; super.onDestroyView() }
    override fun onAuthSuccess() { unlocked = true }
    override fun onAuthError(errorText: String) { authError = errorText }
    override fun onAuthFailure() { authError = "验证失败" }

    @Composable
    override fun Content() {
        if (!unlocked) {
            Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                Text("密码已锁定", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)
                if (authError.isNotEmpty()) Text(authError, textAlign = TextAlign.Center)
                Spacer(Modifier.height(16.dp))
                if (requireContext().canUseBiometricFeature()) {
                    Button(onClick = { auth?.requestAuthentication("验证身份", "查看已保存的密码") }) { Text("指纹或锁屏验证") }
                } else {
                    Text("此设备未设置指纹或锁屏密码。", textAlign = TextAlign.Center)
                    Button(onClick = { unlocked = true }) { Text("仍然查看") }
                }
            }
            return
        }
        var logins by remember { mutableStateOf<List<Login>>(emptyList()) }
        var editing by remember { mutableStateOf<Login?>(null) }
        var tick by remember { mutableIntStateOf(0) }
        LaunchedEffect(tick, importTick) {
            logins = runCatching { requireComponents.passwordsStorage.list() }.getOrDefault(emptyList())
        }
        Column(Modifier.fillMaxSize()) {
            Text("已保存的密码", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(16.dp))
            HorizontalDivider()
            if (logins.isEmpty()) Text("暂无已保存的密码", Modifier.padding(16.dp))
            LazyColumn {
                items(logins, key = { it.guid }) { login ->
                    Column(Modifier.fillMaxWidth().clickable { editing = login }.padding(16.dp)) {
                        Text(login.origin, style = MaterialTheme.typography.titleMedium)
                        Text(login.username.ifEmpty { "（无用户名）" })
                    }
                    HorizontalDivider()
                }
            }
        }
        if (adding) LoginDialog(null, { adding = false }) { origin, user, pass ->
            lifecycleScope.launch {
                runCatching { requireComponents.passwordsStorage.add(LoginEntry(origin = origin, formActionOrigin = origin, username = user, password = pass)) }
                    .onFailure { Toast.makeText(requireContext(), "保存失败", Toast.LENGTH_SHORT).show() }
                adding = false; tick++
            }
        }
        editing?.let { login ->
            LoginDialog(login, { editing = null }, onDelete = {
                lifecycleScope.launch { requireComponents.passwordsStorage.delete(login.guid); editing = null; tick++ }
            }) { origin, user, pass ->
                lifecycleScope.launch {
                    runCatching {
                        requireComponents.passwordsStorage.update(login.guid, login.toEntry().copy(origin = origin, username = user, password = pass))
                    }.onFailure { Toast.makeText(requireContext(), "保存失败", Toast.LENGTH_SHORT).show() }
                    editing = null; tick++
                }
            }
        }
    }

    private fun csvEscape(value: String): String =
        if (value.any { it == ',' || it == '"' || it == '\n' || it == '\r' }) {
            "\"" + value.replace("\"", "\"\"") + "\""
        } else {
            value
        }

    private fun parseCsv(line: String): List<String> {
        val out = mutableListOf<String>(); val cur = StringBuilder(); var quoted = false; var i = 0
        while (i < line.length) { val c = line[i]
            when { c == '"' && quoted && i + 1 < line.length && line[i+1] == '"' -> { cur.append('"'); i++ }
                c == '"' -> quoted = !quoted
                c == ',' && !quoted -> { out.add(cur.toString()); cur.clear() }
                else -> cur.append(c) }; i++ }
        out.add(cur.toString()); return out
    }
    @Composable
    private fun LoginDialog(login: Login?, onDismiss: () -> Unit, onDelete: (() -> Unit)? = null,
                            onSave: (String, String, String) -> Unit) {
        var origin by remember(login) { mutableStateOf(login?.origin ?: "https://") }
        var user by remember(login) { mutableStateOf(login?.username ?: "") }
        var pass by remember(login) { mutableStateOf(login?.password ?: "") }
        var show by remember { mutableStateOf(false) }
        AlertDialog(onDismissRequest = onDismiss,
            title = { Text(if (login == null) "添加密码" else "编辑密码") },
            text = { Column {
                OutlinedTextField(origin, { origin = it }, label = { Text("网站") }, singleLine = true)
                OutlinedTextField(user, { user = it }, label = { Text("用户名") }, singleLine = true)
                OutlinedTextField(pass, { pass = it }, label = { Text("密码") }, singleLine = true,
                    visualTransformation = if (show) VisualTransformation.None else PasswordVisualTransformation(),
                    trailingIcon = { TextButton(onClick = { show = !show }) { Text(if (show) "隐藏" else "显示") } })
            } },
            confirmButton = { Button(onClick = { onSave(origin.trim(), user, pass) },
                enabled = origin.isNotBlank() && pass.isNotEmpty()) { Text("保存") } },
            dismissButton = { Row {
                if (onDelete != null) TextButton(onClick = onDelete) { Text("删除") }
                TextButton(onClick = onDismiss) { Text("取消") }
            } })
    }
}

private val PlusIcon: ImageVector =
    ImageVector.Builder(name = "EllaPlus", defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
        .apply {
            path(fill = SolidColor(Color.Black), stroke = SolidColor(Color.Black), strokeLineWidth = 2f, strokeLineCap = StrokeCap.Round) {
                moveTo(12f, 5f)
                verticalLineTo(19f)
                moveTo(5f, 12f)
                horizontalLineTo(19f)
            }
        }
        .build()
