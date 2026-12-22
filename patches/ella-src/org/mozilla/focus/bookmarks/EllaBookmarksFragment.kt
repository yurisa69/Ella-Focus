/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.bookmarks

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import androidx.lifecycle.lifecycleScope
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.mozilla.focus.ext.components
import org.mozilla.focus.settings.BaseComposeFragment
import org.mozilla.focus.state.AppAction

/**
 * Ella 书签页：文件夹树导航、全局搜索、多选批量、六种排序、手动拖动排序、
 * HTML 导入 / 导出。文案硬编码中文（与扩展页用资源不同，这里不新增字符串资源，
 * 标题走基类 titleText）。
 *
 * 数据层是同步 API，全部在 IO 调度调用；书签独立存本地数据库，
 * 一键清除浏览数据不会删书签（副标题已向用户写清）。
 */
class EllaBookmarksFragment : BaseComposeFragment() {

    override val titleText: String = "书签"

    private val snackbarHostState = SnackbarHostState()

    // 导航 / 选择 / 搜索状态放 Fragment 字段，系统返回键回调与 Compose 共用。
    private var currentFolderId by mutableStateOf(EllaBookmarkStorage.ROOT_ID)
    private var searchQuery by mutableStateOf("")
    private var selection by mutableStateOf<Set<Long>>(emptySet())
    private var sort by mutableStateOf(EllaBookmarkSort.MANUAL)
    private var refreshTick by mutableStateOf(0)
    private var importResult by mutableStateOf<EllaBookmarkImportResult?>(null)
    private var importTargetName by mutableStateOf("全部书签")

    private val exportLauncher =
        registerForActivityResult(
            ActivityResultContracts.CreateDocument("text/html"),
        ) { uri -> if (uri != null) exportTo(uri) }

