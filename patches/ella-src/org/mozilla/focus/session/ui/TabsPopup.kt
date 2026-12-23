/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.session.ui

import android.content.Context
import android.content.DialogInterface
import android.graphics.Bitmap
import android.graphics.Color as AndroidColor
import android.graphics.drawable.ColorDrawable
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.ImageView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.core.view.WindowCompat
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.ui.layout.ContentScale
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.ViewCompositionStrategy
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.fragment.app.DialogFragment
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mozilla.components.browser.state.state.TabSessionState
import mozilla.components.concept.engine.Engine
import mozilla.components.concept.engine.EngineView
import mozilla.components.lib.state.ext.observeAsComposableState
import org.mozilla.focus.Components
import org.mozilla.focus.R
import org.mozilla.focus.ext.requireComponents
import org.mozilla.focus.state.AppAction
import org.mozilla.focus.tabs.EllaHomeTab
import org.mozilla.focus.ui.theme.FocusTheme

/** Ella 开关粉色（设置里开关同色），加号与选中卡片底色用它。 */
private val EllaPink = Color(0xFFFF4AA2)

/**
 * Ella 标签页网格（照安卓 Brave 网格卡片，圆形按钮不照搬方形）：
 * 左上圆形加号、中间标签数加分组四方块、魔爪清理、右上三点菜单。
 * 三点菜单只留选择标签页、新标签页分组、关闭所有标签页、打开新的
 * 标签页四项。分组与选择均为真接线：分组存本地偏好，魔爪销毁
 * 网站数据并关闭全部标签（随后自动补首页标签）。
 */
/** 缩略图只放内存（隐私浏览器不落盘）：tabId -> (网址, 截图)。 */
private val TabThumbnails = mutableStateMapOf<String, Pair<String, Bitmap>>()

private fun View.findEngineView(): EngineView? {
    if (this is EngineView) return if (isShown) this else null
    if (this is ViewGroup) {
        for (i in 0 until childCount) {
            getChildAt(i).findEngineView()?.let { return it }
        }
    }
    return null
}

class TabsPopup(
    _parentView: ViewGroup,
    private val components: Components,
    private val activity: androidx.activity.ComponentActivity?,
) {
    val isShowing: Boolean
        get() =
            (activity as? androidx.fragment.app.FragmentActivity)
                ?.supportFragmentManager
                ?.findFragmentByTag(EllaTabsDialogFragment.TAG)
                ?.isVisible == true

    fun showAsDropDown(_anchor: View?, _xoff: Int, _yoff: Int, _gravity: Int) {
        val fragmentManager =
            (activity as? androidx.fragment.app.FragmentActivity)?.supportFragmentManager
                ?: return
        if (fragmentManager.isStateSaved ||
            fragmentManager.findFragmentByTag(EllaTabsDialogFragment.TAG) != null
        ) {
            return
        }
        captureCurrentTab()
        EllaTabsDialogFragment().show(fragmentManager, EllaTabsDialogFragment.TAG)
    }

    private fun captureCurrentTab() {
        val state = components.store.state
        TabThumbnails.keys.retainAll(state.tabs.map { it.id }.toSet())
        val tab = state.tabs.find { it.id == state.selectedTabId } ?: return
        if (EllaHomeTab.isHome(tab)) return
        val engineView = activity?.window?.decorView?.findEngineView() ?: return
        val url = tab.content.url
        engineView.captureThumbnail { bitmap ->
            if (bitmap != null && bitmap.width > 0) {
                val width = minOf(480, bitmap.width)
                val height = bitmap.height * width / bitmap.width
                TabThumbnails[tab.id] = url to Bitmap.createScaledBitmap(bitmap, width, height, true)
            }
        }
    }

    fun dismiss() {
        val fragment =
            (activity as? androidx.fragment.app.FragmentActivity)
                ?.supportFragmentManager
                ?.findFragmentByTag(EllaTabsDialogFragment.TAG) as? EllaTabsDialogFragment
        fragment?.dismissAllowingStateLoss()
    }
}

/**
 * 全屏标签网格承载页。ComposeView 放在 DialogFragment 的视图树里，
 * 生命周期由系统管理，不再用 PopupWindow 装 ComposeView（窗口根视图
 * 上没有生命周期宿主，打开即闪退）。
 */
