/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.bookmarks

import java.io.ByteArrayOutputStream
import java.io.InputStream

/**
 * 一次导入的对账结果。
 *
 * [addedBookmarks] 新增书签、[addedFolders] 新增文件夹、
 * [reusedFolders] 合并复用的已有文件夹、[duplicateBookmarks]
 * 同文件夹同标题同网址判重跳过的书签、[invalidEntries]
 * 无效条目（非 http/https、网址损坏、缺 HREF 等）。
 * [batchId] 是导入批次 id，传给
 * [EllaBookmarkStorage.undoImport] 可撤销本次导入；
 * 本次没有新建任何节点时为 null。[createdNodeIds] 是新建节点 id 明细。
 */
data class EllaBookmarkImportResult(
    val batchId: Long?,
    val addedBookmarks: Int,
    val addedFolders: Int,
    val reusedFolders: Int,
    val duplicateBookmarks: Int,
    val invalidEntries: Int,
    val createdNodeIds: List<Long>,
) {
    /** 文件里解析到的条目总数（书签加文件夹）。 */
    val totalEntries: Int
        get() = addedBookmarks + addedFolders + reusedFolders +
            duplicateBookmarks + invalidEntries
}

/**
 * Netscape 书签 HTML（Chrome / Firefox / Edge 导出的 bookmarks.html 格式）
 * 的导入与导出。自写解析器，零新依赖，不用上游 lib-bookmark-parser-jsoup。
 *
 * 全部是同步 API，UI 层须在 IO 调度上调用。
 */
object EllaBookmarksHtml {

    /** 导入文件大小上限：20 MB。 */
    const val MAX_IMPORT_BYTES: Int = 20 * 1024 * 1024

    /** 导入条目上限：书签与文件夹合计 20000 条。 */
    const val MAX_IMPORT_ENTRIES: Int = 20000

    /** 导出迭代遍历的栈帧。 */
    private class ExportFrame(
        val parentId: Long,
        var index: Int,
        val depth: Int,
    )

    // ---- 导出 ----

    /**
     * 把 [rootFolderId] 下的整棵树导出为 Netscape 书签 HTML，
     * 保留层级与手动顺序，ADD_DATE / LAST_MODIFIED 为秒级时间戳，
     * 标题与网址做 HTML 转义。默认导出全部书签。
     * [rootFolderId] 本身不作为文件夹写出，只写它的子节点。
     */
    fun export(
        storage: EllaBookmarkStorage,
        rootFolderId: Long = EllaBookmarkStorage.ROOT_ID,
    ): String {
        val root = storage.getNode(rootFolderId)
            ?: throw IllegalArgumentException("文件夹不存在：$rootFolderId")
        require(root.isFolder) { "只能导出文件夹：$rootFolderId" }

        val childrenByParent = storage.getAllNodes()
            .groupBy { it.parentId }
            .mapValues { (_, children) ->
                children.sortedWith(compareBy({ it.position }, { it.id }))
            }

        return buildString {
            appendLine("<!DOCTYPE NETSCAPE-Bookmark-file-1>")
            appendLine(
                "<META HTTP-EQUIV=\"Content-Type\" " +
                    "CONTENT=\"text/html; charset=UTF-8\">",
            )
            appendLine("<TITLE>Bookmarks</TITLE>")
            appendLine("<H1>Bookmarks</H1>")
            appendLine("<DL><p>")

            // 迭代遍历，避免深层嵌套时递归爆栈。
            val stack = mutableListOf(ExportFrame(rootFolderId, 0, 0))
            while (stack.isNotEmpty()) {
                val frame = stack[stack.lastIndex]
                val children = childrenByParent[frame.parentId].orEmpty()
                if (frame.index < children.size) {
                    val node = children[frame.index]
                    frame.index++
                    val indent = "    ".repeat(frame.depth + 1)
                    if (node.isFolder) {
                        append(indent)
                        append("<DT><H3 ADD_DATE=\"")
                        append(node.createdAt / 1000)
                        append("\" LAST_MODIFIED=\"")
                        append(node.modifiedAt / 1000)
                        append("\">")
                        append(escapeText(node.title))
                        appendLine("</H3>")
                        append(indent)
                        appendLine("<DL><p>")
                        stack.add(ExportFrame(node.id, 0, frame.depth + 1))
                    } else {
                        val url = node.url.orEmpty()
                        append(indent)
                        append("<DT><A HREF=\"")
                        append(escapeAttribute(url))
                        append("\" ADD_DATE=\"")
                        append(node.createdAt / 1000)
                        append("\" LAST_MODIFIED=\"")
                        append(node.modifiedAt / 1000)
                        append("\">")
                        append(escapeText(node.title.ifBlank { url }))
                        appendLine("</A>")
                    }
                } else {
                    stack.removeAt(stack.lastIndex)
                    append("    ".repeat(frame.depth))
                    appendLine("</DL><p>")
                }
            }
        }
    }

