/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.bookmarks

import mozilla.components.concept.storage.BookmarkNode
import mozilla.components.concept.storage.BookmarkNodeType

/**
 * Netscape 书签 HTML 导出生成器，读官方 Places 书签树（[BookmarkNode]）。
 * 官方没有 HTML 导出，这里保留 Ella 自写生成器；导入走官方
 * lib-bookmarks-file（jsoup 解析 + Places 插入），不在本文件。
 *
 * 格式与 Chrome / Firefox / Edge 导出的 bookmarks.html 一致，保留层级与
 * position 顺序，ADD_DATE / LAST_MODIFIED 为秒级时间戳，标题与网址做
 * HTML 转义。传入的每个根节点本身不作为文件夹写出，只写它的子节点；
 * 调用方负责把根标题换成友好名称（如桌面书签各根）。
 */
object EllaBookmarksHtmlExport {

    /** 导出结果统计。 */
    data class Counts(val bookmarks: Int, val folders: Int)

    private class Frame(val node: BookmarkNode, var index: Int, val depth: Int)

    fun export(roots: List<BookmarkNode>): Pair<String, Counts> {
        var bookmarks = 0
        var folders = 0
        val html = buildString {
            appendLine("<!DOCTYPE NETSCAPE-Bookmark-file-1>")
            appendLine(
                "<META HTTP-EQUIV=\"Content-Type\" " +
                    "CONTENT=\"text/html; charset=UTF-8\">",
            )
            appendLine("<TITLE>Bookmarks</TITLE>")
            appendLine("<H1>Bookmarks</H1>")
            appendLine("<DL><p>")

            for (root in roots) {
                // 迭代遍历，避免深层嵌套时递归爆栈。
                val stack = mutableListOf(Frame(root, 0, 0))
                while (stack.isNotEmpty()) {
                    val frame = stack[stack.lastIndex]
                    val children =
                        frame.node.children.orEmpty()
                            .sortedWith(compareBy({ it.position ?: UInt.MAX_VALUE }, { it.dateAdded }))
                    if (frame.index < children.size) {
                        val node = children[frame.index]
                        frame.index++
                        val indent = "    ".repeat(frame.depth + 1)
                        when (node.type) {
                            BookmarkNodeType.FOLDER -> {
                                folders++
                                append(indent)
                                append("<DT><H3 ADD_DATE=\"")
                                append(node.dateAdded / 1000)
                                append("\" LAST_MODIFIED=\"")
                                append(node.lastModified / 1000)
                                append("\">")
                                append(escapeText(node.title.orEmpty()))
                                appendLine("</H3>")
                                append(indent)
                                appendLine("<DL><p>")
                                stack.add(Frame(node, 0, frame.depth + 1))
                            }
                            BookmarkNodeType.ITEM -> {
                                val url = node.url.orEmpty()
                                if (url.isEmpty()) continue
                                bookmarks++
                                append(indent)
                                append("<DT><A HREF=\"")
                                append(escapeAttribute(url))
                                append("\" ADD_DATE=\"")
                                append(node.dateAdded / 1000)
                                append("\" LAST_MODIFIED=\"")
                                append(node.lastModified / 1000)
                                append("\">")
                                append(escapeText(node.title?.ifBlank { url } ?: url))
                                appendLine("</A>")
                            }
                            BookmarkNodeType.SEPARATOR -> {
                                append(indent)
                                appendLine("<HR>")
                            }
                        }
                    } else {
                        stack.removeAt(stack.lastIndex)
                        if (frame.depth > 0) {
                            append("    ".repeat(frame.depth))
                            appendLine("</DL><p>")
                        }
                    }
                }
            }
            appendLine("</DL><p>")
        }
        return html to Counts(bookmarks, folders)
    }

    private fun escapeText(text: String): String =
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    private fun escapeAttribute(text: String): String =
        escapeText(text).replace("\"", "&quot;")
}