class EllaTabsDialogFragment : DialogFragment() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setStyle(STYLE_NORMAL, android.R.style.Theme_Material_NoActionBar)
    }

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View {
        val components = requireComponents
        return ComposeView(requireContext()).apply {
            setViewCompositionStrategy(
                ViewCompositionStrategy.DisposeOnViewTreeLifecycleDestroyed,
            )
            setContent {
                FocusTheme {
                    EllaTabsTray(
                        components = components,
                        onDismiss = { dismissAllowingStateLoss() },
                    )
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        dialog?.window?.apply {
            // 让状态栏/导航栏 insets 传给 Compose，避免顶栏压进状态栏
            WindowCompat.setDecorFitsSystemWindows(this, false)
            setLayout(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT,
            )
            setBackgroundDrawable(ColorDrawable(AndroidColor.TRANSPARENT))
        }
    }

    override fun onDismiss(dialog: DialogInterface) {
        super.onDismiss(dialog)
        // 与原弹窗一致：关闭标签网格时通知应用状态隐藏标签层。
        runCatching {
            requireComponents.appStore.dispatch(AppAction.HideTabs)
        }
    }

    companion object {
        const val TAG = "EllaTabsDialogFragment"
    }
}

private fun loadGroups(context: Context): Map<String, String> {
    val prefs = context.getSharedPreferences("ella_tab_groups", Context.MODE_PRIVATE)
    return prefs.getStringSet("groups", emptySet())
        .orEmpty()
        .mapNotNull { entry ->
            val parts = entry.split("|", limit = 2)
            if (parts.size == 2) parts[0] to parts[1] else null
        }
        .toMap()
}

private fun saveGroups(context: Context, groups: Map<String, String>) {
    val prefs = context.getSharedPreferences("ella_tab_groups", Context.MODE_PRIVATE)
    prefs.edit()
        .putStringSet("groups", groups.map { (id, name) -> "$id|$name" }.toSet())
        .apply()
}

@Composable
private fun EllaTabsTray(components: Components, onDismiss: () -> Unit) {
    val context = LocalContext.current
    val tabs by components.store.observeAsComposableState { state -> state.tabs }
    val selectedTabId by components.store.observeAsComposableState { state -> state.selectedTabId }
    var query by remember { mutableStateOf("") }
    var selectMode by remember { mutableStateOf(false) }
    var selectedIds by remember { mutableStateOf<Set<String>>(emptySet()) }
    var groupedView by remember { mutableStateOf(false) }
    var groups by remember { mutableStateOf(loadGroups(context)) }
    var menuExpanded by remember { mutableStateOf(false) }
    var showDestroyDialog by remember { mutableStateOf(false) }

    fun openTab(tab: TabSessionState) {
        components.tabsUseCases.selectTab.invoke(tab.id)
        if (EllaHomeTab.isHome(tab)) {
            components.appStore.dispatch(AppAction.ShowHomeScreen(tabId = tab.id))
        } else {
            components.appStore.dispatch(AppAction.OpenTab(tab.id))
        }
        onDismiss()
    }

    fun addNewTab() {
        val tabId = EllaHomeTab.addHomeTab(components)
        components.appStore.dispatch(AppAction.ShowHomeScreen(tabId = tabId))
        onDismiss()
    }

    fun createGroupFromSelection() {
        if (selectedIds.isEmpty()) {
            selectMode = true
            return
        }
        val name = "分组 ${groups.values.toSet().size + 1}"
        groups = groups + selectedIds.associateWith { name }
        saveGroups(context, groups)
        selectedIds = emptySet()
        selectMode = false
        groupedView = true
    }

    val filtered =
        tabs.filter { tab ->
            query.isBlank() ||
                tab.content.title.contains(query, ignoreCase = true) ||
                tab.content.url.contains(query, ignoreCase = true)
        }

    Column(
        modifier =
            Modifier.fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .statusBarsPadding()
                .navigationBarsPadding()
                .padding(top = 4.dp),
    ) {
        // 顶栏：圆形加号 / 标签数+分组四方块 / 魔爪 / 三点
        Box(modifier = Modifier.fillMaxWidth().height(48.dp)) {
            Box(
                modifier =
                    Modifier.align(Alignment.CenterStart)
                        .padding(start = 16.dp)
                        .size(40.dp)
                        .clip(CircleShape)
                        .background(EllaPink)
                        .clickable { addNewTab() },
                contentAlignment = Alignment.Center,
            ) {
                Box(Modifier.size(width = 18.dp, height = 2.dp).background(Color.White))
                Box(Modifier.size(width = 2.dp, height = 18.dp).background(Color.White))
            }
            Row(
                modifier =
                    Modifier.align(Alignment.Center)
                        .clip(CircleShape)
                        .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f))
                        .padding(4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier =
                        Modifier.size(40.dp)
                            .clip(CircleShape)
                            .background(
                                if (!groupedView) MaterialTheme.colorScheme.surfaceVariant
                                else Color.Transparent,
                            )
                            .clickable { groupedView = false },
                    contentAlignment = Alignment.Center,
                ) {
                    Box(
                        modifier =
                            Modifier.size(20.dp)
                                .border(2.dp, MaterialTheme.colorScheme.onSurface, CircleShape),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = tabs.size.toString(),
                            color = MaterialTheme.colorScheme.onSurface,
                            fontWeight = FontWeight.Bold,
                            fontSize = 11.sp,
                            lineHeight = 11.sp,
                        )
                    }
                }
                Spacer(Modifier.width(4.dp))
                Box(
                    modifier =
                        Modifier.size(40.dp)
                            .clip(CircleShape)
                            .background(
                                if (groupedView) MaterialTheme.colorScheme.surfaceVariant
                                else Color.Transparent,
                            )
                            .clickable { groupedView = true },
                    contentAlignment = Alignment.Center,
                ) {
                    GroupSquaresIcon(active = groupedView, onClick = { groupedView = true })
                }
            }
            Row(
                modifier = Modifier.align(Alignment.CenterEnd).padding(end = 16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
            ClawIcon(onClick = { showDestroyDialog = true })
            Spacer(Modifier.width(8.dp))
            Box {
                Column(
                    modifier =
                        Modifier.size(40.dp).clip(CircleShape).clickable { menuExpanded = true },
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    repeat(3) {
                        Box(
                            modifier =
                                Modifier.size(4.dp)
                                    .clip(CircleShape)
                                    .background(MaterialTheme.colorScheme.onSurface),
                        )
                        if (it < 2) Spacer(Modifier.height(2.dp))
                    }
                }
                DropdownMenu(
                    expanded = menuExpanded,
                    onDismissRequest = { menuExpanded = false },
                ) {
                    DropdownMenuItem(
                        text = { Text("选择标签页") },
                        onClick = {
                            menuExpanded = false
                            selectMode = true
                        },
                    )
                    DropdownMenuItem(
                        text = { Text("新标签页分组") },
                        onClick = {
                            menuExpanded = false
                            createGroupFromSelection()
                        },
                    )
                    DropdownMenuItem(
                        text = { Text("关闭所有标签页") },
                        onClick = {
                            menuExpanded = false
                            components.tabsUseCases.removeAllTabs()
                            onDismiss()
                        },
                    )
                    DropdownMenuItem(
                        text = { Text("打开新的标签页") },
                        onClick = {
                            menuExpanded = false
                            addNewTab()
                        },
                    )
                }
            }
            }
        }

        BasicTextField(
            value = query,
            onValueChange = { query = it },
            singleLine = true,
            textStyle = TextStyle(color = MaterialTheme.colorScheme.onSurface, fontSize = 16.sp),
            cursorBrush = SolidColor(EllaPink),
            modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 16.dp),
            decorationBox = { inner ->
                Box(
                    modifier =
                        Modifier.fillMaxWidth()
                            .height(40.dp)
                            .clip(CircleShape)
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .padding(horizontal = 16.dp),
                    contentAlignment = Alignment.CenterStart,
                ) {
                    if (query.isEmpty()) {
                        Text("搜索标签页", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    inner()
                }
            },
        )

        if (selectMode) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("已选 ${selectedIds.size} 个", modifier = Modifier.weight(1f))
                TextButton(onClick = { createGroupFromSelection() }) { Text("分组") }
                TextButton(
                    onClick = {
                        if (selectedIds.isNotEmpty()) {
                            components.tabsUseCases.removeTabs.invoke(selectedIds.toList())
                            selectedIds = emptySet()
                            selectMode = false
                        }
                    },
                ) { Text("关闭所选") }
                TextButton(
                    onClick = {
                        selectedIds = emptySet()
                        selectMode = false
                    },
                ) { Text("取消") }
            }
        }

        LazyVerticalGrid(
            columns = GridCells.Fixed(2),
            horizontalArrangement = Arrangement.spacedBy(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp),
        ) {
            if (groupedView) {
                val byGroup = filtered.groupBy { groups[it.id] ?: "未分组" }
                byGroup.forEach { (groupName, groupTabs) ->
                    item(span = { GridItemSpan(2) }) {
                        Text(
                            text = "$groupName（${groupTabs.size}）",
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(top = 6.dp),
                        )
                    }
                    items(groupTabs, key = { it.id }) { tab ->
                        TabCard(
                            tab = tab,
                            isCurrent = tab.id == selectedTabId,
                            selectMode = selectMode,
                            isChecked = tab.id in selectedIds,
                            onClick = {
                                if (selectMode) {
                                    selectedIds =
                                        if (tab.id in selectedIds) {
                                            selectedIds - tab.id
                                        } else {
                                            selectedIds + tab.id
                                        }
                                } else {
                                    openTab(tab)
                                }
                            },
                            onClose = {
                                components.tabsUseCases.removeTab.invoke(
                                    tab.id,
                                    selectParentIfExists = false,
                                )
                            },
                        )
                    }
                }
            } else {
                items(filtered, key = { it.id }) { tab ->
                    TabCard(
                        tab = tab,
                        isCurrent = tab.id == selectedTabId,
                        selectMode = selectMode,
                        isChecked = tab.id in selectedIds,
                        onClick = {
                            if (selectMode) {
                                selectedIds =
                                    if (tab.id in selectedIds) {
                                        selectedIds - tab.id
                                    } else {
                                        selectedIds + tab.id
                                    }
                            } else {
                                openTab(tab)
                            }
                        },
                        onClose = {
                            components.tabsUseCases.removeTab.invoke(
                                tab.id,
                                selectParentIfExists = false,
                            )
                        },
                    )
                }
            }
        }
    }

    if (showDestroyDialog) {
        AlertDialog(
            onDismissRequest = { showDestroyDialog = false },
            title = { Text("要销毁网站数据吗？") },
            text = {
                Text("销毁操作将关闭所有标签页，并删除所有网站数据。此操作无法撤销。")
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        showDestroyDialog = false
                        components.engine.clearData(
                            Engine.BrowsingData.select(
                                Engine.BrowsingData.COOKIES,
                                Engine.BrowsingData.AUTH_SESSIONS,
                                Engine.BrowsingData.DOM_STORAGES,
                                Engine.BrowsingData.ALL_CACHES,
                            ),
                        )
                        components.tabsUseCases.removeAllTabs()
                        TabThumbnails.clear()
                        onDismiss()
                    },
                ) { Text("销毁数据") }
            },
            dismissButton = {
                TextButton(onClick = { showDestroyDialog = false }) { Text("取消") }
            },
        )
    }
}

