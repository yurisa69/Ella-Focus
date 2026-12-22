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
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathBuilder
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.lifecycleScope
import androidx.compose.ui.graphics.asImageBitmap
import mozilla.components.browser.icons.Icon
import mozilla.components.browser.icons.IconRequest
import org.mozilla.focus.ext.requireComponents
import org.mozilla.focus.ext.settings
import java.net.URI
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import mozilla.appservices.places.BookmarkRoot
import mozilla.components.browser.storage.sync.PlacesBookmarksStorage
import mozilla.components.concept.fileimporter.FileImporter
import mozilla.components.concept.fileparser.FileParser
import mozilla.components.concept.storage.BookmarkInfo
import mozilla.components.concept.storage.BookmarkNode
import mozilla.components.concept.storage.BookmarkNodeType
import mozilla.components.lib.bookmark.parser.jsoup.jsoupParser
import mozilla.components.lib.bookmarks.file.htmlImporter
import org.mozilla.focus.ext.components
import org.mozilla.focus.settings.BaseComposeFragment
import org.mozilla.focus.state.AppAction

/**
 * Ella 书签页：数据层是官方 Places（[PlacesBookmarksStorage]，与 Firefox
 * 正式版同一套），界面结构照正式版书签页适配 Focus 导航与主题：
 * 文件夹树导航（含桌面书签根）、搜索、五种排序、多选批量移动/删除/分享、
 * 新增/编辑书签与文件夹、选择文件夹、打开全部、官方 HTML 导入、
 * 自写 HTML 导出（读官方树）。同步、遥测、私密锁不接入：书签只存本机，
 * 一键清除浏览数据不清书签（设置副标题已写清）。界面照 Brave 书签页布局。
 * 旧自写书签数据不迁移，本页从 Places 空库开始。
 */
class EllaBookmarksFragment : BaseComposeFragment() {

    override val titleText: String = "书签"

    // Brave 布局单层顶栏：关外层 FocusTopAppBar，用自带 Header。
    override val showTopBar: Boolean = false

    private val snackbarHostState = SnackbarHostState()

    private data class Crumb(val guid: String, val title: String)

    private enum class Sort(val label: String) {
        CUSTOM("自定义顺序"),
        NEWEST("最新添加"),
        OLDEST("最早添加"),
        A_TO_Z("标题 A 到 Z"),
        Z_TO_A("标题 Z 到 A"),
    }

    private var path by mutableStateOf(listOf(Crumb(BookmarkRoot.Mobile.id, "书签")))
    private var searchQuery by mutableStateOf("")
    private var selection by mutableStateOf<Set<String>>(emptySet())
    private var sort by mutableStateOf(Sort.CUSTOM)
    private var refreshTick by mutableStateOf(0)