    // ---- 导入 ----

    /**
     * 从输入流导入。按 UTF-8 解码（损坏字节替换），超过
     * [MAX_IMPORT_BYTES] 抛 [IllegalArgumentException] 且不导入任何内容。
     * 调用方负责关闭输入流。
     */
    fun import(
        storage: EllaBookmarkStorage,
        input: InputStream,
        targetFolderId: Long = EllaBookmarkStorage.ROOT_ID,
    ): EllaBookmarkImportResult {
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(8192)
        var total = 0
        while (true) {
            val read = input.read(buffer)
            if (read < 0) break
            total += read
            require(total <= MAX_IMPORT_BYTES) {
                "导入文件超过 ${MAX_IMPORT_BYTES / (1024 * 1024)} MB 上限"
            }
            output.write(buffer, 0, read)
        }
        val html = String(output.toByteArray(), Charsets.UTF_8)
        return import(storage, html, targetFolderId)
    }

    /**
     * 合并导入 Netscape 书签 HTML 到 [targetFolderId] 下，整批一个事务：
     * 中途失败（含超过 [MAX_IMPORT_ENTRIES] 条上限）整体回滚，不留半成品。
     *
     * 合并规则：同父文件夹下同名文件夹复用已有文件夹；
     * 同文件夹、同标题、同规范化网址的书签判为重复跳过；
     * 只接受 http/https，网址中的密码剥掉；javascript:、place:、
     * data: 等一律计入无效条目。ADD_DATE 还原为创建时间。
     */
    fun import(
        storage: EllaBookmarkStorage,
        html: String,
        targetFolderId: Long = EllaBookmarkStorage.ROOT_ID,
    ): EllaBookmarkImportResult {
        require(html.toByteArray(Charsets.UTF_8).size <= MAX_IMPORT_BYTES) {
            "导入文件超过 ${MAX_IMPORT_BYTES / (1024 * 1024)} MB 上限"
        }
        val target = storage.getNode(targetFolderId)
            ?: throw IllegalArgumentException("目标文件夹不存在：$targetFolderId")
        require(target.isFolder) { "导入目标不是文件夹：$targetFolderId" }

        val text = html.removePrefix("\uFEFF")
        return storage.inTransaction {
            Importer(storage, targetFolderId).run(text)
        }
    }