@Composable
private fun TabCard(
    tab: TabSessionState,
    isCurrent: Boolean,
    selectMode: Boolean,
    isChecked: Boolean,
    onClick: () -> Unit,
    onClose: () -> Unit,
) {
    val isHome = EllaHomeTab.isHome(tab)
    val title =
        when {
            isHome -> EllaHomeTab.HOME_TITLE
            tab.content.title.isNotEmpty() -> tab.content.title
            else -> tab.content.url
        }
    val highlighted = isChecked || isCurrent
    val cardColor =
        if (highlighted) EllaPink
        else MaterialTheme.colorScheme.surfaceVariant
    val titleColor = if (highlighted) Color.White else MaterialTheme.colorScheme.onSurface
    Column(
        modifier =
            Modifier.fillMaxWidth()
                .aspectRatio(0.72f)
                .clip(RoundedCornerShape(24.dp))
                .background(cardColor)
                .clickable { onClick() }
                .padding(4.dp),
    ) {
        Row(
            modifier = Modifier.height(40.dp).padding(start = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (isHome) {
                EllaFoxIcon(size = 22.dp)
            } else if (tab.content.icon != null) {
                Image(
                    bitmap = tab.content.icon!!.asImageBitmap(),
                    contentDescription = null,
                    modifier = Modifier.size(22.dp),
                )
            }
            Spacer(Modifier.width(8.dp))
            Text(
                text = title,
                color = titleColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = if (selectMode && isChecked) "✓" else "✕",
                color = titleColor,
                fontSize = 18.sp,
                modifier =
                    Modifier.size(32.dp)
                        .clip(CircleShape)
                        .clickable { if (!selectMode) onClose() }
                        .padding(4.dp),
            )
        }
        // 有本网址的缩略图就显示网页画面，否则回退到图标与网址。
        val thumbnail = TabThumbnails[tab.id]?.takeIf { it.first == tab.content.url }?.second
        Box(
            modifier =
                Modifier.fillMaxWidth()
                    .weight(1f)
                    .clip(RoundedCornerShape(20.dp))
                    .background(MaterialTheme.colorScheme.background),
            contentAlignment = Alignment.Center,
        ) {
            if (thumbnail != null) {
                Image(
                    bitmap = thumbnail.asImageBitmap(),
                    contentDescription = null,
                    contentScale = ContentScale.Crop,
                    alignment = Alignment.TopCenter,
                    modifier = Modifier.fillMaxSize(),
                )
            } else Column(horizontalAlignment = Alignment.CenterHorizontally) {
                if (isHome) {
                    EllaFoxIcon(size = 44.dp)
                } else if (tab.content.icon != null) {
                    Image(
                        bitmap = tab.content.icon!!.asImageBitmap(),
                        contentDescription = null,
                        modifier = Modifier.size(44.dp),
                    )
                }
                if (!isHome) {
                    Text(
                        text = tab.content.url,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                    )
                }
            }
        }
    }
}

/** 分组四方块图标（圆形按钮体系内的小方块格，点按切换分组视图）。 */
@Composable
private fun GroupSquaresIcon(active: Boolean, onClick: () -> Unit) {
    val color = if (active) EllaPink else MaterialTheme.colorScheme.onSurface
    Canvas(modifier = Modifier.size(20.dp).clickable { onClick() }) {
        val cell = size.minDimension / 2.4f
        val gap = size.minDimension - cell * 2
        listOf(
            Offset(0f, 0f),
            Offset(cell + gap, 0f),
            Offset(0f, cell + gap),
            Offset(cell + gap, cell + gap),
        ).forEach { topLeft ->
            drawRoundRect(
                color = color,
                topLeft = topLeft,
                size = androidx.compose.ui.geometry.Size(cell, cell),
                cornerRadius = androidx.compose.ui.geometry.CornerRadius(cell * 0.25f),
                style = Stroke(width = 2.dp.toPx()),
            )
        }
    }
}

/** 魔爪抓痕路径（三道），直接写在源码里，不依赖 drawable 资源。 */
private val ClawPaths =
    listOf(
        "M626.2 159.5 L565.8 187.0 L473.5 243.8 L448.2 279.8 L388.2 319.2 L398.0 325.5 L322.5 410.0 L310.2 413.5 L277.8 489.8 L247.5 523.0 L233.8 580.2 L213.0 610.5 L185.0 752.5 L250.2 619.2 L295.0 565.0 L327.8 503.8 L377.2 453.2 L400.5 405.0 L446.2 355.8 L457.8 328.2 L499.5 277.5Z",
        "M808.0 183.2 L677.2 243.0 L640.8 281.0 L576.5 318.0 L549.8 353.2 L518.0 370.2 L496.8 403.8 L478.2 415.2 L461.8 450.2 L440.2 467.8 L426.8 500.0 L396.5 530.5 L402.5 537.5 L362.0 616.2 L345.5 630.2 L326.0 711.5 L307.8 740.2 L282.5 889.8 L332.8 779.8 L367.8 731.5 L380.2 692.2 L429.0 630.0 L436.2 633.8 L450.0 594.8 L528.0 494.5 L526.0 484.8 L541.0 458.5 L615.5 385.2 L625.8 358.8 L670.2 300.0 L702.2 283.0Z",
        "M850.8 323.2 L764.0 367.0 L735.5 396.2 L678.0 428.8 L662.2 459.2 L619.0 496.0 L581.0 543.5 L573.8 542.2 L537.2 610.5 L512.5 638.8 L501.8 684.2 L473.8 728.5 L440.5 850.8 L517.8 729.2 L549.0 698.5 L568.8 658.2 L611.5 628.2 L617.0 612.0 L628.5 605.0 L648.0 552.5 L692.2 509.5 L687.2 503.0 L734.5 439.0 L774.8 406.0Z",
    )

/** 魔爪抓痕清理图标：24dp 图形，48dp 圆形点击区，颜色跟三点 onSurface。 */
@Composable
private fun ClawIcon(onClick: () -> Unit) {
    val tint = MaterialTheme.colorScheme.onSurface
    val paths = remember { ClawPaths.map { PathParser().parsePathString(it).toPath() } }
    Box(
        modifier = Modifier.size(40.dp).clip(CircleShape).clickable { onClick() },
        contentAlignment = Alignment.Center,
    ) {
        Canvas(modifier = Modifier.size(24.dp)) {
            scale(scale = size.minDimension / 788.7f, pivot = Offset.Zero) {
                translate(left = -123.5f, top = -130.3f) {
                    paths.forEach { drawPath(it, tint) }
                }
            }
        }
    }
}

/** 狐狸图走安卓平台渲染（与工具栏同一套），不用 Compose 矢量解析。 */
@Composable
private fun EllaFoxIcon(size: Dp) {
    AndroidView(
        factory = { context ->
            ImageView(context).apply {
                setImageResource(R.drawable.ella_fox_toolbar)
                scaleType = ImageView.ScaleType.FIT_CENTER
            }
        },
        modifier = Modifier.size(size),
    )
}