    private val currentGuid: String get() = path.last().guid
    private val isDesktopVirtual: Boolean get() = currentGuid == DESKTOP_VIRTUAL_GUID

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
        sort = Sort.entries.firstOrNull { it.name == saved } ?: Sort.CUSTOM
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        requireActivity().onBackPressedDispatcher.addCallback(viewLifecycleOwner, backCallback)
    }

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
            path.size > 1 -> {
                path = path.dropLast(1)
                true
            }
            else -> false
        }

    private fun storage(): PlacesBookmarksStorage = requireContext().components.bookmarksStorage

    private fun refresh() {
        refreshTick++
    }

    private fun toast(message: String) {
        Toast.makeText(requireContext(), message, Toast.LENGTH_LONG).show()
    }

    /** 执行 Places 操作（内部自带读写调度），成功刷新，失败 Toast。 */
    private fun runOp(successMessage: String? = null, block: suspend (PlacesBookmarksStorage) -> Unit) {
        lifecycleScope.launch {
            runCatching { block(storage()) }
                .onSuccess {
                    refresh()
                    if (successMessage != null) toast(successMessage)
                }
                .onFailure { error -> toast(error.message ?: "操作失败") }
        }
    }

    /**
     * 文件夹菜单「上移 / 下移」：与同级相邻项交换位置，写回 Places
     * position。当前不是自定义顺序时先切回自定义，否则排序会盖掉手动顺序。
     */
    private fun reorder(node: BookmarkNode, delta: Int) {
        if (sort != Sort.CUSTOM) applySort(Sort.CUSTOM)
        runOp {
            val parentGuid = node.parentGuid ?: error("找不到上级文件夹")
            val siblings =
                it.getTree(parentGuid, recursive = false).getOrNull()?.children.orEmpty()
                    .sortedWith(compareBy({ n -> n.position ?: UInt.MAX_VALUE }, { n -> n.dateAdded }))
            val index = siblings.indexOfFirst { n -> n.guid == node.guid }
            val target = index + delta
            if (index < 0 || target !in siblings.indices) {
                error(if (delta < 0) "已经在最上面" else "已经在最下面")
            }
            it.updateNode(
                node.guid,
                BookmarkInfo(
                    parentGuid = parentGuid,
                    position = siblings[target].position ?: target.toUInt(),
                    title = node.title,
                    url = node.url,
                ),
            ).getOrThrow()
        }
    }

    private fun applySort(newSort: Sort) {
        sort = newSort
        requireContext()
            .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(PREF_KEY_SORT, newSort.name)
            .apply()
    }

    private fun friendlyTitle(node: BookmarkNode): String =
        when (node.guid) {
            BookmarkRoot.Mobile.id -> "书签"
            BookmarkRoot.Root.id -> "桌面书签"
            BookmarkRoot.Menu.id -> "桌面书签菜单"
            BookmarkRoot.Toolbar.id -> "桌面书签工具栏"
            BookmarkRoot.Unfiled.id -> "其他桌面书签"
            DESKTOP_VIRTUAL_GUID -> "桌面书签"
            else -> node.title?.ifBlank { node.url ?: "未命名" } ?: node.url ?: "未命名"
        }

    private fun isRoot(guid: String): Boolean =
        enumValues<BookmarkRoot>().any { it.id == guid } || guid == DESKTOP_VIRTUAL_GUID

    // ---- 打开 / 分享 / 复制 ----

    private fun openBookmark(node: BookmarkNode, newTab: Boolean) {
        val url = node.url ?: return
        val components = requireContext().components
        val currentTabId = components.store.state.selectedTabId
        if (!newTab && currentTabId != null) {
            components.sessionUseCases.loadUrl(url, currentTabId)
            components.appStore.dispatch(AppAction.OpenTab(currentTabId))
        } else {
            val tabId =
                components.tabsUseCases.addTab(url = url, selectTab = true, private = true)
            components.appStore.dispatch(AppAction.OpenTab(tabId))
        }
    }

    private fun openAllInFolder(folder: BookmarkNode) {
        lifecycleScope.launch {
            val urls =
                runCatching {
                    storage().getTree(folder.guid, recursive = true).getOrNull()
                        ?.let { collectUrls(it) }
                        .orEmpty()
                }.getOrDefault(emptyList())
            if (urls.isEmpty()) {
                toast("这个文件夹里没有书签")
                return@launch
            }
            val components = requireContext().components
            var lastTabId: String? = null
            for (url in urls) {
                lastTabId =
                    components.tabsUseCases.addTab(url = url, selectTab = false, private = true)
            }
            lastTabId?.let { components.appStore.dispatch(AppAction.OpenTab(it)) }
            toast("已打开 ${urls.size} 个书签")
        }
    }

    private fun collectUrls(node: BookmarkNode): List<String> =
        buildList {
            if (node.type == BookmarkNodeType.ITEM) node.url?.let { add(it) }
            node.children.orEmpty().forEach { addAll(collectUrls(it)) }
        }

    private fun copyUrl(node: BookmarkNode) {
        val url = node.url ?: return
        val clipboard =
            requireContext().getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText("书签网址", url))
        toast("网址已复制")
    }

    private fun shareBookmarks(nodes: List<BookmarkNode>) {
        val items = nodes.filter { it.type == BookmarkNodeType.ITEM && it.url != null }
        if (items.isEmpty()) return
        val text =
            items.joinToString("\n\n") { node ->
                listOfNotNull(node.title?.ifBlank { null }, node.url).joinToString("\n")
            }
        val intent =
            Intent(Intent.ACTION_SEND).apply {
                type = "text/plain"
                putExtra(Intent.EXTRA_SUBJECT, items.first().title ?: "书签")
                putExtra(Intent.EXTRA_TEXT, text)
            }
        startActivity(Intent.createChooser(intent, "分享书签"))
    }

    // ---- 删除与撤销 ----

    /** 删除前递归快照，撤销时按原父文件夹与顺序重建（新 guid）。 */
    private fun deleteWithUndo(nodes: List<BookmarkNode>) {
        val targets = nodes.filterNot { isRoot(it.guid) }
        if (targets.isEmpty()) return
        lifecycleScope.launch {
            val snapshot =
                runCatching {
                    val store = storage()
                    val trees =
                        targets.mapNotNull { node ->
                            store.getTree(node.guid, recursive = true).getOrNull() ?: node
                        }
                    var deleted = 0
                    for (node in targets) {
                        if (store.deleteNode(node.guid).getOrDefault(false)) deleted++
                    }
                    trees to deleted
                }
            snapshot
                .onSuccess { (trees, deleted) ->
                    selection = emptySet()
                    refresh()
                    if (deleted == 0) return@onSuccess
                    val result =
                        snackbarHostState.showSnackbar(
                            message = "已删除 $deleted 项",
                            actionLabel = "撤销",
                            duration = SnackbarDuration.Long,
                        )
                    if (result == SnackbarResult.ActionPerformed) {
                        runOp(successMessage = "已恢复") { store ->
                            for (tree in trees) restoreTree(store, tree)
                        }
                    }
                }
                .onFailure { error -> toast(error.message ?: "删除失败") }
        }
    }

    private suspend fun restoreTree(store: PlacesBookmarksStorage, node: BookmarkNode) {
        val parentGuid =
            node.parentGuid?.takeIf { store.getBookmark(it).getOrNull() != null }
                ?: BookmarkRoot.Mobile.id
        restoreNode(store, node, parentGuid)
    }

    private suspend fun restoreNode(
        store: PlacesBookmarksStorage,
        node: BookmarkNode,
        parentGuid: String,
    ) {
        when (node.type) {
            BookmarkNodeType.FOLDER -> {
                val guid =
                    store.addFolder(parentGuid, node.title.orEmpty(), node.position).getOrThrow()
                node.children.orEmpty()
                    .sortedWith(compareBy({ it.position ?: UInt.MAX_VALUE }, { it.dateAdded }))
                    .forEach { restoreNode(store, it, guid) }
            }
            BookmarkNodeType.ITEM -> {
                val url = node.url ?: return
                store.addItem(parentGuid, url, node.title.orEmpty(), node.position).getOrThrow()
            }
            BookmarkNodeType.SEPARATOR -> {
                store.addSeparator(parentGuid, node.position).getOrThrow()
            }
        }
    }

    // ---- 导入（官方）/ 导出（自写生成器读官方树）/ 清空 ----

    private fun startExport() {
        val date = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
        exportLauncher.launch("ella-bookmarks-$date.html")
    }

    private fun exportTo(uri: Uri) {
        lifecycleScope.launch {
            val result =
                runCatching {
                    val store = storage()
                    val roots =
                        listOf(
                            BookmarkRoot.Mobile,
                            BookmarkRoot.Menu,
                            BookmarkRoot.Toolbar,
                            BookmarkRoot.Unfiled,
                        ).mapNotNull { root ->
                            store.getTree(root.id, recursive = true).getOrNull()
                                ?.takeIf { it.children.orEmpty().isNotEmpty() }
                                ?.let { node ->
                                    if (root == BookmarkRoot.Mobile) {
                                        node
                                    } else {
                                        // 桌面各根作为同名文件夹写出，层级不丢。
                                        BookmarkNode(
                                            type = BookmarkNodeType.FOLDER,
                                            guid = node.guid,
                                            parentGuid = BookmarkRoot.Mobile.id,
                                            position = null,
                                            title = friendlyTitle(node),
                                            url = null,
                                            dateAdded = node.dateAdded,
                                            lastModified = node.lastModified,
                                            children = node.children,
                                        )
                                    }
                                }
                        }
                    val exportRoots =
                        if (roots.size <= 1) {
                            roots
                        } else {
                            listOf(
                                BookmarkNode(
                                    type = BookmarkNodeType.FOLDER,
                                    guid = BookmarkRoot.Mobile.id,
                                    parentGuid = null,
                                    position = null,
                                    title = "书签",
                                    url = null,
                                    dateAdded = 0,
                                    lastModified = 0,
                                    children = roots.flatMap { root ->
                                        if (root.guid == BookmarkRoot.Mobile.id) {
                                            root.children.orEmpty()
                                        } else {
                                            listOf(root)
                                        }
                                    },
                                ),
                            )
                        }
                    val (html, counts) = EllaBookmarksHtmlExport.export(exportRoots)
                    val stream =
                        withContext(Dispatchers.IO) {
                            requireContext().contentResolver.openOutputStream(uri, "wt")
                                ?: error("无法打开导出文件")
                        }
                    withContext(Dispatchers.IO) {
                        stream.use { it.write(html.toByteArray(Charsets.UTF_8)) }
                    }
                    counts
                }
            result
                .onSuccess { counts ->
                    toast("已导出 ${counts.bookmarks} 个书签、${counts.folders} 个文件夹")
                }
                .onFailure { error -> toast("导出失败：${error.message ?: "未知错误"}") }
        }
    }

    private fun startImport() {
        importLauncher.launch(arrayOf("*/*"))
    }

    /** 官方导入：jsoup 解析 Netscape HTML，整棵树插入当前文件夹下。 */
    private fun importFrom(uri: Uri) {
        val parentGuid =
            if (isDesktopVirtual) BookmarkRoot.Mobile.id else currentGuid
        lifecycleScope.launch {
            val result =
                runCatching {
                    FileImporter.htmlImporter(
                        context = requireContext(),
                        parentGuid = parentGuid,
                        parser = FileParser.jsoupParser(rootFolderName = "导入的书签"),
                        inserter = storage(),
                    ).importFromUri(uri).getOrThrow()
                }
            result
                .onSuccess { imported ->
                    refresh()
                    toast("已导入 ${imported.count} 个书签到「导入的书签」文件夹")
                }
                .onFailure { error ->
                    toast("导入失败：${error.message ?: "文件格式不支持"}")
                }
        }
    }

    private fun clearAll() {
        runOp(successMessage = "已清空全部书签") { store ->
            for (root in listOf(
                BookmarkRoot.Mobile,
                BookmarkRoot.Menu,
                BookmarkRoot.Toolbar,
                BookmarkRoot.Unfiled,
            )) {
                val tree = store.getTree(root.id, recursive = false).getOrNull()
                tree?.children.orEmpty().forEach { child ->
                    store.deleteNode(child.guid)
                }
            }
            path = listOf(Crumb(BookmarkRoot.Mobile.id, "书签"))
            selection = emptySet()
        }
    }

    // ---- 数据加载 ----

    private data class UiData(
        val children: List<BookmarkNode>,
        val childCounts: Map<String, Int>,
        val searchResults: List<BookmarkNode>,
        val totalCount: Int,
        val desktopCount: Int,
    )

    private suspend fun loadData(guid: String, query: String, currentSort: Sort): UiData {
        val store = storage()
        val desktopCount =
            store.countBookmarksInTrees(
                listOf(BookmarkRoot.Menu.id, BookmarkRoot.Toolbar.id, BookmarkRoot.Unfiled.id),
            ).toInt()
        val totalCount =
            store.countBookmarksInTrees(listOf(BookmarkRoot.Mobile.id)).toInt() + desktopCount

        val children: List<BookmarkNode> =
            if (guid == DESKTOP_VIRTUAL_GUID) {
                listOf(BookmarkRoot.Menu, BookmarkRoot.Toolbar, BookmarkRoot.Unfiled)
                    .mapNotNull { store.getTree(it.id, recursive = false).getOrNull() }
            } else {
                val tree = store.getTree(guid, recursive = false).getOrNull()
                val nodes = tree?.children.orEmpty().toMutableList()
                if (guid == BookmarkRoot.Mobile.id && desktopCount > 0) {
                    nodes.add(
                        0,
                        BookmarkNode(
                            type = BookmarkNodeType.FOLDER,
                            guid = DESKTOP_VIRTUAL_GUID,
                            parentGuid = BookmarkRoot.Mobile.id,
                            position = null,
                            title = "桌面书签",
                            url = null,
                            dateAdded = 0,
                            lastModified = 0,
                            children = null,
                        ),
                    )
                }
                nodes
            }

        val sorted = sortNodes(children, currentSort, keepDesktopFirst = guid == BookmarkRoot.Mobile.id)
        val folderGuids =
            sorted.filter { it.type == BookmarkNodeType.FOLDER && it.guid != DESKTOP_VIRTUAL_GUID }
                .map { it.guid }
        val childCounts =
            folderGuids.associateWith { folderGuid ->
                store.countBookmarksInTrees(listOf(folderGuid)).toInt()
            } + (DESKTOP_VIRTUAL_GUID to desktopCount)

        val searchResults =
            if (query.isBlank()) {
                emptyList()
            } else {
                store.searchBookmarks(query.trim(), SEARCH_LIMIT).getOrDefault(emptyList())
            }
        return UiData(sorted, childCounts, searchResults, totalCount, desktopCount)
    }

    private fun sortNodes(
        nodes: List<BookmarkNode>,
        currentSort: Sort,
        keepDesktopFirst: Boolean,
    ): List<BookmarkNode> {
        val desktop = nodes.filter { it.guid == DESKTOP_VIRTUAL_GUID }
        val rest = nodes.filterNot { it.guid == DESKTOP_VIRTUAL_GUID }
        val sorted =
            when (currentSort) {
                Sort.CUSTOM ->
                    rest.sortedWith(
                        compareBy({ it.position ?: UInt.MAX_VALUE }, { it.dateAdded }),
                    )
                Sort.NEWEST -> rest.sortedByDescending { it.dateAdded }
                Sort.OLDEST -> rest.sortedBy { it.dateAdded }
                Sort.A_TO_Z -> rest.sortedBy { friendlyTitle(it).lowercase() }
                Sort.Z_TO_A -> rest.sortedByDescending { friendlyTitle(it).lowercase() }
            }
        return if (keepDesktopFirst) desktop + sorted else sorted
    }

    /** 文件夹选择列表：官方根下全部文件夹（深度缩进），排除被移动子树。 */
    private data class FolderChoice(val guid: String, val title: String, val depth: Int)

    private suspend fun loadFolderChoices(excludeGuids: Set<String>): List<FolderChoice> {
        val store = storage()
        val choices = mutableListOf<FolderChoice>()
        suspend fun walk(guid: String, depth: Int) {
            if (guid in excludeGuids) return
            val node = store.getTree(guid, recursive = false).getOrNull() ?: return
            choices.add(FolderChoice(guid, friendlyTitle(node), depth))
            node.children.orEmpty()
                .filter { it.type == BookmarkNodeType.FOLDER }
                .sortedWith(compareBy({ it.position ?: UInt.MAX_VALUE }, { it.dateAdded }))
                .forEach { walk(it.guid, depth + 1) }
        }
        walk(BookmarkRoot.Mobile.id, 0)
        for (root in listOf(BookmarkRoot.Menu, BookmarkRoot.Toolbar, BookmarkRoot.Unfiled)) {
            val count = store.countBookmarksInTrees(listOf(root.id)).toInt()
            val tree = store.getTree(root.id, recursive = false).getOrNull()
            if (count > 0 || tree?.children.orEmpty().isNotEmpty()) {
                walk(root.id, 0)
            }
        }
        return choices
    }

    private fun sanitizeUrl(raw: String): String? {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return null
        val withScheme =
            if (trimmed.contains("://")) trimmed else "https://$trimmed"
        return runCatching {
            val uri = URI(withScheme)
            require(uri.scheme == "http" || uri.scheme == "https")
            require(!uri.host.isNullOrBlank())
            withScheme
        }.getOrNull()
    }

    // ---- 界面 ----

    private sealed interface EditTarget {
        data class AddBookmark(val parentGuid: String) : EditTarget
        data class EditBookmark(val node: BookmarkNode) : EditTarget
        data class AddFolder(val parentGuid: String) : EditTarget
        data class EditFolder(val node: BookmarkNode) : EditTarget
    }

    @Composable
    override fun Content() {
        var data by remember { mutableStateOf<UiData?>(null) }
        var editTarget by remember { mutableStateOf<EditTarget?>(null) }
        var moveTargets by remember { mutableStateOf<List<BookmarkNode>?>(null) }
        var deleteConfirm by remember { mutableStateOf<List<BookmarkNode>?>(null) }
        var clearStep by remember { mutableStateOf(0) }

        LaunchedEffect(path, searchQuery, sort, refreshTick) {
            val loaded =
                runCatching { loadData(currentGuid, searchQuery, sort) }.getOrNull()
            if (loaded != null) data = loaded
        }

        val ui = data
        val visible =
            if (searchQuery.isNotBlank()) ui?.searchResults.orEmpty() else ui?.children.orEmpty()

        // 深色主题是紫色系（设置页同款），书签页底色跟 primaryContainer；
        // 深黑档保持深灰容器色，浅色保持原背景。
        val pageBackground =
            when {
                LocalContext.current.settings.oledThemeSelected ->
                    MaterialTheme.colorScheme.surfaceContainerLow
                isSystemInDarkTheme() -> Color(0xFF393474)
                else -> MaterialTheme.colorScheme.background
            }
        Box(
            modifier = Modifier.fillMaxSize().background(pageBackground),
        ) {
            Column(modifier = Modifier.fillMaxSize()) {
                Header(
                    onSortSelected = { applySort(it) },
                    onAddBookmark = {
                        editTarget =
                            EditTarget.AddBookmark(
                                if (isDesktopVirtual) BookmarkRoot.Mobile.id else currentGuid,
                            )
                    },
                    onAddFolder = {
                        editTarget =
                            EditTarget.AddFolder(
                                if (isDesktopVirtual) BookmarkRoot.Mobile.id else currentGuid,
                            )
                    },
                    onImport = { startImport() },
                    onExport = { startExport() },
                    onClearAll = { clearStep = 1 },
                )
                if (selection.isNotEmpty()) {
                    SelectionBar(
                        selectedCount = selection.size,
                        onSelectAll = {
                            selection =
                                visible.filterNot { isRoot(it.guid) }.map { it.guid }.toSet()
                        },
                        onMove = {
                            moveTargets = visible.filter { it.guid in selection }
                        },
                        onShare = {
                            shareBookmarks(visible.filter { it.guid in selection })
                        },
                        onDelete = {
                            deleteConfirm = visible.filter { it.guid in selection }
                        },
                        onCancel = { selection = emptySet() },
                    )
                } else if (searchQuery.isBlank()) {
                    Breadcrumb(
                        crumbs = path,
                        onNavigate = { index ->
                            selection = emptySet()
                            path = path.take(index + 1)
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
                                Text(
                                    "加载中…",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }
                        visible.isEmpty() -> {
                            EmptyState(
                                searching = searchQuery.isNotBlank(),
                                onImport = { startImport() },
                                onAdd = {
                                    editTarget =
                                        EditTarget.AddBookmark(
                                            if (isDesktopVirtual) {
                                                BookmarkRoot.Mobile.id
                                            } else {
                                                currentGuid
                                            },
                                        )
                                },
                            )
                        }
                        else -> {
                            NodeList(
                                nodes = visible,
                                childCounts = ui.childCounts,
                                onOpenFolder = { node ->
                                    selection = emptySet()
                                    path = path + Crumb(node.guid, friendlyTitle(node))
                                },
                                onOpenBookmark = { node -> openBookmark(node, newTab = false) },
                                onMenuAction = { node, action ->
                                    when (action) {
                                        MenuAction.OPEN_NEW_TAB -> openBookmark(node, newTab = true)
                                        MenuAction.OPEN_ALL -> openAllInFolder(node)
                                        MenuAction.EDIT ->
                                            editTarget =
                                                if (node.type == BookmarkNodeType.FOLDER) {
                                                    EditTarget.EditFolder(node)
                                                } else {
                                                    EditTarget.EditBookmark(node)
                                                }
                                        MenuAction.MOVE -> moveTargets = listOf(node)
                                        MenuAction.SHARE -> shareBookmarks(listOf(node))
                                        MenuAction.COPY -> copyUrl(node)
                                        MenuAction.DELETE -> deleteConfirm = listOf(node)
                                        MenuAction.SELECT ->
                                            selection = selection + node.guid
                                        MenuAction.MOVE_UP -> reorder(node, -1)
                                        MenuAction.MOVE_DOWN -> reorder(node, 1)
                                    }
                                },
                            )
                        }
                    }
                }
            }
            SnackbarHost(
                hostState = snackbarHostState,
                modifier = Modifier.align(Alignment.BottomCenter),
            )
        }

        editTarget?.let { target ->
            EditDialog(
                target = target,
                onDismiss = { editTarget = null },
                onConfirm = { title, url, parentGuid ->
                    editTarget = null
                    when (target) {
                        is EditTarget.AddBookmark ->
                            runOp(successMessage = "已加入书签") { store ->
                                val cleanUrl =
                                    sanitizeUrl(url) ?: error("网址无效，只支持 http/https")
                                store.addItem(parentGuid, cleanUrl, title, null).getOrThrow()
                            }
                        is EditTarget.EditBookmark ->
                            runOp(successMessage = "已保存") { store ->
                                val cleanUrl =
                                    sanitizeUrl(url) ?: error("网址无效，只支持 http/https")
                                store.updateNode(
                                    target.node.guid,
                                    BookmarkInfo(
                                        parentGuid = parentGuid,
                                        position = null,
                                        title = title,
                                        url = cleanUrl,
                                    ),
                                ).getOrThrow()
                            }
                        is EditTarget.AddFolder ->
                            runOp(successMessage = "文件夹已创建") { store ->
                                store.addFolder(parentGuid, title, null).getOrThrow()
                            }
                        is EditTarget.EditFolder ->
                            runOp(successMessage = "已保存") { store ->
                                store.updateNode(
                                    target.node.guid,
                                    BookmarkInfo(
                                        parentGuid = parentGuid,
                                        position = null,
                                        title = title,
                                        url = null,
                                    ),
                                ).getOrThrow()
                            }
                    }
                },
            )
        }

        moveTargets?.let { targets ->
            FolderPickerDialog(
                title = "移动到",
                excludeGuids = targets.map { it.guid }.toSet(),
                onDismiss = { moveTargets = null },
                onPick = { parentGuid ->
                    moveTargets = null
                    runOp(successMessage = "已移动") { store ->
                        for (node in targets) {
                            if (node.parentGuid == parentGuid) continue
                            store.updateNode(
                                node.guid,
                                BookmarkInfo(
                                    parentGuid = parentGuid,
                                    position = null,
                                    title = null,
                                    url = null,
                                ),
                            ).getOrThrow()
                        }
                    }
                    selection = emptySet()
                },
            )
        }

        deleteConfirm?.let { targets ->
            AlertDialog(
                onDismissRequest = { deleteConfirm = null },
                title = { Text("删除书签") },
                text = {
                    Text(
                        if (targets.size == 1) {
                            "删除「${friendlyTitle(targets.first())}」？文件夹会连同里面的书签一起删除，删除后可撤销。"
                        } else {
                            "删除选中的 ${targets.size} 项？文件夹会连同里面的书签一起删除，删除后可撤销。"
                        },
                    )
                },
                confirmButton = {
                    TextButton(
                        onClick = {
                            deleteConfirm = null
                            deleteWithUndo(targets)
                        },
                    ) { Text("删除", color = MaterialTheme.colorScheme.error) }
                },
                dismissButton = {
                    TextButton(onClick = { deleteConfirm = null }) { Text("取消") }
                },
            )
        }

        if (clearStep > 0) {
            AlertDialog(
                onDismissRequest = { clearStep = 0 },
                title = { Text("清空全部书签") },
                text = {
                    Text(
                        if (clearStep == 1) {
                            "清空全部书签和文件夹？这一步不能撤销，建议先导出备份。"
                        } else {
                            "再次确认：全部书签将被删除，无法恢复。"
                        },
                    )
                },
                confirmButton = {
                    TextButton(
                        onClick = {
                            if (clearStep == 1) {
                                clearStep = 2
                            } else {
                                clearStep = 0
                                clearAll()
                            }
                        },
                    ) {
                        Text(
                            if (clearStep == 1) "继续" else "确认清空",
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                },
                dismissButton = {
                    TextButton(onClick = { clearStep = 0 }) { Text("取消") }
                },
            )
        }
    }

    private enum class MenuAction {
        OPEN_NEW_TAB,
        OPEN_ALL,
        EDIT,
        MOVE,
        SHARE,
        COPY,
        DELETE,
        SELECT,
        MOVE_UP,
        MOVE_DOWN,
    }

    @Composable
    private fun Header(
        onSortSelected: (Sort) -> Unit,
        onAddBookmark: () -> Unit,
        onAddFolder: () -> Unit,
        onImport: () -> Unit,
        onExport: () -> Unit,
        onClearAll: () -> Unit,
    ) {
        var sortMenu by remember { mutableStateOf(false) }
        var addMenu by remember { mutableStateOf(false) }
        var moreMenu by remember { mutableStateOf(false) }
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier =
                    Modifier.fillMaxWidth().height(56.dp).padding(start = 16.dp, end = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(
                    onClick = {
                        if (!handleInternalBack()) {
                            activity?.onBackPressedDispatcher?.onBackPressed()
                        }
                    },
                ) {
                    Icon(
                        imageVector = BackIcon,
                        contentDescription = "返回",
                        tint = MaterialTheme.colorScheme.onSurface,
                    )
                }
                Text(
                    text = path.last().title,
                    modifier = Modifier.weight(1f),
                    fontSize = 20.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Box {
                    IconButton(onClick = { sortMenu = true }) {
                        Icon(
                            imageVector = SortIcon,
                            contentDescription = "排序",
                            tint = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                    DropdownMenu(expanded = sortMenu, onDismissRequest = { sortMenu = false }) {
                        Sort.entries.forEach { option ->
                            DropdownMenuItem(
                                text = { Text(option.label) },
                                leadingIcon = {
                                    if (option == sort) {
                                        Icon(
                                            imageVector = CheckIcon,
                                            contentDescription = null,
                                            modifier = Modifier.size(20.dp),
                                            tint = MaterialTheme.colorScheme.onSurface,
                                        )
                                    } else {
                                        Spacer(modifier = Modifier.size(20.dp))
                                    }
                                },
                                onClick = {
                                    sortMenu = false
                                    onSortSelected(option)
                                },
                            )
                        }
                    }
                }
                Box {
                    IconButton(onClick = { addMenu = true }) {
                        Icon(
                            imageVector = NewIcon,
                            contentDescription = "新建",
                            tint = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                    DropdownMenu(expanded = addMenu, onDismissRequest = { addMenu = false }) {
                        DropdownMenuItem(
                            text = { Text("新增书签") },
                            leadingIcon = {
                                Icon(
                                    imageVector = NewIcon,
                                    contentDescription = null,
                                    modifier = Modifier.size(20.dp),
                                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            },
                            onClick = {
                                addMenu = false
                                onAddBookmark()
                            },
                        )
                        DropdownMenuItem(
                            text = { Text("新建文件夹") },
                            leadingIcon = {
                                Icon(
                                    imageVector = FolderIcon,
                                    contentDescription = null,
                                    modifier = Modifier.size(20.dp),
                                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            },
                            onClick = {
                                addMenu = false
                                onAddFolder()
                            },
                        )
                    }
                }
                Box {
                    IconButton(onClick = { moreMenu = true }) {
                        Icon(
                            imageVector = MoreIcon,
                            contentDescription = "更多",
                            tint = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                    DropdownMenu(expanded = moreMenu, onDismissRequest = { moreMenu = false }) {
                        DropdownMenuItem(
                            text = { Text("导入书签") },
                            onClick = {
                                moreMenu = false
                                onImport()
                            },
                        )
                        DropdownMenuItem(
                            text = { Text("导出书签") },
                            onClick = {
                                moreMenu = false
                                onExport()
                            },
                        )
                        DropdownMenuItem(
                            text = {
                                Text(
                                    "清空全部书签",
                                    color = MaterialTheme.colorScheme.error,
                                )
                            },
                            onClick = {
                                moreMenu = false
                                onClearAll()
                            },
                        )
                    }
                }
            }
            Row(
                modifier =
                    Modifier.fillMaxWidth()
                        .padding(horizontal = 16.dp)
                        .height(44.dp)
                        .clip(RoundedCornerShape(22.dp))
                        .background(
                            when {
                                LocalContext.current.settings.oledThemeSelected ->
                                    MaterialTheme.colorScheme.surfaceContainerHighest
                                isSystemInDarkTheme() -> Color(0xFF2E2860)
                                else -> MaterialTheme.colorScheme.surfaceContainerHighest
                            }
                        )
                        .padding(start = 14.dp, end = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = SearchIcon,
                    contentDescription = null,
                    modifier = Modifier.size(20.dp),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(modifier = Modifier.width(10.dp))
                Box(
                    modifier = Modifier.weight(1f),
                    contentAlignment = Alignment.CenterStart,
                ) {
                    if (searchQuery.isEmpty()) {
                        Text(
                            text = "搜索书签",
                            fontSize = 16.sp,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1,
                        )
                    }
                    BasicTextField(
                        value = searchQuery,
                        onValueChange = { searchQuery = it },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        textStyle =
                            TextStyle(
                                fontSize = 16.sp,
                                color = MaterialTheme.colorScheme.onSurface,
                            ),
                        cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                    )
                }
                if (searchQuery.isNotEmpty()) {
                    IconButton(
                        onClick = { searchQuery = "" },
                        modifier = Modifier.size(40.dp),
                    ) {
                        Icon(
                            imageVector = ClearIcon,
                            contentDescription = "清除搜索",
                            modifier = Modifier.size(20.dp),
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
            Spacer(modifier = Modifier.height(8.dp))
        }
    }

    @Composable
    private fun Breadcrumb(crumbs: List<Crumb>, onNavigate: (Int) -> Unit) {
        if (crumbs.size <= 1) return
        Row(
            modifier =
                Modifier.fillMaxWidth()
                    .height(36.dp)
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            crumbs.forEachIndexed { index, crumb ->
                if (index > 0) {
                    Text(
                        " › ",
                        fontSize = 13.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                Text(
                    text = crumb.title,
                    modifier =
                        Modifier.clickable { onNavigate(index) }
                            .padding(vertical = 4.dp),
                    fontSize = 13.sp,
                    fontWeight =
                        if (index == crumbs.lastIndex) FontWeight.SemiBold else FontWeight.Normal,
                    color =
                        if (index == crumbs.lastIndex) {
                            MaterialTheme.colorScheme.onSurface
                        } else {
                            MaterialTheme.colorScheme.onSurfaceVariant
                        },
                )
            }
        }
    }

    @Composable
    private fun SelectionBar(
        selectedCount: Int,
        onSelectAll: () -> Unit,
        onMove: () -> Unit,
        onShare: () -> Unit,
        onDelete: () -> Unit,
        onCancel: () -> Unit,
    ) {
        Row(
            modifier =
                Modifier.fillMaxWidth().height(56.dp).padding(horizontal = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onCancel) {
                Icon(
                    imageVector = ClearIcon,
                    contentDescription = "取消选择",
                    tint = MaterialTheme.colorScheme.onSurface,
                )
            }
            Text(
                "已选 $selectedCount 项",
                modifier = Modifier.weight(1f),
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
            TextButton(onClick = onSelectAll) { Text("全选") }
            TextButton(onClick = onMove) { Text("移动") }
            TextButton(onClick = onShare) { Text("分享") }
            TextButton(onClick = onDelete) {
                Text("删除", color = MaterialTheme.colorScheme.error)
            }
        }
    }

    @Composable
    private fun EmptyState(searching: Boolean, onImport: () -> Unit, onAdd: () -> Unit) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Column(
                modifier = Modifier.padding(horizontal = 32.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Icon(
                    imageVector = if (searching) SearchIcon else FolderIcon,
                    contentDescription = null,
                    modifier = Modifier.size(64.dp),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(modifier = Modifier.height(16.dp))
                Text(
                    text = if (searching) "没有找到「$searchQuery」" else "还没有书签",
                    fontSize = 17.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                    textAlign = TextAlign.Center,
                )
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text =
                        if (searching) {
                            "换个关键词试试，标题和网址都能搜"
                        } else {
                            "在网页菜单点「加入书签」，或导入已有的书签文件"
                        },
                    fontSize = 14.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
                if (!searching) {
                    Spacer(modifier = Modifier.height(16.dp))
                    Button(onClick = onImport) { Text("导入书签") }
                    TextButton(onClick = onAdd) { Text("手动新增书签") }
                }
            }
        }
    }

    @OptIn(ExperimentalFoundationApi::class)
    @Composable
    private fun NodeList(
        nodes: List<BookmarkNode>,
        childCounts: Map<String, Int>,
        onOpenFolder: (BookmarkNode) -> Unit,
        onOpenBookmark: (BookmarkNode) -> Unit,
        onMenuAction: (BookmarkNode, MenuAction) -> Unit,
    ) {
        LazyColumn(modifier = Modifier.fillMaxSize()) {
            items(nodes, key = { it.guid }) { node ->
                if (node.type == BookmarkNodeType.SEPARATOR) {
                    Row(
                        modifier =
                            Modifier.fillMaxWidth()
                                .background(
                                    if (node.guid in selection) {
                                        MaterialTheme.colorScheme.secondaryContainer
                                    } else {
                                        Color.Transparent
                                    },
                                )
                                .combinedClickable(
                                    onClick = {
                                        if (selection.isNotEmpty()) {
                                            toggleSelection(node.guid)
                                        }
                                    },
                                    onLongClick = { toggleSelection(node.guid) },
                                )
                                .padding(horizontal = 16.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        HorizontalDivider(modifier = Modifier.weight(1f))
                    }
                } else {
                    NodeRow(
                        node = node,
                        childCount = childCounts[node.guid],
                        onClick = {
                            when {
                                selection.isNotEmpty() && !isRoot(node.guid) ->
                                    toggleSelection(node.guid)
                                node.type == BookmarkNodeType.FOLDER -> onOpenFolder(node)
                                else -> onOpenBookmark(node)
                            }
                        },
                        onLongClick = {
                            if (!isRoot(node.guid)) toggleSelection(node.guid)
                        },
                        onMenuAction = { action -> onMenuAction(node, action) },
                    )
                }
            }
        }
    }

    private fun toggleSelection(guid: String) {
        selection = if (guid in selection) selection - guid else selection + guid
    }

    @OptIn(ExperimentalFoundationApi::class)
    @Composable
    private fun NodeRow(
        node: BookmarkNode,
        childCount: Int?,
        onClick: () -> Unit,
        onLongClick: () -> Unit,
        onMenuAction: (MenuAction) -> Unit,
    ) {
        var menu by remember(node.guid) { mutableStateOf(false) }
        val isFolder = node.type == BookmarkNodeType.FOLDER
        val selected = node.guid in selection
        Row(
            modifier =
                Modifier.fillMaxWidth()
                    .height(64.dp)
                    .background(
                        if (selected) {
                            MaterialTheme.colorScheme.secondaryContainer
                        } else {
                            Color.Transparent
                        },
                    )
                    .combinedClickable(onClick = onClick, onLongClick = onLongClick)
                    .padding(start = 16.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier =
                    Modifier.size(40.dp)
                        .clip(CircleShape)
                        .background(
                            when {
                                selected -> MaterialTheme.colorScheme.primary
                                // 文件夹与网站头像圆底同色：深色深紫、深黑深灰、浅色浅紫灰
                                LocalContext.current.settings.oledThemeSelected ->
                                    Color(0xFF34343B)
                                isSystemInDarkTheme() -> Color(0xFF2E2860)
                                else -> Color(0xFFE3E0EE)
                            },
                        ),
                contentAlignment = Alignment.Center,
            ) {
                when {
                    selected ->
                        Icon(
                            imageVector = CheckIcon,
                            contentDescription = "已选中",
                            modifier = Modifier.size(22.dp),
                            tint = MaterialTheme.colorScheme.onPrimary,
                        )
                    isFolder ->
                        Icon(
                            imageVector = FolderIcon,
                            contentDescription = null,
                            modifier = Modifier.size(24.dp),
                            tint = MaterialTheme.colorScheme.onSurface,
                        )
                    else -> {
                        val url = node.url.orEmpty()
                        if (url.isNotBlank()) {
                            // 官方图标组件自动获取网站头像并缓存，一键清除不清
                            var favicon by remember(url) {
                                mutableStateOf<androidx.compose.ui.graphics.ImageBitmap?>(null)
                            }
                            val context = LocalContext.current
                            LaunchedEffect(url) {
                                // 自己直连取站点图标并落盘缓存，一键清除不清
                                favicon =
                                    kotlinx.coroutines.withContext(
                                        kotlinx.coroutines.Dispatchers.IO
                                    ) {
                                        runCatching {
                                                val uri = URI(url)
                                                val host = uri.host ?: return@runCatching null
                                                val dir =
                                                    java.io.File(
                                                        context.filesDir,
                                                        "bookmark-icons",
                                                    )
                                                dir.mkdirs()
                                                val cache = java.io.File(dir, "$host.png")
                                                if (cache.exists()) {
                                                    android.graphics.BitmapFactory.decodeFile(
                                                            cache.absolutePath
                                                        )
                                                        ?.asImageBitmap()
                                                } else {
                                                    val candidates =
                                                        listOf(
                                                            "${uri.scheme}://$host/favicon.ico",
                                                            "${uri.scheme}://$host/apple-touch-icon.png",
                                                            "https://www.google.com/s2/favicons?domain=$host&sz=64",
                                                        )
                                                    var bitmap: android.graphics.Bitmap? = null
                                                    for (candidate in candidates) {
                                                        bitmap =
                                                            runCatching {
                                                                    val conn =
                                                                        java.net.URL(candidate)
                                                                            .openConnection()
                                                                                as
                                                                                java.net.HttpURLConnection
                                                                    conn.connectTimeout = 5000
                                                                    conn.readTimeout = 5000
                                                                    conn.instanceFollowRedirects =
                                                                        true
                                                                    conn.setRequestProperty(
                                                                        "User-Agent",
                                                                        "Mozilla/5.0",
                                                                    )
                                                                    conn.inputStream.use { input ->
                                                                        android.graphics
                                                                            .BitmapFactory
                                                                            .decodeStream(input)
                                                                    }
                                                                }
                                                                .getOrNull()
                                                        if (bitmap != null) break
                                                    }
                                                    bitmap?.let {
                                                        java.io.FileOutputStream(cache).use { out ->
                                                            it.compress(
                                                                android.graphics.Bitmap
                                                                    .CompressFormat.PNG,
                                                                100,
                                                                out,
                                                            )
                                                        }
                                                        it.asImageBitmap()
                                                    }
                                                }
                                            }
                                            .getOrNull()
                                    }
                            }
                            val bitmap = favicon
                            if (bitmap != null) {
                                Image(
                                    bitmap = bitmap,
                                    contentDescription = null,
                                    modifier = Modifier.size(28.dp).clip(CircleShape),
                                )
                            } else {
                                Text(
                                    text = friendlyTitle(node).firstOrNull()?.uppercase() ?: "?",
                                    fontSize = 16.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        } else {
                            Text(
                                text = friendlyTitle(node).firstOrNull()?.uppercase() ?: "?",
                                fontSize = 16.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }
            Spacer(modifier = Modifier.width(16.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = friendlyTitle(node),
                    fontSize = 16.sp,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text =
                        if (isFolder) {
                            if (childCount == null) "文件夹" else "$childCount 个书签"
                        } else {
                            node.url.orEmpty()
                        },
                    fontSize = 14.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            if (selection.isNotEmpty()) {
                Spacer(modifier = Modifier.width(48.dp))
            } else {
                Box {
                    IconButton(onClick = { menu = true }) {
                        Icon(
                            imageVector = MoreIcon,
                            contentDescription = "更多操作",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    DropdownMenu(
                        expanded = menu,
                        onDismissRequest = { menu = false },
                        modifier = Modifier.width(200.dp),
                    ) {
                        if (isFolder && !isRoot(node.guid)) {
                            // 文件夹三点菜单六项：选择 / 修改 / 移动 /
                            // 删除 / 上移 / 下移，移动二字不带省略号。
                            val folderMenuItems =
                                listOf(
                                    "选择" to MenuAction.SELECT,
                                    "修改" to MenuAction.EDIT,
                                    "移动" to MenuAction.MOVE,
                                    "删除" to MenuAction.DELETE,
                                    "上移" to MenuAction.MOVE_UP,
                                    "下移" to MenuAction.MOVE_DOWN,
                                )
                            for ((label, action) in folderMenuItems) {
                                DropdownMenuItem(
                                    text = { Text(label, fontSize = 16.sp) },
                                    modifier = Modifier.height(52.dp),
                                    onClick = {
                                        menu = false
                                        onMenuAction(action)
                                    },
                                )
                            }
                        } else if (isFolder) {
                            DropdownMenuItem(
                                text = { Text("打开全部书签") },
                                onClick = {
                                    menu = false
                                    onMenuAction(MenuAction.OPEN_ALL)
                                },
                            )
                        } else {
                            DropdownMenuItem(
                                text = { Text("在新标签打开") },
                                onClick = {
                                    menu = false
                                    onMenuAction(MenuAction.OPEN_NEW_TAB)
                                },
                            )
                            if (!isRoot(node.guid)) {
                                DropdownMenuItem(
                                    text = { Text("修改") },
                                    onClick = {
                                        menu = false
                                        onMenuAction(MenuAction.EDIT)
                                    },
                                )
                                DropdownMenuItem(
                                    text = { Text("移动") },
                                    onClick = {
                                        menu = false
                                        onMenuAction(MenuAction.MOVE)
                                    },
                                )
                                DropdownMenuItem(
                                    text = { Text("选择") },
                                    onClick = {
                                        menu = false
                                        onMenuAction(MenuAction.SELECT)
                                    },
                                )
                            }
                            DropdownMenuItem(
                                text = { Text("分享") },
                                onClick = {
                                    menu = false
                                    onMenuAction(MenuAction.SHARE)
                                },
                            )
                            DropdownMenuItem(
                                text = { Text("复制网址") },
                                onClick = {
                                    menu = false
                                    onMenuAction(MenuAction.COPY)
                                },
                            )
                            if (!isRoot(node.guid)) {
                                DropdownMenuItem(
                                    text = {
                                        Text("删除", color = MaterialTheme.colorScheme.error)
                                    },
                                    onClick = {
                                        menu = false
                                        onMenuAction(MenuAction.DELETE)
                                    },
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    @Composable
    private fun EditDialog(
        target: EditTarget,
        onDismiss: () -> Unit,
        onConfirm: (title: String, url: String, parentGuid: String) -> Unit,
    ) {
        val isFolder =
            target is EditTarget.AddFolder || target is EditTarget.EditFolder
        var title by remember(target) {
            mutableStateOf(
                when (target) {
                    is EditTarget.EditBookmark -> target.node.title.orEmpty()
                    is EditTarget.EditFolder -> target.node.title.orEmpty()
                    else -> ""
                },
            )
        }
        var url by remember(target) {
            mutableStateOf(
                (target as? EditTarget.EditBookmark)?.node?.url.orEmpty(),
            )
        }
        var parentGuid by remember(target) {
            mutableStateOf(
                when (target) {
                    is EditTarget.AddBookmark -> target.parentGuid
                    is EditTarget.AddFolder -> target.parentGuid
                    is EditTarget.EditBookmark ->
                        target.node.parentGuid ?: BookmarkRoot.Mobile.id
                    is EditTarget.EditFolder ->
                        target.node.parentGuid ?: BookmarkRoot.Mobile.id
                },
            )
        }
        var parentTitle by remember(target) { mutableStateOf<String?>(null) }
        var pickingFolder by remember { mutableStateOf(false) }

        LaunchedEffect(parentGuid) {
            val node = runCatching { storage().getBookmark(parentGuid).getOrNull() }
                .getOrNull()
            parentTitle = node?.let { friendlyTitle(it) } ?: parentGuid
        }

        AlertDialog(
            onDismissRequest = onDismiss,
            title = {
                Text(
                    when (target) {
                        is EditTarget.AddBookmark -> "新增书签"
                        is EditTarget.EditBookmark -> "编辑书签"
                        is EditTarget.AddFolder -> "新建文件夹"
                        is EditTarget.EditFolder -> "编辑文件夹"
                    },
                )
            },
            text = {
                Column {
                    OutlinedTextField(
                        value = title,
                        onValueChange = { title = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text(if (isFolder) "文件夹名称" else "标题") },
                        singleLine = true,
                    )
                    if (!isFolder) {
                        Spacer(modifier = Modifier.height(10.dp))
                        OutlinedTextField(
                            value = url,
                            onValueChange = { url = it },
                            modifier = Modifier.fillMaxWidth(),
                            label = { Text("网址") },
                            singleLine = true,
                        )
                    }
                    Spacer(modifier = Modifier.height(10.dp))
                    Row(
                        modifier =
                            Modifier.fillMaxWidth()
                                .clickable { pickingFolder = true }
                                .padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "所在文件夹",
                            modifier = Modifier.weight(1f),
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Text(parentTitle ?: "…")
                        Text(" ›", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            },
            confirmButton = {
                TextButton(
                    enabled =
                        title.isNotBlank() && (isFolder || sanitizeUrl(url) != null),
                    onClick = { onConfirm(title.trim(), url.trim(), parentGuid) },
                ) { Text("保存") }
            },
            dismissButton = {
                TextButton(onClick = onDismiss) { Text("取消") }
            },
        )

        if (pickingFolder) {
            val exclude =
                when (target) {
                    is EditTarget.EditFolder -> setOf(target.node.guid)
                    else -> emptySet()
                }
            FolderPickerDialog(
                title = "选择文件夹",
                excludeGuids = exclude,
                onDismiss = { pickingFolder = false },
                onPick = { guid ->
                    parentGuid = guid
                    pickingFolder = false
                },
            )
        }
    }

    @Composable
    private fun FolderPickerDialog(
        title: String,
        excludeGuids: Set<String>,
        onDismiss: () -> Unit,
        onPick: (String) -> Unit,
    ) {
        var choices by remember(excludeGuids) { mutableStateOf<List<FolderChoice>?>(null) }
        var filter by remember { mutableStateOf("") }
        LaunchedEffect(excludeGuids) {
            choices = runCatching { loadFolderChoices(excludeGuids) }.getOrDefault(emptyList())
        }
        AlertDialog(
            onDismissRequest = onDismiss,
            title = { Text(title) },
            text = {
                Column {
                    OutlinedTextField(
                        value = filter,
                        onValueChange = { filter = it },
                        modifier = Modifier.fillMaxWidth(),
                        placeholder = { Text("搜索文件夹") },
                        singleLine = true,
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    val list =
                        choices.orEmpty().filter {
                            filter.isBlank() || it.title.contains(filter.trim(), ignoreCase = true)
                        }
                    if (choices == null) {
                        Text("加载中…", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    } else if (list.isEmpty()) {
                        Text("没有可选文件夹", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    } else {
                        LazyColumn(modifier = Modifier.heightIn(max = 360.dp)) {
                            items(list, key = { it.guid }) { choice ->
                                Row(
                                    modifier =
                                        Modifier.fillMaxWidth()
                                            .height(64.dp)
                                            .clickable { onPick(choice.guid) }
                                            .padding(start = (choice.depth * 20).dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Box(
                                        modifier =
                                            Modifier.size(40.dp)
                                                .clip(CircleShape)
                                                .background(
                                                    MaterialTheme.colorScheme
                                                        .surfaceContainerLow,
                                                ),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Icon(
                                            imageVector = FolderIcon,
                                            contentDescription = null,
                                            modifier = Modifier.size(24.dp),
                                            tint = MaterialTheme.colorScheme.onSurface,
                                        )
                                    }
                                    Spacer(modifier = Modifier.width(16.dp))
                                    Text(
                                        choice.title,
                                        fontSize = 16.sp,
                                        color = MaterialTheme.colorScheme.onSurface,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {},
            dismissButton = {
                TextButton(onClick = onDismiss) { Text("取消") }
            },
        )
    }

    private companion object {
        const val PREFS_NAME = "ella_bookmarks"
        const val PREF_KEY_SORT = "sort"
        const val SEARCH_LIMIT = 200
        const val DESKTOP_VIRTUAL_GUID = "ella-desktop-root"
    }
}

// ---- 手写矢量图标（不引 material-icons 依赖，颜色由调用处 tint 走 colorScheme）----

private fun strokeIcon(name: String, block: PathBuilder.() -> Unit): ImageVector =
    ImageVector.Builder(
        name = name,
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).apply {
        path(
            fill = null,
            stroke = SolidColor(Color.Black),
            strokeLineWidth = 1.8f,
            strokeLineCap = StrokeCap.Round,
            strokeLineJoin = StrokeJoin.Round,
            pathBuilder = block,
        )
    }.build()

private fun PathBuilder.circle(cx: Float, cy: Float, r: Float) {
    moveTo(cx - r, cy)
    arcTo(r, r, 0f, true, true, cx + r, cy)
    arcTo(r, r, 0f, true, true, cx - r, cy)
    close()
}

private val SortIcon: ImageVector =
    strokeIcon("EllaSort") {
        moveTo(4f, 6f)
        horizontalLineTo(14f)
        moveTo(4f, 12f)
        horizontalLineTo(11f)
        moveTo(4f, 18f)
        horizontalLineTo(8f)
        moveTo(17f, 5f)
        verticalLineTo(18f)
        moveTo(13.5f, 14.5f)
        lineTo(17f, 18f)
        lineTo(20.5f, 14.5f)
    }

private val NewIcon: ImageVector =
    strokeIcon("EllaNew") {
        moveTo(12f, 5f)
        verticalLineTo(19f)
        moveTo(5f, 12f)
        horizontalLineTo(19f)
    }

private val MoreIcon: ImageVector =
    ImageVector.Builder(
        name = "EllaMore",
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).apply {
        path(fill = SolidColor(Color.Black)) {
            circle(12f, 5f, 1.6f)
            circle(12f, 12f, 1.6f)
            circle(12f, 19f, 1.6f)
        }
    }.build()

private val BackIcon: ImageVector =
    strokeIcon("EllaBack") {
        moveTo(15f, 5f)
        lineTo(8f, 12f)
        lineTo(15f, 19f)
    }

private val SearchIcon: ImageVector =
    strokeIcon("EllaSearch") {
        circle(11f, 11f, 6.5f)
        moveTo(15.8f, 15.8f)
        lineTo(20f, 20f)
    }

// 书签文件夹是实心文件夹（非描边），轮廓手写。
private val FolderIcon: ImageVector =
    ImageVector.Builder(
        name = "EllaFolder",
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).apply {
        path(fill = SolidColor(Color.Black)) {
            // 宽扁比例与短斜边照参考截图实测：宽 19、高 14，标签斜边 1.2
            moveTo(9.6f, 5f)
            horizontalLineTo(4.5f)
            curveTo(3.4f, 5f, 2.5f, 5.9f, 2.5f, 7f)
            verticalLineTo(17f)
            curveTo(2.5f, 18.1f, 3.4f, 19f, 4.5f, 19f)
            horizontalLineTo(19.5f)
            curveTo(20.6f, 19f, 21.5f, 18.1f, 21.5f, 17f)
            verticalLineTo(9f)
            curveTo(21.5f, 7.9f, 20.6f, 7f, 19.5f, 7f)
            horizontalLineTo(11.5f)
            lineTo(10.65f, 5.75f)
            curveTo(10.35f, 5.25f, 10.1f, 5f, 9.6f, 5f)
            close()
        }
    }.build()

private val CheckIcon: ImageVector =
    strokeIcon("EllaCheck") {
        moveTo(5f, 12.5f)
        lineTo(10f, 17.5f)
        lineTo(19f, 6.5f)
    }

private val ClearIcon: ImageVector =
    strokeIcon("EllaClear") {
        moveTo(6f, 6f)
        lineTo(18f, 18f)
        moveTo(18f, 6f)
        lineTo(6f, 18f)
    }