    private val importLauncher =
        registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (uri != null) importFrom(uri)
        }

    private val backCallback =
        object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (handleInternalBack()) return
                // 已在顶层且无选择 / 搜索：放行给系统（退出书签页）。
                isEnabled = false
                activity?.onBackPressedDispatcher?.onBackPressed()
                isEnabled = true
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val saved =
            requireContext()
                .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                .getString(PREF_KEY_SORT, null)
        sort =
            EllaBookmarkSort.entries.firstOrNull { it.name == saved }
                ?: EllaBookmarkSort.MANUAL
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        requireActivity()
            .onBackPressedDispatcher
            .addCallback(viewLifecycleOwner, backCallback)
    }

    /** 返回 true 表示已在页内消费（退选择 / 退搜索 / 上一级文件夹）。 */
    private fun handleInternalBack(): Boolean =
        when {
            selection.isNotEmpty() -> {
                selection = emptySet()
                true
            }
            searchQuery.isNotEmpty() -> {
                searchQuery = ""
                true
            }
            currentFolderId != EllaBookmarkStorage.ROOT_ID -> {
                // 上一级由面包屑路径推导，路径在 Content 加载后回写到 lastKnownPath。
                val parent =
                    lastKnownPath.dropLast(1).lastOrNull()?.id
                        ?: EllaBookmarkStorage.ROOT_ID
                currentFolderId = parent
                true
            }
            else -> false
        }

    private var lastKnownPath: List<EllaBookmarkNode> = emptyList()

    private fun storage(): EllaBookmarkStorage = requireContext().components.bookmarkStorage

    private fun refresh() {
        refreshTick++
    }

    private fun toast(message: String) {
        Toast.makeText(requireContext(), message, Toast.LENGTH_LONG).show()
    }

    /** IO 执行数据层操作，成功后刷新列表，失败 Toast 原因。 */
    private fun runOp(
        successMessage: String? = null,
        block: (EllaBookmarkStorage) -> Unit,
    ) {
        lifecycleScope.launch {
            val result =
                withContext(Dispatchers.IO) {
                    runCatching { block(storage()) }
                }
            result
                .onSuccess {
                    refresh()
                    if (successMessage != null) toast(successMessage)
                }
                .onFailure { error ->
                    toast(error.message ?: "操作失败")
                }
        }
    }

    private fun applySort(newSort: EllaBookmarkSort) {
        sort = newSort
        requireContext()
            .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(PREF_KEY_SORT, newSort.name)
            .apply()
    }

    // ---- 打开书签 ----

    private fun openBookmark(node: EllaBookmarkNode, newTab: Boolean) {
        val url = node.url ?: return
        lifecycleScope.launch(Dispatchers.IO) {
            runCatching { storage().markOpened(node.id) }
        }
        val components = requireContext().components
        if (newTab) {
            val tabId =
                components.tabsUseCases.addTab(
                    url = url,
                    selectTab = true,
                    private = true,
                )
            components.appStore.dispatch(AppAction.OpenTab(tabId))
            return
        }
        val currentTabId = components.store.state.selectedTabId
        if (currentTabId != null) {
            components.sessionUseCases.loadUrl(url, currentTabId)
            components.appStore.dispatch(AppAction.OpenTab(currentTabId))
        } else {
            val tabId =
                components.tabsUseCases.addTab(
                    url = url,
                    selectTab = true,
                    private = true,
                )
            components.appStore.dispatch(AppAction.OpenTab(tabId))
        }
    }

    private fun copyUrl(node: EllaBookmarkNode) {
        val url = node.url ?: return
        val clipboard =
            requireContext().getSystemService(Context.CLIPBOARD_SERVICE)
                as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText("书签网址", url))
        toast("网址已复制")
    }

    private fun shareBookmark(node: EllaBookmarkNode) {
        val url = node.url ?: return
        val intent =
            Intent(Intent.ACTION_SEND).apply {
                type = "text/plain"
                putExtra(Intent.EXTRA_SUBJECT, node.title)
                putExtra(Intent.EXTRA_TEXT, url)
            }
        startActivity(Intent.createChooser(intent, "分享书签"))
    }

    // ---- 删除与撤销 ----

    /**
     * 删除一组节点（含子树）并弹 Snackbar 撤销。删除前在 IO 里快照整棵子树，
     * 撤销时按父先子后重建（新 id，原位置尽量还原）。
     */
    private fun deleteWithUndo(ids: List<Long>, label: String) {
        lifecycleScope.launch {
            val snapshot =
                withContext(Dispatchers.IO) {
                    runCatching {
                        val store = storage()
                        val all = store.getAllNodes()
                        val byId = all.associateBy { it.id }
                        val childrenByParent = all.groupBy { it.parentId }
                        val collected = mutableListOf<EllaBookmarkNode>()
                        val stack = ids.toMutableList()
                        val seen = mutableSetOf<Long>()
                        while (stack.isNotEmpty()) {
                            val id = stack.removeAt(stack.lastIndex)
                            if (!seen.add(id)) continue
                            val node = byId[id] ?: continue
                            if (node.id == EllaBookmarkStorage.ROOT_ID) continue
                            collected.add(node)
                            childrenByParent[id]?.forEach { stack.add(it.id) }
                        }
                        val deleted = store.deleteNodes(ids)
                        Pair(collected, deleted)
                    }
                }
            snapshot
                .onSuccess { (nodes, deleted) ->
                    selection = emptySet()
                    refresh()
                    if (deleted == 0) return@onSuccess
                    val result =
                        snackbarHostState.showSnackbar(
                            message = "已删除$label（共 $deleted 项）",
                            actionLabel = "撤销",
                            duration = SnackbarDuration.Long,
                        )
                    if (result == SnackbarResult.ActionPerformed) {
                        restoreSnapshot(nodes)
                    }
                }
                .onFailure { error -> toast(error.message ?: "删除失败") }
        }
    }

    private fun restoreSnapshot(nodes: List<EllaBookmarkNode>) {
        runOp(successMessage = "已恢复") { store ->
            val idMap = mutableMapOf<Long, Long>()
            // 父节点先于子节点：按路径深度排序（用 parentId 链估算）。
            val byId = nodes.associateBy { it.id }
            fun depth(node: EllaBookmarkNode): Int {
                var count = 0
                var current = node
                val seen = mutableSetOf<Long>()
                while (seen.add(current.id)) {
                    val parentId = current.parentId ?: break
                    val parent = byId[parentId] ?: break
                    count++
                    current = parent
                }
                return count
            }
            val ordered =
                nodes.sortedWith(compareBy({ depth(it) }, { it.position }, { it.id }))
            for (node in ordered) {
                val parentId =
                    node.parentId?.let { idMap[it] ?: it }
                        ?.takeIf { store.getNode(it)?.isFolder == true }
                        ?: EllaBookmarkStorage.ROOT_ID
                val newId =
                    if (node.isFolder) {
                        store.createFolder(parentId, node.title)
                    } else {
                        store.addBookmark(parentId, node.title, node.url.orEmpty())
                    }
                idMap[node.id] = newId
                runCatching { store.moveNode(newId, parentId, node.position) }
            }
        }
    }

    // ---- 导入 / 导出 / 清空 ----

    private fun startExport() {
        val date =
            SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
        exportLauncher.launch("ella-bookmarks-$date.html")
    }

    private fun exportTo(uri: Uri) {
        lifecycleScope.launch {
            val result =
                withContext(Dispatchers.IO) {
                    runCatching {
                        val html = EllaBookmarksHtml.export(storage())
                        val stream =
                            requireContext().contentResolver.openOutputStream(uri, "wt")
                                ?: error("无法打开导出文件")
                        stream.use { it.write(html.toByteArray(Charsets.UTF_8)) }
                        storage().counts()
                    }
                }
            result
                .onSuccess { counts ->
                    toast("已导出 ${counts.bookmarks} 个书签、${counts.folders} 个文件夹")
                }
                .onFailure { error -> toast("导出失败：${error.message ?: "未知错误"}") }
        }
    }

    private fun startImport() {
        importTargetName =
            lastKnownPath.lastOrNull()?.title ?: "全部书签"
        importLauncher.launch(arrayOf("*/*"))
    }

    private fun importFrom(uri: Uri) {
        val targetId = currentFolderId
        lifecycleScope.launch {
            val result =
                withContext(Dispatchers.IO) {
                    runCatching {
                        val stream =
                            requireContext().contentResolver.openInputStream(uri)
                                ?: error("无法打开导入文件")
                        stream.use {
                            EllaBookmarksHtml.import(storage(), it, targetId)
                        }
                    }
                }
            result
                .onSuccess { import ->
                    refresh()
                    importResult = import
                }
                .onFailure { error ->
                    toast("导入失败：${error.message ?: "文件格式不支持"}")
                }
        }
    }

    private fun undoImport(batchId: Long) {
        importResult = null
        runOp(successMessage = "已撤销导入") { store ->
            store.undoImport(batchId)
        }
    }

    // ---- 界面 ----

    private data class UiData(
        val children: List<EllaBookmarkNode>,
        val childCounts: Map<Long, Int>,
        val path: List<EllaBookmarkNode>,
        val counts: EllaBookmarkCounts,
        val folders: List<EllaFolderChoice>,
        val searchResults: List<EllaBookmarkNode>,
        val searchPaths: Map<Long, String>,
        val allNodes: List<EllaBookmarkNode>,
        val currentFolderMissing: Boolean,
    )

    private sealed interface EditTarget {
        data class AddBookmark(val parentId: Long) : EditTarget
        data class EditBookmark(val node: EllaBookmarkNode) : EditTarget
        data class AddFolder(val parentId: Long) : EditTarget
        data class RenameFolder(val node: EllaBookmarkNode) : EditTarget
    }

    @Composable
    override fun Content() {
        var data by remember { mutableStateOf<UiData?>(null) }
        var editTarget by remember { mutableStateOf<EditTarget?>(null) }
        var editFolderId by remember { mutableStateOf(EllaBookmarkStorage.ROOT_ID) }
        var pickingForEdit by remember { mutableStateOf(false) }
        var moveTargets by remember { mutableStateOf<List<EllaBookmarkNode>?>(null) }
        var deleteConfirm by remember { mutableStateOf<List<EllaBookmarkNode>?>(null) }
        var clearStep by remember { mutableStateOf(0) }

        LaunchedEffect(currentFolderId, sort, searchQuery, refreshTick) {
            val folderId = currentFolderId
            val query = searchQuery
            val currentSort = sort
            val loaded =
                withContext(Dispatchers.IO) {
                    runCatching { loadData(folderId, query, currentSort) }.getOrNull()
                }
            if (loaded != null) {
                data = loaded
                lastKnownPath = loaded.path
                if (loaded.currentFolderMissing) {
                    currentFolderId = EllaBookmarkStorage.ROOT_ID
                }
            }
        }

        val ui = data
        Box(modifier = Modifier.fillMaxSize()) {
            Column(modifier = Modifier.fillMaxSize()) {
                Header(
                    counts = ui?.counts,
                    onSortSelected = { applySort(it) },
                    onAddBookmark = {
                        editFolderId = currentFolderId
                        editTarget = EditTarget.AddBookmark(currentFolderId)
                    },
                    onAddFolder = {
                        editTarget = EditTarget.AddFolder(currentFolderId)
                    },
                    onImport = { startImport() },
                    onExport = { startExport() },
                    onClearAll = { clearStep = 1 },
                )
                if (selection.isNotEmpty()) {
                    SelectionBar(
                        selectedCount = selection.size,
                        visibleNodes = visibleNodes(ui),
                        onSelectAll = {
                            selection = visibleNodes(ui).map { it.id }.toSet()
                        },
                        onMove = {
                            moveTargets =
                                ui?.allNodes?.filter { it.id in selection }
                        },
                        onDelete = {
                            deleteConfirm =
                                ui?.allNodes?.filter { it.id in selection }
                        },
                        onCancel = { selection = emptySet() },
                    )
                } else if (searchQuery.isEmpty()) {
                    Breadcrumb(
                        path = ui?.path.orEmpty(),
                        onNavigate = { folderId ->
                            selection = emptySet()
                            currentFolderId = folderId
                        },
                    )
                }
                Box(modifier = Modifier.weight(1f)) {
                when {
                    ui == null -> {
                        Box(
                            modifier = Modifier.fillMaxSize(),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text("加载中…", color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    searchQuery.isNotEmpty() && ui.searchResults.isEmpty() -> {
                        EmptyState(
                            title = "没有找到「$searchQuery」",
                            subtitle = "换个关键词试试，标题和网址都能搜",
                            showImport = false,
                            onImport = {},
                            onAdd = {},
                        )
                    }
                    searchQuery.isEmpty() && ui.counts.total == 0 -> {
                        EmptyState(
                            title = "还没有书签",
                            subtitle = "导入浏览器导出的书签文件，或手动添加第一个",
                            showImport = true,
                            onImport = { startImport() },
                            onAdd = {
                                editFolderId = EllaBookmarkStorage.ROOT_ID
                                editTarget =
                                    EditTarget.AddBookmark(EllaBookmarkStorage.ROOT_ID)
                            },
                        )
                    }
                    searchQuery.isEmpty() && ui.children.isEmpty() -> {
                        EmptyState(
                            title = "这个文件夹是空的",
                            subtitle = "点右上角 ＋ 添加书签或子文件夹",
                            showImport = false,
                            onImport = {},
                            onAdd = {},
                        )
                    }
                    else -> {
                        NodeList(
                            nodes = visibleNodes(ui),
                            ui = ui,
                            searching = searchQuery.isNotEmpty(),
                            onOpenFolder = { node ->
                                searchQuery = ""
                                selection = emptySet()
                                currentFolderId = node.id
                            },
                            onOpenBookmark = { node -> openBookmark(node, false) },
                            onMenuAction = { node, action ->
                                handleMenuAction(
                                    node = node,
                                    action = action,
                                    onEdit = {
                                        editFolderId =
                                            node.parentId
                                                ?: EllaBookmarkStorage.ROOT_ID
                                        editTarget = EditTarget.EditBookmark(node)
                                    },
                                    onRename = {
                                        editTarget = EditTarget.RenameFolder(node)
                                    },
                                    onAddSubFolder = {
                                        editTarget = EditTarget.AddFolder(node.id)
                                    },
                                    onMove = { moveTargets = listOf(node) },
                                    onDelete = { deleteConfirm = listOf(node) },
                                )
                            },
                        )
                    }
                }
                }
            }
            SnackbarHost(
                hostState = snackbarHostState,
                modifier =
                    Modifier.align(Alignment.BottomCenter).padding(16.dp),
            )
        }

        // ---- 对话框 ----
        when (val target = editTarget) {
            is EditTarget.AddBookmark -> {
                EllaBookmarkEditDialog(
                    title = "新增书签",
                    initialTitle = "",
                    initialUrl = "",
                    folderName = folderNameOf(ui, editFolderId),
                    onPickFolder = { pickingForEdit = true },
                    onDismiss = { editTarget = null },
                    onSave = { title, url ->
                        editTarget = null
                        runOp(successMessage = "书签已添加") { store ->
                            store.addBookmark(editFolderId, title, url)
                        }
                    },
                )
            }
            is EditTarget.EditBookmark -> {
                EllaBookmarkEditDialog(
                    title = "编辑书签",
                    initialTitle = target.node.title,
                    initialUrl = target.node.url.orEmpty(),
                    folderName = folderNameOf(ui, editFolderId),
                    onPickFolder = { pickingForEdit = true },
                    onDismiss = { editTarget = null },
                    onSave = { title, url ->
                        editTarget = null
                        val nodeId = target.node.id
                        val parentId = target.node.parentId
                        runOp(successMessage = "书签已保存") { store ->
                            store.updateBookmark(nodeId, title, url)
                            if (parentId != editFolderId) {
                                store.moveNode(nodeId, editFolderId)
                            }
                        }
                    },
                )
            }
            is EditTarget.AddFolder -> {
                EllaFolderNameDialog(
                    title = "新建文件夹",
                    initialName = "",
                    confirmLabel = "新建",
                    onDismiss = { editTarget = null },
                    onSave = { name ->
                        editTarget = null
                        runOp(successMessage = "文件夹已新建") { store ->
                            store.createFolder(target.parentId, name)
                        }
                    },
                )
            }
            is EditTarget.RenameFolder -> {
                EllaFolderNameDialog(
                    title = "重命名文件夹",
                    initialName = target.node.title,
                    confirmLabel = "保存",
                    onDismiss = { editTarget = null },
                    onSave = { name ->
                        editTarget = null
                        runOp(successMessage = "已重命名") { store ->
                            store.renameNode(target.node.id, name)
                        }
                    },
                )
            }
            null -> Unit
        }

        if (pickingForEdit && ui != null) {
            EllaFolderPickerDialog(
                title = "选择文件夹",
                folders = ui.folders,
                excludedIds = emptySet(),
                initialSelectedId = editFolderId,
                confirmLabel = "选择",
                onDismiss = { pickingForEdit = false },
                onPick = { folderId ->
                    editFolderId = folderId
                    pickingForEdit = false
                },
                onCreateFolder = { parentId, name ->
                    pickingForEdit = false
                    lifecycleScope.launch {
                        val created =
                            withContext(Dispatchers.IO) {
                                runCatching { storage().createFolder(parentId, name) }
                            }
                        created
                            .onSuccess { newId ->
                                editFolderId = newId
                                refresh()
                            }
                            .onFailure { error ->
                                toast(error.message ?: "新建文件夹失败")
                            }
                    }
                },
            )
        }

        val moving = moveTargets
        if (moving != null && ui != null) {
            EllaFolderPickerDialog(
                title =
                    if (moving.size == 1) {
                        "移动「${moving.first().title}」到"
                    } else {
                        "移动 ${moving.size} 项到"
                    },
                folders = ui.folders,
                excludedIds = excludedFolderIds(ui, moving),
                initialSelectedId =
                    moving.firstOrNull()?.parentId ?: EllaBookmarkStorage.ROOT_ID,
                confirmLabel = "移动到这里",
                onDismiss = { moveTargets = null },
                onPick = { folderId ->
                    moveTargets = null
                    val ids = moving.map { it.id }
                    selection = emptySet()
                    runOp(successMessage = "已移动") { store ->
                        store.moveNodes(ids, folderId)
                    }
                },
                onCreateFolder = { parentId, name ->
                    moveTargets = null
                    val ids = moving.map { it.id }
                    selection = emptySet()
                    runOp(successMessage = "已移动到新文件夹") { store ->
                        val newId = store.createFolder(parentId, name)
                        store.moveNodes(ids, newId)
                    }
                },
            )
        }

        val deleting = deleteConfirm
        if (deleting != null && ui != null) {
            val stats = subtreeStats(ui, deleting)
            val single = deleting.singleOrNull()
            when {
                single != null && single.isBookmark -> {
                    // 单个书签不弹确认，直接删并给撤销（菜单已走到这里时兜底）。
                    LaunchedEffect(single.id) {
                        deleteConfirm = null
                        deleteWithUndo(listOf(single.id), "书签")
                    }
                }
                else -> {
                    EllaConfirmDialog(
                        title =
                            if (single != null) {
                                "删除文件夹「${single.title}」？"
                            } else {
                                "删除选中的 ${deleting.size} 项？"
                            },
                        text =
                            "将删除 ${stats.first} 个书签和 ${stats.second} 个文件夹" +
                                "（含子文件夹里的内容），删除后可短暂撤销。",
                        confirmLabel = "删除",
                        onDismiss = { deleteConfirm = null },
                        onConfirm = {
                            deleteConfirm = null
                            deleteWithUndo(
                                deleting.map { it.id },
                                if (single != null) "文件夹" else "所选项",
                            )
                        },
                    )
                }
            }
        }

        if (clearStep == 1) {
            EllaConfirmDialog(
                title = "清空全部书签？",
                text =
                    "将删除全部 ${ui?.counts?.bookmarks ?: 0} 个书签和 " +
                        "${ui?.counts?.folders ?: 0} 个文件夹。",
                confirmLabel = "继续",
                onDismiss = { clearStep = 0 },
                onConfirm = { clearStep = 2 },
            )
        } else if (clearStep == 2) {
            EllaConfirmDialog(
                title = "再次确认清空",
                text = "清空后无法恢复（除非你已导出备份）。确定要清空全部书签吗？",
                confirmLabel = "清空全部",
                onDismiss = { clearStep = 0 },
                onConfirm = {
                    clearStep = 0
                    selection = emptySet()
                    searchQuery = ""
                    currentFolderId = EllaBookmarkStorage.ROOT_ID
                    runOp(successMessage = "已清空全部书签") { store ->
                        store.clearAll()
                    }
                },
            )
        }

        importResult?.let { result ->
            EllaConfirmDialog(
                title = "导入完成",
                text =
                    "导入到「$importTargetName」：新增 ${result.addedBookmarks} 个书签、" +
                        "${result.addedFolders} 个文件夹；合并已有文件夹 " +
                        "${result.reusedFolders} 个；重复跳过 " +
                        "${result.duplicateBookmarks} 个；无效条目 " +
                        "${result.invalidEntries} 个。",
                confirmLabel = if (result.batchId != null) "撤销导入" else "知道了",
                dismissLabel = "完成",
                confirmIsDestructive = false,
                onDismiss = { importResult = null },
                onConfirm = {
                    val batchId = result.batchId
                    if (batchId != null) {
                        undoImport(batchId)
                    } else {
                        importResult = null
                    }
                },
            )
        }
    }

    private fun visibleNodes(ui: UiData?): List<EllaBookmarkNode> =
        when {
            ui == null -> emptyList()
            searchQuery.isNotEmpty() -> ui.searchResults
            else -> ui.children
        }

    private fun folderNameOf(ui: UiData?, folderId: Long): String =
        if (folderId == EllaBookmarkStorage.ROOT_ID) {
            "全部书签（顶层）"
        } else {
            ui?.folders?.firstOrNull { it.id == folderId }?.path
                ?: ui?.path?.lastOrNull { it.id == folderId }?.title
                ?: "全部书签（顶层）"
        }

    /** 移动时不可选的文件夹：被移动文件夹自身与它的全部子文件夹。 */
    private fun excludedFolderIds(
        ui: UiData,
        moving: List<EllaBookmarkNode>,
    ): Set<Long> {
        val childrenByParent = ui.allNodes.groupBy { it.parentId }
        val excluded = mutableSetOf<Long>()
        val stack = moving.filter { it.isFolder }.map { it.id }.toMutableList()
        while (stack.isNotEmpty()) {
            val id = stack.removeAt(stack.lastIndex)
            if (!excluded.add(id)) continue
            childrenByParent[id]
                ?.filter { it.isFolder }
                ?.forEach { stack.add(it.id) }
        }
        return excluded
    }

    /** 子树统计：书签数 to 文件夹数（含被选节点本身，父子同选只算一次）。 */
    private fun subtreeStats(
        ui: UiData,
        roots: List<EllaBookmarkNode>,
    ): Pair<Int, Int> {
        val childrenByParent = ui.allNodes.groupBy { it.parentId }
        val seen = mutableSetOf<Long>()
        var bookmarks = 0
        var folders = 0
        val stack = roots.map { it.id }.toMutableList()
        val byId = ui.allNodes.associateBy { it.id }
        while (stack.isNotEmpty()) {
            val id = stack.removeAt(stack.lastIndex)
            if (!seen.add(id)) continue
            val node = byId[id] ?: continue
            if (node.isFolder) folders++ else bookmarks++
            childrenByParent[id]?.forEach { stack.add(it.id) }
        }
        return bookmarks to folders
    }

    private enum class MenuAction {
        OPEN,
        OPEN_NEW_TAB,
        EDIT,
        RENAME,
        ADD_SUB_FOLDER,
        MOVE,
        COPY_URL,
        SHARE,
        DELETE,
    }

    private fun handleMenuAction(
        node: EllaBookmarkNode,
        action: MenuAction,
        onEdit: () -> Unit,
        onRename: () -> Unit,
        onAddSubFolder: () -> Unit,
        onMove: () -> Unit,
        onDelete: () -> Unit,
    ) {
        when (action) {
            MenuAction.OPEN ->
                if (node.isFolder) {
                    searchQuery = ""
                    selection = emptySet()
                    currentFolderId = node.id
                } else {
                    openBookmark(node, false)
                }
            MenuAction.OPEN_NEW_TAB -> openBookmark(node, true)
            MenuAction.EDIT -> onEdit()
            MenuAction.RENAME -> onRename()
            MenuAction.ADD_SUB_FOLDER -> onAddSubFolder()
            MenuAction.MOVE -> onMove()
            MenuAction.COPY_URL -> copyUrl(node)
            MenuAction.SHARE -> shareBookmark(node)
            MenuAction.DELETE ->
                if (node.isBookmark) {
                    deleteWithUndo(listOf(node.id), "书签")
                } else {
                    onDelete()
                }
        }
    }

    // ---- 数据加载（IO） ----

    private fun loadData(
        folderId: Long,
        query: String,
        currentSort: EllaBookmarkSort,
    ): UiData {
        val store = storage()
        val missing =
            folderId != EllaBookmarkStorage.ROOT_ID &&
                store.getNode(folderId)?.isFolder != true
        val effectiveFolderId =
            if (missing) EllaBookmarkStorage.ROOT_ID else folderId
        val children = store.getChildren(effectiveFolderId, currentSort)
        val childCounts =
            children
                .filter { it.isFolder }
                .associate { it.id to store.childCount(it.id) }
        val path =
            if (effectiveFolderId == EllaBookmarkStorage.ROOT_ID) {
                emptyList()
            } else {
                store.getPath(effectiveFolderId)
            }
        val allNodes = store.getAllNodes()
        val searchResults =
            if (query.isBlank()) emptyList() else store.search(query)
        val searchPaths =
            searchResults.associate { node ->
                val nodePath = store.getPath(node.id).dropLast(1)
                node.id to
                    if (nodePath.isEmpty()) {
                        "全部书签"
                    } else {
                        "全部书签 / " + nodePath.joinToString(" / ") { it.title }
                    }
            }
        return UiData(
            children = children,
            childCounts = childCounts,
            path = path,
            counts = store.counts(),
            folders = folderChoices(allNodes),
            searchResults = searchResults,
            searchPaths = searchPaths,
            allNodes = allNodes,
            currentFolderMissing = missing,
        )
    }

    /** 全部文件夹按树形 DFS 展开（手动顺序），供选择器缩进显示。 */
    private fun folderChoices(
        allNodes: List<EllaBookmarkNode>,
    ): List<EllaFolderChoice> {
        val childrenByParent =
            allNodes
                .groupBy { it.parentId }
                .mapValues { (_, children) ->
                    children.sortedWith(compareBy({ it.position }, { it.id }))
                }
        val result = mutableListOf<EllaFolderChoice>()
        fun walk(parentId: Long, depth: Int, parentPath: String) {
            childrenByParent[parentId]
                ?.filter { it.isFolder }
                ?.forEach { folder ->
                    val path =
                        if (parentPath.isEmpty()) {
                            folder.title
                        } else {
                            "$parentPath / ${folder.title}"
                        }
                    result.add(
                        EllaFolderChoice(
                            id = folder.id,
                            name = folder.title,
                            depth = depth,
                            path = path,
                        ),
                    )
                    walk(folder.id, depth + 1, path)
                }
        }
        walk(EllaBookmarkStorage.ROOT_ID, 1, "")
        return result
    }

    // ---- 顶部区域 ----

    @Composable
    private fun Header(
        counts: EllaBookmarkCounts?,
        onSortSelected: (EllaBookmarkSort) -> Unit,
        onAddBookmark: () -> Unit,
        onAddFolder: () -> Unit,
        onImport: () -> Unit,
        onExport: () -> Unit,
        onClearAll: () -> Unit,
    ) {
        var addMenuOpen by remember { mutableStateOf(false) }
        var sortMenuOpen by remember { mutableStateOf(false) }
        var overflowOpen by remember { mutableStateOf(false) }

        Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Text(
                text = "书签保存在本机，一键清除浏览数据不会删除书签",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(top = 4.dp),
            )
            if (counts != null) {
                Text(
                    text = "共 ${counts.bookmarks} 个书签 · ${counts.folders} 个文件夹",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Row(
                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                OutlinedTextField(
                    value = searchQuery,
                    onValueChange = { searchQuery = it },
                    placeholder = { Text("搜索全部书签") },
                    singleLine = true,
                    trailingIcon =
                        if (searchQuery.isNotEmpty()) {
                            {
                                TextButton(onClick = { searchQuery = "" }) {
                                    Text("清除")
                                }
                            }
                        } else {
                            null
                        },
                    modifier = Modifier.weight(1f),
                )
                Box {
                    TextButton(onClick = { sortMenuOpen = true }) {
                        Text("排序", fontSize = 15.sp)
                    }
                    DropdownMenu(
                        expanded = sortMenuOpen,
                        onDismissRequest = { sortMenuOpen = false },
                    ) {
                        sortLabels.forEach { (value, label) ->
                            DropdownMenuItem(
                                text = {
                                    Text(
                                        if (sort == value) "✓ $label" else "　$label",
                                    )
                                },
                                onClick = {
                                    sortMenuOpen = false
                                    onSortSelected(value)
                                },
                            )
                        }
                    }
                }
                Box {
                    TextButton(onClick = { addMenuOpen = true }) {
                        Text("＋", fontSize = 20.sp)
                    }
                    DropdownMenu(
                        expanded = addMenuOpen,
                        onDismissRequest = { addMenuOpen = false },
                    ) {
                        DropdownMenuItem(
                            text = { Text("新增书签") },
                            onClick = {
                                addMenuOpen = false
                                onAddBookmark()
                            },
                        )
                        DropdownMenuItem(
                            text = { Text("新建文件夹") },
                            onClick = {
                                addMenuOpen = false
                                onAddFolder()
                            },
                        )
                    }
                }
                Box {
                    TextButton(onClick = { overflowOpen = true }) {
                        Text("⋮", fontSize = 20.sp)
                    }
                    DropdownMenu(
                        expanded = overflowOpen,
                        onDismissRequest = { overflowOpen = false },
                    ) {
                        DropdownMenuItem(
                            text = { Text("导入书签") },
                            onClick = {
                                overflowOpen = false
                                onImport()
                            },
                        )
                        DropdownMenuItem(
                            text = { Text("导出书签") },
                            onClick = {
                                overflowOpen = false
                                onExport()
                            },
                        )
                        HorizontalDivider()
                        DropdownMenuItem(
                            text = {
                                Text(
                                    "清空全部书签",
                                    color = MaterialTheme.colorScheme.error,
                                )
                            },
                            onClick = {
                                overflowOpen = false
                                onClearAll()
                            },
                        )
                    }
                }
            }
        }
    }

    @Composable
    private fun Breadcrumb(
        path: List<EllaBookmarkNode>,
        onNavigate: (Long) -> Unit,
    ) {
        Row(
            modifier =
                Modifier.fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "全部书签",
                style = MaterialTheme.typography.bodyMedium,
                fontWeight =
                    if (path.isEmpty()) FontWeight.SemiBold else FontWeight.Normal,
                color =
                    if (path.isEmpty()) {
                        MaterialTheme.colorScheme.onSurface
                    } else {
                        MaterialTheme.colorScheme.primary
                    },
                modifier =
                    Modifier.clickable {
                        onNavigate(EllaBookmarkStorage.ROOT_ID)
                    }.padding(vertical = 6.dp),
            )
            path.forEachIndexed { index, node ->
                Text(
                    text = "  ›  ",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                val isLast = index == path.lastIndex
                Text(
                    text = node.title,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight =
                        if (isLast) FontWeight.SemiBold else FontWeight.Normal,
                    color =
                        if (isLast) {
                            MaterialTheme.colorScheme.onSurface
                        } else {
                            MaterialTheme.colorScheme.primary
                        },
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier =
                        Modifier.clickable { onNavigate(node.id) }
                            .padding(vertical = 6.dp),
                )
            }
        }
    }

    @Composable
    private fun SelectionBar(
        selectedCount: Int,
        visibleNodes: List<EllaBookmarkNode>,
        onSelectAll: () -> Unit,
        onMove: () -> Unit,
        onDelete: () -> Unit,
        onCancel: () -> Unit,
    ) {
        Row(
            modifier =
                Modifier.fillMaxWidth()
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .padding(horizontal = 8.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onCancel) { Text("✕") }
            Text(
                text = "已选 $selectedCount 项",
                style = MaterialTheme.typography.bodyLarge,
                fontWeight = FontWeight.SemiBold,
            )
            Spacer(Modifier.weight(1f))
            TextButton(
                onClick = onSelectAll,
                enabled = visibleNodes.isNotEmpty(),
            ) {
                Text("全选")
            }
            TextButton(onClick = onMove) { Text("移动") }
            TextButton(onClick = onDelete) {
                Text("删除", color = MaterialTheme.colorScheme.error)
            }
        }
    }

    @Composable
    private fun EmptyState(
        title: String,
        subtitle: String,
        showImport: Boolean,
        onImport: () -> Unit,
        onAdd: () -> Unit,
    ) {
        Column(
            modifier = Modifier.fillMaxSize().padding(32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Spacer(Modifier.height(64.dp))
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            Spacer(Modifier.height(8.dp))
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (showImport) {
                Spacer(Modifier.height(24.dp))
                Button(onClick = onImport) { Text("导入书签") }
                Spacer(Modifier.height(8.dp))
                TextButton(onClick = onAdd) { Text("手动新增书签") }
            }
        }
    }

    // ---- 列表 ----

    @OptIn(ExperimentalFoundationApi::class)
    @Composable
    private fun NodeList(
        nodes: List<EllaBookmarkNode>,
        ui: UiData,
        searching: Boolean,
        onOpenFolder: (EllaBookmarkNode) -> Unit,
        onOpenBookmark: (EllaBookmarkNode) -> Unit,
        onMenuAction: (EllaBookmarkNode, MenuAction) -> Unit,
    ) {
        // 手动排序拖动：本地顺序先行，松手后落库。仅手动排序且非搜索、非多选时可拖。
        val draggable =
            sort == EllaBookmarkSort.MANUAL && !searching && selection.isEmpty()
        var localOrder by remember { mutableStateOf(nodes) }
        var draggingId by remember { mutableStateOf<Long?>(null) }
        var dragOffsetY by remember { mutableStateOf(0f) }
        var rowHeightPx by remember { mutableStateOf(1) }

        LaunchedEffect(nodes) {
            if (draggingId == null) localOrder = nodes
        }
        val displayNodes = if (draggable) localOrder else nodes

        LazyColumn(modifier = Modifier.fillMaxSize()) {
            items(displayNodes, key = { it.id }) { node ->
                val isDragging = draggingId == node.id
                NodeRow(
                    node = node,
                    subtitle = subtitleOf(node, ui, searching),
                    selected = node.id in selection,
                    selectionMode = selection.isNotEmpty(),
                    showDragHandle = draggable,
                    modifier =
                        Modifier
                            .zIndex(if (isDragging) 1f else 0f)
                            .offset {
                                IntOffset(
                                    0,
                                    if (isDragging) dragOffsetY.roundToInt() else 0,
                                )
                            }
                            .background(
                                if (isDragging) {
                                    MaterialTheme.colorScheme.surfaceVariant
                                } else {
                                    Color.Transparent
                                },
                            )
                            .onSizeChanged { rowHeightPx = it.height.coerceAtLeast(1) },
                    onClick = {
                        when {
                            selection.isNotEmpty() -> toggleSelection(node.id)
                            node.isFolder -> onOpenFolder(node)
                            else -> onOpenBookmark(node)
                        }
                    },
                    onLongClick = {
                        if (selection.isEmpty()) {
                            selection = setOf(node.id)
                        } else {
                            toggleSelection(node.id)
                        }
                    },
                    onMenuAction = { action -> onMenuAction(node, action) },
                    onDragStart = {
                        draggingId = node.id
                        dragOffsetY = 0f
                    },
                    onDrag = { amount ->
                        dragOffsetY += amount
                        val currentIndex =
                            localOrder.indexOfFirst { it.id == node.id }
                        if (currentIndex >= 0 && rowHeightPx > 0) {
                            val shift =
                                (dragOffsetY / rowHeightPx).roundToInt()
                            if (shift != 0) {
                                // 只在同类型组内换位（文件夹组 / 书签组分开）。
                                val group =
                                    localOrder.filter { it.isFolder == node.isFolder }
                                val groupIndex =
                                    group.indexOfFirst { it.id == node.id }
                                val targetGroupIndex =
                                    (groupIndex + shift)
                                        .coerceIn(0, group.lastIndex)
                                if (targetGroupIndex != groupIndex) {
                                    val reordered = localOrder.toMutableList()
                                    reordered.removeAt(currentIndex)
                                    val targetNode = group[targetGroupIndex]
                                    val insertAt =
                                        reordered.indexOfFirst {
                                            it.id == targetNode.id
                                        } + if (shift > 0) 1 else 0
                                    reordered.add(
                                        insertAt.coerceIn(0, reordered.size),
                                        node,
                                    )
                                    localOrder = reordered
                                    dragOffsetY -=
                                        (targetGroupIndex - groupIndex) *
                                            rowHeightPx.toFloat()
                                }
                            }
                        }
                    },
                    onDragEnd = {
                        val finalIndex =
                            localOrder.indexOfFirst { it.id == node.id }
                        draggingId = null
                        dragOffsetY = 0f
                        if (finalIndex >= 0) {
                            // position 是同文件夹全部子节点的下标；
                            // 显示顺序文件夹在前，故书签要加上文件夹数。
                            val folderCount = localOrder.count { it.isFolder }
                            val position =
                                if (node.isFolder) {
                                    finalIndex
                                } else {
                                    folderCount +
                                        (finalIndex - folderCount)
                                }
                            if (abs(position - node.position) > 0 ||
                                localOrder.map { it.id } != nodes.map { it.id }
                            ) {
                                runOp { store ->
                                    store.reorderNode(node.id, position)
                                }
                            }
                        }
                    },
                )
                HorizontalDivider(
                    modifier = Modifier.padding(start = 72.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant,
                )
            }
            item {
                Spacer(Modifier.height(24.dp))
            }
        }
    }

    private fun toggleSelection(id: Long) {
        selection =
            if (id in selection) selection - id else selection + id
    }

    private fun subtitleOf(
        node: EllaBookmarkNode,
        ui: UiData,
        searching: Boolean,
    ): String =
        when {
            searching -> {
                val path = ui.searchPaths[node.id] ?: "全部书签"
                if (node.isFolder) {
                    "文件夹 · $path"
                } else {
                    "${node.url.orEmpty()} · $path"
                }
            }
            node.isFolder -> {
                val count = ui.childCounts[node.id] ?: 0
                if (count == 0) "空文件夹" else "$count 项"
            }
            else -> node.url.orEmpty()
        }

    @OptIn(ExperimentalFoundationApi::class)
    @Composable
    private fun NodeRow(
        node: EllaBookmarkNode,
        subtitle: String,
        selected: Boolean,
        selectionMode: Boolean,
        showDragHandle: Boolean,
        modifier: Modifier,
        onClick: () -> Unit,
        onLongClick: () -> Unit,
        onMenuAction: (MenuAction) -> Unit,
        onDragStart: () -> Unit,
        onDrag: (Float) -> Unit,
        onDragEnd: () -> Unit,
    ) {
        var menuOpen by remember(node.id) { mutableStateOf(false) }
        Row(
            modifier =
                modifier
                    .fillMaxWidth()
                    .combinedClickable(
                        onClick = onClick,
                        onLongClick = onLongClick,
                    )
                    .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (selectionMode) {
                Checkbox(
                    checked = selected,
                    onCheckedChange = { onClick() },
                )
            } else {
                NodeAvatar(node)
            }
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = node.title.ifBlank { node.url.orEmpty() },
                    style = MaterialTheme.typography.bodyLarge,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            if (showDragHandle) {
                Text(
                    text = "☰",
                    fontSize = 18.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier =
                        Modifier
                            .pointerInput(node.id) {
                                detectVerticalDragGestures(
                                    onDragStart = { onDragStart() },
                                    onDragEnd = { onDragEnd() },
                                    onDragCancel = { onDragEnd() },
                                    onVerticalDrag = { change, amount ->
                                        change.consume()
                                        onDrag(amount)
                                    },
                                )
                            }
                            .padding(horizontal = 10.dp, vertical = 12.dp),
                )
            }
            if (!selectionMode) {
                Box {
                    TextButton(onClick = { menuOpen = true }) {
                        Text("⋮", fontSize = 20.sp)
                    }
                    DropdownMenu(
                        expanded = menuOpen,
                        onDismissRequest = { menuOpen = false },
                    ) {
                        val items =
                            if (node.isFolder) {
                                listOf(
                                    MenuAction.OPEN to "打开",
                                    MenuAction.ADD_SUB_FOLDER to "新建子文件夹",
                                    MenuAction.RENAME to "重命名",
                                    MenuAction.MOVE to "移动",
                                    MenuAction.DELETE to "删除",
                                )
                            } else {
                                listOf(
                                    MenuAction.OPEN_NEW_TAB to "在新标签页打开",
                                    MenuAction.EDIT to "编辑",
                                    MenuAction.MOVE to "移动",
                                    MenuAction.COPY_URL to "复制网址",
                                    MenuAction.SHARE to "分享",
                                    MenuAction.DELETE to "删除",
                                )
                            }
                        items.forEach { (action, label) ->
                            DropdownMenuItem(
                                text = {
                                    Text(
                                        label,
                                        color =
                                            if (action == MenuAction.DELETE) {
                                                MaterialTheme.colorScheme.error
                                            } else {
                                                MaterialTheme.colorScheme.onSurface
                                            },
                                    )
                                },
                                onClick = {
                                    menuOpen = false
                                    onMenuAction(action)
                                },
                            )
                        }
                    }
                }
            }
        }
    }

    /** 首字母头像：按域名 / 标题取色，文件夹用文件夹字形。 */
    @Composable
    private fun NodeAvatar(node: EllaBookmarkNode) {
        if (node.isFolder) {
            Box(
                modifier =
                    Modifier.size(40.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(MaterialTheme.colorScheme.primaryContainer),
                contentAlignment = Alignment.Center,
            ) {
                Text(text = "📁", fontSize = 20.sp)
            }
            return
        }
        val host =
            node.url
                ?.substringAfter("://", "")
                ?.substringBefore("/")
                ?.substringBefore(":")
                ?.removePrefix("www.")
                .orEmpty()
        val letter =
            (host.firstOrNull() ?: node.title.firstOrNull() ?: '?')
                .uppercaseChar()
                .toString()
        val palette =
            listOf(
                Color(0xFF5B5BD6), Color(0xFF0B8043), Color(0xFFB06000),
                Color(0xFFA50E0E), Color(0xFF007B83), Color(0xFF9334E6),
                Color(0xFFC5221F), Color(0xFF1967D2), Color(0xFF137333),
                Color(0xFF7B1FA2),
            )
        val color =
            palette[abs((host.ifEmpty { node.title }).hashCode()) % palette.size]
        Box(
            modifier =
                Modifier.size(40.dp)
                    .clip(CircleShape)
                    .background(color),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = letter,
                color = Color.White,
                fontWeight = FontWeight.SemiBold,
                fontSize = 17.sp,
            )
        }
    }

    companion object {
        private const val PREFS_NAME = "ella_bookmarks_ui"
        private const val PREF_KEY_SORT = "sort"

        private val sortLabels =
            listOf(
                EllaBookmarkSort.MANUAL to "手动顺序",
                EllaBookmarkSort.NEWEST to "最新添加",
                EllaBookmarkSort.OLDEST to "最早添加",
                EllaBookmarkSort.NAME_ASC to "名称 A-Z",
                EllaBookmarkSort.NAME_DESC to "名称 Z-A",
                EllaBookmarkSort.RECENT_OPENED to "最近打开",
            )

    }
}
