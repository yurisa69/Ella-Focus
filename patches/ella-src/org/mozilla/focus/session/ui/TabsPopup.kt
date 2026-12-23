/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

package org.mozilla.focus.session.ui

import android.content.Context
import android.content.DialogInterface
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
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.toArgb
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
class TabsPopup(
    _parentView: ViewGroup,
    _components: Components,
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
        EllaTabsDialogFragment().show(fragmentManager, EllaTabsDialogFragment.TAG)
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
                .padding(horizontal = 16.dp, vertical = 8.dp),
    ) {
        // 顶栏：圆形加号 / 标签数+分组四方块 / 魔爪 / 三点
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier =
                    Modifier.size(44.dp)
                        .clip(CircleShape)
                        .background(EllaPink)
                        .clickable { addNewTab() },
                contentAlignment = Alignment.Center,
            ) {
                Text("+", color = Color.White, fontSize = 24.sp)
            }
            Spacer(Modifier.weight(1f))
            Row(
                modifier =
                    Modifier.clip(RoundedCornerShape(999.dp))
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                        .padding(horizontal = 14.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier =
                        Modifier.size(30.dp)
                            .border(2.dp, MaterialTheme.colorScheme.onSurface, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = tabs.size.toString(),
                        color = MaterialTheme.colorScheme.onSurface,
                        fontWeight = FontWeight.Bold,
                    )
                }
                Spacer(Modifier.width(18.dp))
                GroupSquaresIcon(
                    active = groupedView,
                    onClick = { groupedView = !groupedView },
                )
            }
            Spacer(Modifier.weight(1f))
            ClawIcon(onClick = { showDestroyDialog = true })
            Spacer(Modifier.width(8.dp))
            Box {
                Column(
                    modifier =
                        Modifier.size(40.dp).clickable { menuExpanded = true },
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    repeat(3) {
                        Box(
                            modifier =
                                Modifier.size(3.9.dp)
                                    .clip(CircleShape)
                                    .background(MaterialTheme.colorScheme.onSurface),
                        )
                        if (it < 2) Spacer(Modifier.height(2.2.dp))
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

        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = { Text("搜索标签页") },
            singleLine = true,
            shape = RoundedCornerShape(999.dp),
            modifier = Modifier.fillMaxWidth().padding(vertical = 10.dp),
        )

        if (selectMode) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(bottom = 10.dp),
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
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.fillMaxSize(),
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
        if (highlighted) EllaPink.copy(alpha = 0.16f)
        else MaterialTheme.colorScheme.surfaceVariant
    val titleColor = MaterialTheme.colorScheme.onSurface
    Column(
        modifier =
            Modifier.fillMaxWidth()
                .aspectRatio(0.88f)
                .clip(RoundedCornerShape(18.dp))
                .background(cardColor)
                .then(
                    if (highlighted) {
                        Modifier.border(2.dp, EllaPink, RoundedCornerShape(18.dp))
                    } else {
                        Modifier
                    },
                )
                .clickable { onClick() }
                .padding(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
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
        Spacer(Modifier.height(10.dp))
        // Focus 无网页缩略图捕获，预览区显示站点图标/狐狸与网址，不造假截图。
        Box(
            modifier =
                Modifier.fillMaxWidth()
                    .weight(1f)
                    .clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.background),
            contentAlignment = Alignment.Center,
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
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
    Canvas(modifier = Modifier.size(26.dp).clickable { onClick() }) {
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

/** 魔爪抓痕清理图标（用户矢量 ic_claw_simple，颜色跟三点 onSurface）。 */
@Composable
private fun ClawIcon(onClick: () -> Unit) {
    val tint = MaterialTheme.colorScheme.onSurface.toArgb()
    AndroidView(
        factory = { context ->
            ImageView(context).apply {
                setImageResource(R.drawable.ic_claw_simple)
                setColorFilter(tint)
                scaleType = ImageView.ScaleType.FIT_CENTER
            }
        },
        update = { it.setColorFilter(tint) },
        modifier = Modifier.size(40.dp).clickable { onClick() },
    )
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
