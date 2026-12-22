/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.bookmarks

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.net.IDN
import java.net.URI

/** 书签节点类型。 */
enum class EllaBookmarkType(val dbValue: String) {
    FOLDER("folder"),
    BOOKMARK("bookmark"),
    ;

    companion object {
        fun fromDb(value: String): EllaBookmarkType =
            if (value == FOLDER.dbValue) FOLDER else BOOKMARK
    }
}

/**
 * 子节点排序方式。所有排序都把文件夹排在书签前面，
 * 同组内再按所选规则排。MANUAL 是用户手动拖动的顺序（position）。
 */
enum class EllaBookmarkSort {
    MANUAL,
    NEWEST,
    OLDEST,
    NAME_ASC,
    NAME_DESC,
    RECENT_OPENED,
}

/**
 * 一个书签树节点。文件夹的 [url] 与 [normalizedUrl] 为 null；
 * 根节点的 [parentId] 为 null，其余节点的 [parentId] 是所属文件夹 id。
 * 时间均为毫秒时间戳，[lastOpenedAt] 为 null 表示从未打开过。
 */
data class EllaBookmarkNode(
    val id: Long,
    val parentId: Long?,
    val type: EllaBookmarkType,
    val title: String,
    val url: String?,
    val normalizedUrl: String?,
    val position: Int,
    val createdAt: Long,
    val modifiedAt: Long,
    val lastOpenedAt: Long?,
) {
    val isFolder: Boolean get() = type == EllaBookmarkType.FOLDER
    val isBookmark: Boolean get() = type == EllaBookmarkType.BOOKMARK
}

/** 书签与文件夹的总数（不含根节点）。 */
data class EllaBookmarkCounts(
    val bookmarks: Int,
    val folders: Int,
) {
    val total: Int get() = bookmarks + folders
}

/**
 * 一次导入的批次记录。[nodeIds] 是这次导入新建的全部节点 id
 * （复用的已有文件夹不在内），撤销导入时按它删除。
 */
data class EllaImportBatch(
    val id: Long,
    val createdAt: Long,
    val nodeIds: List<Long>,
)

/**
 * Ella 书签数据层：框架 SQLite，零新依赖。
 *
 * 树形结构存一张 bookmark_nodes 表，根节点固定 id 为 [ROOT_ID]，
 * 顶层书签与文件夹的 parent_id 都是 [ROOT_ID]。position 是同一
 * 文件夹内的手动顺序，始终保持 0..n-1 连续。
 *
 * 全部是同步 API，内部用锁串行化，写操作都在事务里完成。
 * UI 层必须在 IO 调度上调用，不要在主线程调用。
 * 建议应用级持有一个单例，不要每个界面各建一个。
 *
 * 只接受 http/https 网址；存入前剥掉网址里的密码（保留用户名），
 * normalized_url 用于判重与「是否已收藏」判断。
 */