    /**
     * 流式解析状态机：扫标签，H3 是文件夹、紧跟的 DL 是它的子列表、
     * A 是书签。边解析边写入（已在导入事务内）。
     */
    private class Importer(
        private val storage: EllaBookmarkStorage,
        targetFolderId: Long,
    ) {
        private val folderStack = mutableListOf(targetFolderId)
        private var dlDepth = 0
        private var pendingFolder: PendingFolder? = null

        private var captureKind: CaptureKind? = null
        private val captureText = StringBuilder()
        private var captureHref: String? = null
        private var captureAddDate: Long? = null

        private var entryCount = 0
        private var addedBookmarks = 0
        private var addedFolders = 0
        private var reusedFolders = 0
        private var duplicateBookmarks = 0
        private var invalidEntries = 0
        private val createdNodeIds = mutableListOf<Long>()

        private data class PendingFolder(val title: String, val createdAt: Long)

        private enum class CaptureKind { FOLDER, BOOKMARK }

        fun run(html: String): EllaBookmarkImportResult {
            var index = 0
            while (index < html.length) {
                val tagStart = html.indexOf('<', index)
                if (tagStart < 0) {
                    appendText(html.substring(index))
                    break
                }
                if (tagStart > index) {
                    appendText(html.substring(index, tagStart))
                }
                if (html.startsWith("<!--", tagStart)) {
                    val commentEnd = html.indexOf("-->", tagStart + 4)
                    index = if (commentEnd < 0) html.length else commentEnd + 3
                    continue
                }
                val tagEnd = findTagEnd(html, tagStart)
                if (tagEnd < 0) break
                handleTag(html.substring(tagStart + 1, tagEnd))
                index = tagEnd + 1
            }
            finalizeCapture()
            materializePendingFolder(push = false)

            val batchId = if (createdNodeIds.isEmpty()) {
                null
            } else {
                storage.recordImportBatch(createdNodeIds)
            }
            return EllaBookmarkImportResult(
                batchId = batchId,
                addedBookmarks = addedBookmarks,
                addedFolders = addedFolders,
                reusedFolders = reusedFolders,
                duplicateBookmarks = duplicateBookmarks,
                invalidEntries = invalidEntries,
                createdNodeIds = createdNodeIds.toList(),
            )
        }

        private fun handleTag(rawTag: String) {
            val tag = rawTag.trim()
            if (tag.isEmpty() || tag.startsWith("!") || tag.startsWith("?")) return
            val closing = tag.startsWith("/")
            val name = tag.removePrefix("/")
                .takeWhile { it.isLetterOrDigit() }
                .uppercase()
            when (name) {
                "DL" -> if (closing) onCloseList() else onOpenList()
                "DT" -> if (!closing) materializePendingFolder(push = false)
                "H3" -> if (closing) {
                    finalizeCapture()
                } else {
                    finalizeCapture()
                    materializePendingFolder(push = false)
                    startCapture(CaptureKind.FOLDER, tag)
                }
                "A" -> if (closing) {
                    finalizeCapture()
                } else {
                    finalizeCapture()
                    materializePendingFolder(push = false)
                    startCapture(CaptureKind.BOOKMARK, tag)
                }
                // 其余标签（DD 描述、HR 分隔线、META 等）忽略；
                // 描述文字不在捕获状态内，自然不会被当成标题。
            }
        }

        private fun onOpenList() {
            dlDepth++
            when {
                pendingFolder != null -> materializePendingFolder(push = true)
                // 没有对应 H3 的嵌套 DL：当作同一文件夹的分组，
                // 压一个相同父节点，保证 </DL> 时栈平衡。
                dlDepth > 1 -> folderStack.add(folderStack.last())
                // 最外层 DL 就是目标文件夹本身，不压栈。
            }
        }

        private fun onCloseList() {
            // 文件夹声明了却没有子列表（空文件夹）：先落到当前父节点。
            materializePendingFolder(push = false)
            if (dlDepth > 0) dlDepth--
            if (folderStack.size > 1) {
                folderStack.removeAt(folderStack.lastIndex)
            }
        }

        private fun startCapture(kind: CaptureKind, tag: String) {
            captureKind = kind
            captureText.setLength(0)
            captureHref = if (kind == CaptureKind.BOOKMARK) {
                attribute(tag, HREF_PATTERN)?.let { decodeEntities(it) }
            } else {
                null
            }
            captureAddDate = attribute(tag, ADD_DATE_PATTERN)?.toLongOrNull()
        }

        private fun appendText(text: String) {
            if (captureKind != null) {
                captureText.append(text)
            }
        }

        private fun finalizeCapture() {
            val kind = captureKind ?: return
            captureKind = null
            val title = decodeEntities(captureText.toString()).trim()
            val createdAt = addDateToMillis(captureAddDate)
            captureText.setLength(0)
            countEntry()
            when (kind) {
                CaptureKind.FOLDER -> {
                    pendingFolder = PendingFolder(
                        title = title.ifEmpty { "未命名文件夹" },
                        createdAt = createdAt,
                    )
                }
                CaptureKind.BOOKMARK -> addBookmark(title, captureHref, createdAt)
            }
            captureHref = null
            captureAddDate = null
        }

        private fun addBookmark(title: String, href: String?, createdAt: Long) {
            val sanitized = href?.let { EllaBookmarkUrls.sanitize(it) }
            if (sanitized == null) {
                invalidEntries++
                return
            }
            val parentId = folderStack.last()
            val name = title.ifEmpty {
                EllaBookmarkUrls.hostOf(sanitized) ?: sanitized
            }
            val normalized = EllaBookmarkUrls.normalize(sanitized)
            if (storage.findChildBookmark(parentId, name, normalized) != null) {
                duplicateBookmarks++
                return
            }
            val id = storage.insertImportedBookmark(
                parentId = parentId,
                title = name,
                sanitizedUrl = sanitized,
                normalizedUrl = normalized,
                createdAt = createdAt,
            )
            addedBookmarks++
            createdNodeIds.add(id)
        }

        /**
         * 把待定的文件夹声明落库：同父同名已有文件夹则复用，
         * 否则新建。[push] 为 true 时压栈，后续条目进这个文件夹。
         */
        private fun materializePendingFolder(push: Boolean) {
            val pending = pendingFolder ?: return
            pendingFolder = null
            val parentId = folderStack.last()
            val existing = storage.findChildFolder(parentId, pending.title)
            val folderId = if (existing != null) {
                reusedFolders++
                existing.id
            } else {
                val id = storage.insertImportedFolder(
                    parentId = parentId,
                    title = pending.title,
                    createdAt = pending.createdAt,
                )
                addedFolders++
                createdNodeIds.add(id)
                id
            }
            if (push) {
                folderStack.add(folderId)
            }
        }

        private fun countEntry() {
            entryCount++
            require(entryCount <= MAX_IMPORT_ENTRIES) {
                "导入条目超过 $MAX_IMPORT_ENTRIES 条上限，已取消导入"
            }
        }

        /** ADD_DATE 是秒级时间戳；个别导出器写毫秒，做兼容并夹到合理范围。 */
        private fun addDateToMillis(addDate: Long?): Long {
            val now = System.currentTimeMillis()
            if (addDate == null || addDate <= 0) return now
            val millis = if (addDate > 10_000_000_000L) addDate else addDate * 1000
            return millis.coerceIn(0, now)
        }

        /** 从标签原文里取属性值，支持双引号、单引号与无引号。 */
        private fun attribute(tag: String, pattern: Regex): String? {
            val match = pattern.find(tag) ?: return null
            return match.groupValues[1].ifEmpty {
                match.groupValues[2].ifEmpty { match.groupValues[3] }
            }
        }

        private companion object {
            private fun decodeEntities(text: String): String {
                if (!text.contains('&')) return text
                var result = NUMERIC_ENTITY.replace(text) { match ->
                    val code = if (match.groupValues[1].isNotEmpty()) {
                        match.groupValues[1].toIntOrNull()
                    } else {
                        match.groupValues[2].toIntOrNull(16)
                    }
                    if (code != null && code in 0..0x10FFFF) {
                        String(Character.toChars(code))
                    } else {
                        match.value
                    }
                }
                result = result
                    .replace("&nbsp;", " ")
                    .replace("&lt;", "<")
                    .replace("&gt;", ">")
                    .replace("&quot;", "\"")
                    .replace("&apos;", "'")
                    // &amp; 最后解，避免把 &amp;lt; 二次解成 <。
                    .replace("&amp;", "&")
                return result
        }

        private val NUMERIC_ENTITY = Regex("&#(\\d+);|&#x([0-9a-fA-F]+);")

        private val HREF_PATTERN = attributePattern("href")
        private val ADD_DATE_PATTERN = attributePattern("add_date")

        private fun attributePattern(name: String): Regex = Regex(
            "(?i)(?:^|\\s)" + Regex.escape(name) +
                "\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+))",
        )
        }
    }

    /** 找标签结束的 `>`，跳过属性引号内的 `>`。找不到返回 -1。 */
    private fun findTagEnd(html: String, tagStart: Int): Int {
        var quote: Char? = null
        var index = tagStart + 1
        while (index < html.length) {
            val char = html[index]
            when {
                quote != null -> if (char == quote) quote = null
                char == '"' || char == '\'' -> quote = char
                char == '>' -> return index
            }
            index++
        }
        return -1
    }

    private fun escapeText(text: String): String = text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")

    private fun escapeAttribute(text: String): String = escapeText(text)
        .replace("\"", "&quot;")
}