class EllaBookmarkStorage(
    context: Context,
    databaseName: String = DEFAULT_DATABASE_NAME,
) : SQLiteOpenHelper(context.applicationContext, databaseName, null, DATABASE_VERSION) {

    private val lock = Any()

    override fun onConfigure(db: SQLiteDatabase) {
        super.onConfigure(db)
        db.setForeignKeyConstraintsEnabled(true)
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE bookmark_nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id INTEGER REFERENCES bookmark_nodes(id) ON DELETE CASCADE,
                type TEXT NOT NULL CHECK (type IN ('folder', 'bookmark')),
                title TEXT NOT NULL DEFAULT '',
                url TEXT,
                normalized_url TEXT,
                position INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL,
                modified_at INTEGER NOT NULL,
                last_opened_at INTEGER
            )
            """.trimIndent(),
        )
        db.execSQL(
            "CREATE INDEX idx_bookmark_parent_position " +
                "ON bookmark_nodes(parent_id, position)",
        )
        db.execSQL(
            "CREATE INDEX idx_bookmark_normalized_url " +
                "ON bookmark_nodes(normalized_url)",
        )
        db.execSQL(
            "CREATE INDEX idx_bookmark_parent_title " +
                "ON bookmark_nodes(parent_id, type, title)",
        )
        db.execSQL(
            """
            CREATE TABLE bookmark_import_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at INTEGER NOT NULL,
                node_ids TEXT NOT NULL
            )
            """.trimIndent(),
        )
        ensureRoot(db)
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // v1 是首版，没有历史版本。后续升版在这里写迁移，不要删表重建。
    }

    override fun onOpen(db: SQLiteDatabase) {
        super.onOpen(db)
        // 根节点正常情况下建库时已写入且不允许删除，这里只做兜底。
        runCatching { ensureRoot(db) }
    }

    private fun ensureRoot(db: SQLiteDatabase) {
        val now = System.currentTimeMillis()
        val values = ContentValues().apply {
            put("id", ROOT_ID)
            putNull("parent_id")
            put("type", EllaBookmarkType.FOLDER.dbValue)
            put("title", "")
            putNull("url")
            putNull("normalized_url")
            put("position", 0)
            put("created_at", now)
            put("modified_at", now)
            putNull("last_opened_at")
        }
        db.insertWithOnConflict(
            TABLE_NODES,
            null,
            values,
            SQLiteDatabase.CONFLICT_IGNORE,
        )
    }

    // ---- 读取 ----

    /** 根节点，固定存在。 */
    fun getRoot(): EllaBookmarkNode = synchronized(lock) {
        getNodeInternal(readableDatabase, ROOT_ID)
            ?: error("书签根节点缺失")
    }

    /** 按 id 取节点，不存在返回 null。 */
    fun getNode(id: Long): EllaBookmarkNode? = synchronized(lock) {
        getNodeInternal(readableDatabase, id)
    }

    /**
     * 取某文件夹的直接子节点，文件夹在上。
     * [parentId] 不存在或不是文件夹时返回空列表。
     */
    fun getChildren(
        parentId: Long = ROOT_ID,
        sort: EllaBookmarkSort = EllaBookmarkSort.MANUAL,
    ): List<EllaBookmarkNode> = synchronized(lock) {
        queryNodes(
            readableDatabase,
            "parent_id = ?",
            arrayOf(parentId.toString()),
            orderBy(sort),
        )
    }

    /**
     * 全部节点（含根节点），按 parent_id、position 排列，
     * 供导出与整树遍历用；同一父节点内即手动顺序。
     */
    fun getAllNodes(): List<EllaBookmarkNode> = synchronized(lock) {
        queryNodes(readableDatabase, null, null, "parent_id ASC, position ASC, id ASC")
    }

    /**
     * 从顶层到该节点的路径（不含根节点，含节点本身），
     * 供搜索结果显示所在位置、面包屑导航用。节点不存在返回空列表。
     */
    fun getPath(id: Long): List<EllaBookmarkNode> = synchronized(lock) {
        val db = readableDatabase
        val path = mutableListOf<EllaBookmarkNode>()
        val visited = mutableSetOf<Long>()
        var current = getNodeInternal(db, id)
        while (current != null && current.id != ROOT_ID && visited.add(current.id)) {
            path.add(current)
            val parentId = current.parentId ?: break
            current = getNodeInternal(db, parentId)
        }
        path.asReversed()
    }

    /** 某文件夹的直接子节点数。 */
    fun childCount(parentId: Long): Int = synchronized(lock) {
        countWhere(readableDatabase, "parent_id = ?", arrayOf(parentId.toString()))
    }

    /** 书签与文件夹总数（不含根节点）。 */
    fun counts(): EllaBookmarkCounts = synchronized(lock) {
        var bookmarks = 0
        var folders = 0
        readableDatabase.rawQuery(
            "SELECT type, COUNT(*) FROM $TABLE_NODES WHERE id <> ? GROUP BY type",
            arrayOf(ROOT_ID.toString()),
        ).use { cursor ->
            while (cursor.moveToNext()) {
                if (cursor.getString(0) == EllaBookmarkType.FOLDER.dbValue) {
                    folders = cursor.getInt(1)
                } else {
                    bookmarks = cursor.getInt(1)
                }
            }
        }
        EllaBookmarkCounts(bookmarks = bookmarks, folders = folders)
    }

    fun isEmpty(): Boolean = counts().total == 0

    /**
     * 全局搜索：标题、网址（含域名与路径）任一命中即算，
     * 多个关键词以空格分隔、须全部命中。文件夹在上，
     * 其后按最近打开、最近修改排序。空查询返回空列表。
     */
    fun search(query: String, limit: Int = 200): List<EllaBookmarkNode> =
        synchronized(lock) {
            val tokens = query.trim().split(WHITESPACE).filter { it.isNotEmpty() }
            if (tokens.isEmpty()) {
                return@synchronized emptyList()
            }
            val clauses = mutableListOf("id <> ?")
            val args = mutableListOf(ROOT_ID.toString())
            for (token in tokens) {
                clauses.add(
                    "(LOWER(title) LIKE ? ESCAPE '\\' " +
                        "OR LOWER(COALESCE(url, '')) LIKE ? ESCAPE '\\')",
                )
                val pattern = "%" + escapeLike(token.lowercase()) + "%"
                args.add(pattern)
                args.add(pattern)
            }
            queryNodes(
                readableDatabase,
                clauses.joinToString(" AND "),
                args.toTypedArray(),
                "CASE type WHEN 'folder' THEN 0 ELSE 1 END, " +
                    "COALESCE(last_opened_at, 0) DESC, modified_at DESC, id DESC " +
                    "LIMIT ${limit.coerceIn(1, 1000)}",
            )
        }

    /** 该网址是否已被收藏（按规范化网址判断，忽略大小写与默认端口等差异）。 */
    fun isBookmarked(url: String): Boolean = findByUrl(url).isNotEmpty()

    /** 收藏了该网址的全部节点（不同文件夹可重复收藏同一网址）。 */
    fun findByUrl(url: String): List<EllaBookmarkNode> = synchronized(lock) {
        val normalized = normalizeUrl(url) ?: return@synchronized emptyList()
        queryNodes(
            readableDatabase,
            "type = 'bookmark' AND normalized_url = ?",
            arrayOf(normalized),
            "created_at ASC, id ASC",
        )
    }

    // ---- 新增与编辑 ----

    /**
     * 在 [parentId] 下新建文件夹，排在末尾，返回新节点 id。
     * 父节点不存在或不是文件夹、名称为空时抛 [IllegalArgumentException]。
     */
    fun createFolder(parentId: Long = ROOT_ID, title: String): Long =
        writeTransaction { db ->
            requireFolder(db, parentId)
            val name = title.trim()
            require(name.isNotEmpty()) { "文件夹名称不能为空" }
            insertNode(
                db = db,
                parentId = parentId,
                type = EllaBookmarkType.FOLDER,
                title = name,
                url = null,
                normalizedUrl = null,
                createdAt = System.currentTimeMillis(),
            )
        }

    /**
     * 在 [parentId] 下新增书签，排在末尾，返回新节点 id。
     * 标题为空时用域名代替。网址不是 http/https 或无法解析时
     * 抛 [IllegalArgumentException]；网址中的密码会被剥掉。
     * 与已有书签重复时照样新增，判重请先用 [isBookmarked]。
     */
    fun addBookmark(parentId: Long = ROOT_ID, title: String, url: String): Long =
        writeTransaction { db ->
            requireFolder(db, parentId)
            val sanitized = EllaBookmarkUrls.sanitize(url)
                ?: throw IllegalArgumentException("只支持 http/https 网址：$url")
            insertNode(
                db = db,
                parentId = parentId,
                type = EllaBookmarkType.BOOKMARK,
                title = title.trim().ifEmpty {
                    EllaBookmarkUrls.hostOf(sanitized) ?: sanitized
                },
                url = sanitized,
                normalizedUrl = EllaBookmarkUrls.normalize(sanitized),
                createdAt = System.currentTimeMillis(),
            )
        }

    /** 重命名文件夹或书签。根节点不可重命名，名称不能为空。 */
    fun renameNode(id: Long, title: String) {
        writeTransaction { db ->
            require(id != ROOT_ID) { "根节点不可重命名" }
            requireNode(db, id)
            val name = title.trim()
            require(name.isNotEmpty()) { "名称不能为空" }
            updateNodeFields(db, id, ContentValues().apply { put("title", name) })
        }
    }

    /** 编辑书签的标题与网址，规则同 [addBookmark]。 */
    fun updateBookmark(id: Long, title: String, url: String) {
        writeTransaction { db ->
            val node = requireNode(db, id)
            require(node.isBookmark) { "只有书签可以编辑网址" }
            val sanitized = EllaBookmarkUrls.sanitize(url)
                ?: throw IllegalArgumentException("只支持 http/https 网址：$url")
            updateNodeFields(
                db,
                id,
                ContentValues().apply {
                    put(
                        "title",
                        title.trim().ifEmpty {
                            EllaBookmarkUrls.hostOf(sanitized) ?: sanitized
                        },
                    )
                    put("url", sanitized)
                    put("normalized_url", EllaBookmarkUrls.normalize(sanitized))
                },
            )
        }
    }

    /** 记录书签被打开的时间，供 RECENT_OPENED 排序。节点不存在返回 false。 */
    fun markOpened(id: Long, openedAt: Long = System.currentTimeMillis()): Boolean =
        writeTransaction { db ->
            val values = ContentValues().apply { put("last_opened_at", openedAt) }
            db.update(
                TABLE_NODES,
                values,
                "id = ? AND type = 'bookmark'",
                arrayOf(id.toString()),
            ) > 0
        }

    // ---- 移动与排序 ----

    /**
     * 把节点移到 [newParentId] 文件夹的 [newPosition] 处
     * （手动顺序下标，越界自动夹到首尾；为 null 时排到末尾）。
     * 同文件夹内移动即手动排序。目标是节点自身或其子孙文件夹时
     * 抛 [IllegalArgumentException]，防止成环。根节点不可移动。
     */
    fun moveNode(id: Long, newParentId: Long, newPosition: Int? = null) {
        writeTransaction { db ->
            require(id != ROOT_ID) { "根节点不可移动" }
            val node = requireNode(db, id)
            requireFolder(db, newParentId)
            require(!isAncestorOrSelf(parentMap(db), id, newParentId)) {
                "不能把文件夹移到它自己或它的子文件夹里"
            }
            val oldParentId = node.parentId ?: ROOT_ID
            val targetIds = childIds(db, newParentId)
                .filter { it != id }
                .toMutableList()
            val insertAt = (newPosition ?: targetIds.size)
                .coerceIn(0, targetIds.size)
            targetIds.add(insertAt, id)
            if (oldParentId != newParentId) {
                writePositions(db, oldParentId, childIds(db, oldParentId).filter { it != id })
            }
            writePositions(db, newParentId, targetIds)
            updateNodeFields(
                db,
                id,
                ContentValues().apply { put("parent_id", newParentId) },
            )
        }
    }

    /** 在同一文件夹内调整手动顺序，等价于同父节点的 [moveNode]。 */
    fun reorderNode(id: Long, newPosition: Int) {
        val node = getNode(id) ?: throw IllegalArgumentException("节点不存在：$id")
        val parentId = node.parentId
            ?: throw IllegalArgumentException("根节点不可排序")
        moveNode(id, parentId, newPosition)
    }

    /**
     * 多选批量移动：把 [ids] 按传入顺序排到 [newParentId] 末尾，
     * 返回实际移动的节点数。选中集合里父子同时被选时只移父节点
     * （子节点随父节点一起走）。任一节点会成环时整体失败、
     * 不移动任何节点。根节点与不存在的 id 会被忽略。
     */
    fun moveNodes(ids: List<Long>, newParentId: Long): Int =
        writeTransaction { db ->
            requireFolder(db, newParentId)
            val topLevel = topLevelIds(db, ids)
            val parents = parentMap(db)
            for (id in topLevel) {
                require(!isAncestorOrSelf(parents, id, newParentId)) {
                    "不能把文件夹移到它自己或它的子文件夹里"
                }
            }
            if (topLevel.isEmpty()) {
                return@writeTransaction 0
            }
            val movedSet = topLevel.toSet()
            val sourceParents = topLevel
                .mapNotNull { getNodeInternal(db, it)?.parentId }
                .toSet()
            val targetIds = childIds(db, newParentId)
                .filter { it !in movedSet }
                .toMutableList()
            targetIds.addAll(topLevel)
            writePositions(db, newParentId, targetIds)
            for (id in topLevel) {
                updateNodeFields(
                    db,
                    id,
                    ContentValues().apply { put("parent_id", newParentId) },
                )
            }
            for (parentId in sourceParents) {
                if (parentId != newParentId) {
                    writePositions(
                        db,
                        parentId,
                        childIds(db, parentId).filter { it !in movedSet },
                    )
                }
            }
            topLevel.size
        }

    // ---- 删除 ----

    /**
     * 删除节点，文件夹连同整棵子树一起删，返回删除的节点数。
     * 节点不存在返回 0。根节点不可删除（抛异常），清空请用 [clearAll]。
     */
    fun deleteNode(id: Long): Int = deleteNodes(listOf(id))

    /**
     * 多选批量删除，返回删除的节点总数（含子树）。
     * 父子同时被选时只按父节点算一次。根节点与不存在的 id 被忽略，
     * 但单独传根节点时抛异常，避免误以为清空成功。
     */
    fun deleteNodes(ids: List<Long>): Int = writeTransaction { db ->
        require(!(ids.size == 1 && ids[0] == ROOT_ID)) { "根节点不可删除" }
        val topLevel = topLevelIds(db, ids)
        if (topLevel.isEmpty()) {
            return@writeTransaction 0
        }
        val subtreeIds = mutableSetOf<Long>()
        for (id in topLevel) {
            collectSubtreeIds(db, id, subtreeIds)
        }
        val affectedParents = topLevel
            .mapNotNull { getNodeInternal(db, it)?.parentId }
            .toSet()
        deleteByIds(db, subtreeIds)
        for (parentId in affectedParents) {
            writePositions(db, parentId, childIds(db, parentId))
        }
        subtreeIds.size
    }

    /** 清空全部书签与文件夹（保留根节点），同时清掉导入批次记录。返回删除的节点数。 */
    fun clearAll(): Int = writeTransaction { db ->
        val deleted = countWhere(db, "id <> ?", arrayOf(ROOT_ID.toString()))
        db.delete(TABLE_NODES, "id <> ?", arrayOf(ROOT_ID.toString()))
        db.delete(TABLE_IMPORT_BATCHES, null, null)
        deleted
    }

    // ---- 导入批次与撤销 ----

    /** 取导入批次记录，不存在返回 null。 */
    fun getImportBatch(batchId: Long): EllaImportBatch? = synchronized(lock) {
        readableDatabase.rawQuery(
            "SELECT id, created_at, node_ids FROM $TABLE_IMPORT_BATCHES WHERE id = ?",
            arrayOf(batchId.toString()),
        ).use { cursor ->
            if (cursor.moveToFirst()) cursor.toImportBatch() else null
        }
    }

    /** 最近一次导入的批次记录，没有导入过返回 null。 */
    fun latestImportBatch(): EllaImportBatch? = synchronized(lock) {
        readableDatabase.rawQuery(
            "SELECT id, created_at, node_ids FROM $TABLE_IMPORT_BATCHES " +
                "ORDER BY id DESC LIMIT 1",
            null,
        ).use { cursor ->
            if (cursor.moveToFirst()) cursor.toImportBatch() else null
        }
    }

    /**
     * 撤销一次导入：删除该批次新建的节点，返回删除数。
     * 导入后被移动或改名的节点仍按 id 删除；导入的文件夹里
     * 后来新增了内容时，该文件夹保留、只删导入进来的节点。
     * 批次不存在返回 0。撤销后批次记录一并删除，不能重复撤销。
     */
    fun undoImport(batchId: Long): Int = writeTransaction { db ->
        val batch = db.rawQuery(
            "SELECT id, created_at, node_ids FROM $TABLE_IMPORT_BATCHES WHERE id = ?",
            arrayOf(batchId.toString()),
        ).use { cursor ->
            if (cursor.moveToFirst()) cursor.toImportBatch() else null
        } ?: return@writeTransaction 0

        val importedIds = batch.nodeIds.toSet()
        val nodesById = queryNodes(db, null, null, "id ASC").associateBy { it.id }
        val existing = importedIds.filter { it in nodesById && it != ROOT_ID }
        val affectedParents = existing
            .mapNotNull { nodesById[it]?.parentId }
            .toSet()

        var deleted = 0
        // 先删书签，再从深到浅删已变空的导入文件夹。
        val bookmarkIds = existing.filter { nodesById[it]?.isBookmark == true }
        deleteByIds(db, bookmarkIds)
        deleted += bookmarkIds.size

        val folderIds = existing
            .filter { nodesById[it]?.isFolder == true }
            .sortedByDescending { depthOf(it, nodesById) }
        for (folderId in folderIds) {
            if (childCountInternal(db, folderId) == 0) {
                deleteByIds(db, listOf(folderId))
                deleted++
            }
        }

        db.delete(TABLE_IMPORT_BATCHES, "id = ?", arrayOf(batchId.toString()))
        for (parentId in affectedParents) {
            if (getNodeInternal(db, parentId) != null) {
                writePositions(db, parentId, childIds(db, parentId))
            }
        }
        deleted
    }

    // ---- 供 EllaBookmarksHtml 导入使用的内部接口 ----

    /** 在一个事务里执行 [block]，供导入整批写入、失败整体回滚。 */
    internal fun <T> inTransaction(block: () -> T): T =
        writeTransaction { block() }

    /** 同父文件夹下同名的已有文件夹（导入合并时复用），没有返回 null。 */
    internal fun findChildFolder(parentId: Long, title: String): EllaBookmarkNode? =
        synchronized(lock) {
            queryNodes(
                readableDatabase,
                "parent_id = ? AND type = 'folder' AND title = ?",
                arrayOf(parentId.toString(), title),
                "position ASC, id ASC LIMIT 1",
            ).firstOrNull()
        }

    /** 同文件夹、同标题、同规范化网址的已有书签（导入判重），没有返回 null。 */
    internal fun findChildBookmark(
        parentId: Long,
        title: String,
        normalizedUrl: String,
    ): EllaBookmarkNode? = synchronized(lock) {
        queryNodes(
            readableDatabase,
            "parent_id = ? AND type = 'bookmark' AND title = ? AND normalized_url = ?",
            arrayOf(parentId.toString(), title, normalizedUrl),
            "position ASC, id ASC LIMIT 1",
        ).firstOrNull()
    }

    /** 导入时新建文件夹，[createdAt] 来自导入文件的 ADD_DATE。 */
    internal fun insertImportedFolder(
        parentId: Long,
        title: String,
        createdAt: Long,
    ): Long = synchronized(lock) {
        insertNode(
            db = writableDatabase,
            parentId = parentId,
            type = EllaBookmarkType.FOLDER,
            title = title,
            url = null,
            normalizedUrl = null,
            createdAt = createdAt,
        )
    }

    /** 导入时新建书签，网址须已清洗并规范化（见 [EllaBookmarkUrls]）。 */
    internal fun insertImportedBookmark(
        parentId: Long,
        title: String,
        sanitizedUrl: String,
        normalizedUrl: String,
        createdAt: Long,
    ): Long = synchronized(lock) {
        insertNode(
            db = writableDatabase,
            parentId = parentId,
            type = EllaBookmarkType.BOOKMARK,
            title = title,
            url = sanitizedUrl,
            normalizedUrl = normalizedUrl,
            createdAt = createdAt,
        )
    }

    /** 记录导入批次，返回批次 id。须在导入事务内调用。 */
    internal fun recordImportBatch(nodeIds: List<Long>): Long = synchronized(lock) {
        val values = ContentValues().apply {
            put("created_at", System.currentTimeMillis())
            put("node_ids", nodeIds.joinToString(","))
        }
        writableDatabase.insertOrThrow(TABLE_IMPORT_BATCHES, null, values)
    }

    // ---- 内部实现 ----

    private fun <T> writeTransaction(block: (SQLiteDatabase) -> T): T =
        synchronized(lock) {
            val db = writableDatabase
            if (db.inTransaction()) {
                block(db)
            } else {
                db.beginTransaction()
                try {
                    val result = block(db)
                    db.setTransactionSuccessful()
                    result
                } finally {
                    db.endTransaction()
                }
            }
        }

    private fun insertNode(
        db: SQLiteDatabase,
        parentId: Long,
        type: EllaBookmarkType,
        title: String,
        url: String?,
        normalizedUrl: String?,
        createdAt: Long,
    ): Long {
        val values = ContentValues().apply {
            put("parent_id", parentId)
            put("type", type.dbValue)
            put("title", title)
            if (url == null) putNull("url") else put("url", url)
            if (normalizedUrl == null) {
                putNull("normalized_url")
            } else {
                put("normalized_url", normalizedUrl)
            }
            put("position", nextPosition(db, parentId))
            put("created_at", createdAt)
            put("modified_at", createdAt)
            putNull("last_opened_at")
        }
        return db.insertOrThrow(TABLE_NODES, null, values)
    }

    private fun updateNodeFields(db: SQLiteDatabase, id: Long, values: ContentValues) {
        values.put("modified_at", System.currentTimeMillis())
        db.update(TABLE_NODES, values, "id = ?", arrayOf(id.toString()))
    }

    private fun nextPosition(db: SQLiteDatabase, parentId: Long): Int =
        db.rawQuery(
            "SELECT COALESCE(MAX(position), -1) + 1 FROM $TABLE_NODES WHERE parent_id = ?",
            arrayOf(parentId.toString()),
        ).use { cursor ->
            if (cursor.moveToFirst()) cursor.getInt(0) else 0
        }

    private fun childIds(db: SQLiteDatabase, parentId: Long): List<Long> =
        db.rawQuery(
            "SELECT id FROM $TABLE_NODES WHERE parent_id = ? " +
                "ORDER BY position ASC, id ASC",
            arrayOf(parentId.toString()),
        ).use { cursor ->
            val ids = mutableListOf<Long>()
            while (cursor.moveToNext()) {
                ids.add(cursor.getLong(0))
            }
            ids
        }

    private fun writePositions(db: SQLiteDatabase, parentId: Long, orderedIds: List<Long>) {
        orderedIds.forEachIndexed { index, id ->
            val values = ContentValues().apply { put("position", index) }
            // 只按 id 更新：移动中的节点 parent_id 可能还没改过来。
            db.update(TABLE_NODES, values, "id = ?", arrayOf(id.toString()))
        }
    }

    private fun deleteByIds(db: SQLiteDatabase, ids: Collection<Long>) {
        if (ids.isEmpty()) return
        val placeholders = ids.joinToString(",") { "?" }
        db.delete(
            TABLE_NODES,
            "id IN ($placeholders)",
            ids.map { it.toString() }.toTypedArray(),
        )
    }

    private fun collectSubtreeIds(
        db: SQLiteDatabase,
        rootId: Long,
        into: MutableSet<Long>,
    ) {
        val stack = mutableListOf(rootId)
        while (stack.isNotEmpty()) {
            val id = stack.removeAt(stack.lastIndex)
            if (into.add(id)) {
                stack.addAll(childIds(db, id))
            }
        }
    }

    /**
     * 过滤出选中集合的顶层节点：去掉根节点、不存在的 id，
     * 以及祖先也在集合中的节点（随祖先一起处理）。保持传入顺序。
     */
    private fun topLevelIds(db: SQLiteDatabase, ids: List<Long>): List<Long> {
        val parentById = parentMap(db)
        val selected = ids.filter { it != ROOT_ID && it in parentById }.distinct()
        val selectedSet = selected.toSet()
        return selected.filter { id ->
            var ancestor = parentById[id]
            var nested = false
            val visited = mutableSetOf<Long>()
            while (ancestor != null && ancestor != ROOT_ID && visited.add(ancestor)) {
                if (ancestor in selectedSet) {
                    nested = true
                    break
                }
                ancestor = parentById[ancestor]
            }
            !nested
        }
    }

    /** [maybeAncestorId] 是否就是 [nodeId] 本身或它的祖先。 */
    private fun isAncestorOrSelf(
        parentById: Map<Long, Long?>,
        maybeAncestorId: Long,
        nodeId: Long,
    ): Boolean {
        var current: Long? = nodeId
        val visited = mutableSetOf<Long>()
        while (current != null && visited.add(current)) {
            if (current == maybeAncestorId) return true
            current = parentById[current]
        }
        return false
    }

    private fun parentMap(db: SQLiteDatabase): Map<Long, Long?> =
        db.rawQuery("SELECT id, parent_id FROM $TABLE_NODES", null).use { cursor ->
            val map = mutableMapOf<Long, Long?>()
            while (cursor.moveToNext()) {
                map[cursor.getLong(0)] =
                    if (cursor.isNull(1)) null else cursor.getLong(1)
            }
            map
        }

    private fun depthOf(id: Long, nodesById: Map<Long, EllaBookmarkNode>): Int {
        var depth = 0
        var current = nodesById[id]
        val visited = mutableSetOf<Long>()
        while (current != null && current.id != ROOT_ID && visited.add(current.id)) {
            depth++
            current = current.parentId?.let { nodesById[it] }
        }
        return depth
    }

    private fun childCountInternal(db: SQLiteDatabase, parentId: Long): Int =
        countWhere(db, "parent_id = ?", arrayOf(parentId.toString()))

    private fun countWhere(
        db: SQLiteDatabase,
        where: String,
        args: Array<String>,
    ): Int = db.rawQuery(
        "SELECT COUNT(*) FROM $TABLE_NODES WHERE $where",
        args,
    ).use { cursor ->
        if (cursor.moveToFirst()) cursor.getInt(0) else 0
    }

    private fun requireNode(db: SQLiteDatabase, id: Long): EllaBookmarkNode =
        getNodeInternal(db, id)
            ?: throw IllegalArgumentException("节点不存在：$id")

    private fun requireFolder(db: SQLiteDatabase, id: Long): EllaBookmarkNode {
        val node = requireNode(db, id)
        require(node.isFolder) { "目标不是文件夹：$id" }
        return node
    }

    private fun getNodeInternal(db: SQLiteDatabase, id: Long): EllaBookmarkNode? =
        queryNodes(db, "id = ?", arrayOf(id.toString()), "id ASC LIMIT 1")
            .firstOrNull()

    private fun queryNodes(
        db: SQLiteDatabase,
        where: String?,
        args: Array<String>?,
        orderBy: String,
    ): List<EllaBookmarkNode> {
        val sql = buildString {
            append("SELECT $COLUMNS FROM $TABLE_NODES")
            if (where != null) append(" WHERE $where")
            append(" ORDER BY $orderBy")
        }
        return db.rawQuery(sql, args).use { cursor ->
            val nodes = mutableListOf<EllaBookmarkNode>()
            while (cursor.moveToNext()) {
                nodes.add(cursor.toNode())
            }
            nodes
        }
    }

    private fun Cursor.toNode(): EllaBookmarkNode = EllaBookmarkNode(
        id = getLong(0),
        parentId = if (isNull(1)) null else getLong(1),
        type = EllaBookmarkType.fromDb(getString(2) ?: ""),
        title = getString(3) ?: "",
        url = if (isNull(4)) null else getString(4),
        normalizedUrl = if (isNull(5)) null else getString(5),
        position = getInt(6),
        createdAt = getLong(7),
        modifiedAt = getLong(8),
        lastOpenedAt = if (isNull(9)) null else getLong(9),
    )

    private fun Cursor.toImportBatch(): EllaImportBatch = EllaImportBatch(
        id = getLong(0),
        createdAt = getLong(1),
        nodeIds = (getString(2) ?: "")
            .split(",")
            .mapNotNull { it.trim().toLongOrNull() },
    )

    private fun orderBy(sort: EllaBookmarkSort): String {
        val foldersFirst = "CASE type WHEN 'folder' THEN 0 ELSE 1 END"
        val rule = when (sort) {
            EllaBookmarkSort.MANUAL -> "position ASC, id ASC"
            EllaBookmarkSort.NEWEST -> "created_at DESC, id DESC"
            EllaBookmarkSort.OLDEST -> "created_at ASC, id ASC"
            EllaBookmarkSort.NAME_ASC -> "title COLLATE NOCASE ASC, id ASC"
            EllaBookmarkSort.NAME_DESC -> "title COLLATE NOCASE DESC, id DESC"
            EllaBookmarkSort.RECENT_OPENED ->
                "COALESCE(last_opened_at, 0) DESC, modified_at DESC, id DESC"
        }
        return "$foldersFirst, $rule"
    }

    private fun escapeLike(token: String): String =
        token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    companion object {
        /** 根节点固定 id，顶层节点的 parent_id 都是它。 */
        const val ROOT_ID: Long = 1L

        const val DEFAULT_DATABASE_NAME: String = "ella_bookmarks.db"

        private const val DATABASE_VERSION = 1
        private const val TABLE_NODES = "bookmark_nodes"
        private const val TABLE_IMPORT_BATCHES = "bookmark_import_batches"
        private const val COLUMNS =
            "id, parent_id, type, title, url, normalized_url, position, " +
                "created_at, modified_at, last_opened_at"
        private val WHITESPACE = Regex("\\s+")

        /**
         * 清洗网址：只接受 http/https，剥掉密码，域名转小写与 punycode。
         * 无法解析或不是 http/https 时返回 null。供 UI 添加前校验。
         */
        fun sanitizeUrl(url: String): String? = EllaBookmarkUrls.sanitize(url)

        /**
         * 规范化网址（判重口径）：在清洗基础上去掉用户名与默认端口、
         * 空路径补 "/"。锚点（# 后部分）保留，锚点不同视为不同书签。
         * 无法解析或不是 http/https 时返回 null。
         */
        fun normalizeUrl(url: String): String? =
            EllaBookmarkUrls.sanitize(url)?.let { EllaBookmarkUrls.normalize(it) }
    }
}

/**
 * 网址清洗与规范化。只用 java.net，零依赖。
 * 手工拆 authority 是为了兼容下划线域名等 URI.getHost 解析不了的主机名，
 * 并避免重组时对已编码路径二次编码。
 */
internal object EllaBookmarkUrls {

    private data class Parts(
        val scheme: String,
        val user: String?,
        val host: String,
        val port: Int,
        val path: String,
        val query: String?,
        val fragment: String?,
    )

    /** 清洗后的网址，无法解析或非 http/https 返回 null。 */
    fun sanitize(raw: String): String? {
        val parts = parse(raw) ?: return null
        return build(parts, includeUser = true, includeDefaultPort = true)
    }

    /** 规范化网址，入参须是 [sanitize] 的结果。 */
    fun normalize(sanitized: String): String {
        val parts = parse(sanitized) ?: return sanitized
        val path = parts.path.ifEmpty { "/" }
        return build(
            parts.copy(path = normalizePath(path)),
            includeUser = false,
            includeDefaultPort = false,
        )
    }

    /** 网址的域名（标题为空时代替标题），无法解析返回 null。 */
    fun hostOf(sanitized: String): String? = parse(sanitized)?.host

    private fun parse(raw: String): Parts? {
        val trimmed = raw.trim().replace(" ", "%20")
        if (trimmed.isEmpty()) return null
        val uri = try {
            URI(trimmed)
        } catch (e: Exception) {
            return null
        }
        val scheme = uri.scheme?.lowercase() ?: return null
        if (scheme != "http" && scheme != "https") return null
        val authority = uri.rawAuthority ?: return null

        val userInfo = authority.substringBeforeLast("@", "")
            .takeIf { authority.contains("@") }
        // 只保留用户名，密码一律剥掉。
        val user = userInfo?.substringBefore(":")?.takeIf { it.isNotEmpty() }
        val hostPort = authority.substringAfterLast("@")

        val host: String
        var port = -1
        if (hostPort.startsWith("[")) {
            val close = hostPort.indexOf(']')
            if (close < 0) return null
            host = hostPort.substring(1, close)
            val rest = hostPort.substring(close + 1)
            if (rest.isNotEmpty()) {
                if (!rest.startsWith(":")) return null
                port = rest.substring(1).toIntOrNull() ?: return null
            }
        } else {
            val colon = hostPort.lastIndexOf(':')
            if (colon >= 0) {
                val portText = hostPort.substring(colon + 1)
                host = hostPort.substring(0, colon)
                port = when {
                    portText.isEmpty() -> -1
                    portText.all { it.isDigit() } ->
                        portText.toIntOrNull() ?: return null
                    else -> return null
                }
            } else {
                host = hostPort
            }
            // 未加方括号的主机名里不该再有冒号（裸 IPv6 不是合法网址）。
            if (host.contains(':')) return null
        }
        if (host.isBlank() || port > 65535) return null
        if (host.any { it == '%' || it.isWhitespace() }) return null
        val asciiHost = try {
            IDN.toASCII(host.lowercase())
        } catch (e: Exception) {
            host.lowercase()
        }
        if (asciiHost.isBlank()) return null

        return Parts(
            scheme = scheme,
            user = user,
            host = asciiHost,
            port = port,
            path = uri.rawPath ?: "",
            query = uri.rawQuery,
            fragment = uri.rawFragment,
        )
    }

    private fun build(
        parts: Parts,
        includeUser: Boolean,
        includeDefaultPort: Boolean,
    ): String = buildString {
        append(parts.scheme).append("://")
        if (includeUser && parts.user != null) {
            append(parts.user).append('@')
        }
        if (parts.host.contains(':')) {
            append('[').append(parts.host).append(']')
        } else {
            append(parts.host)
        }
        val isDefaultPort = (parts.scheme == "http" && parts.port == 80) ||
            (parts.scheme == "https" && parts.port == 443)
        if (parts.port >= 0 && (includeDefaultPort || !isDefaultPort)) {
            append(':').append(parts.port)
        }
        append(parts.path)
        if (parts.query != null) append('?').append(parts.query)
        if (parts.fragment != null) append('#').append(parts.fragment)
    }

    /** 去掉路径中的 . 与 .. 段，失败时原样返回。 */
    private fun normalizePath(path: String): String = try {
        URI(path).normalize().rawPath ?: path
    } catch (e: Exception) {
        path
    }
}
