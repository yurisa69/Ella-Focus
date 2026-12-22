package org.mozilla.focus.history

import android.widget.Toast
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlinx.coroutines.launch
import mozilla.components.concept.storage.VisitInfo
import org.mozilla.focus.ext.requireComponents
import org.mozilla.focus.settings.BaseComposeFragment
import org.mozilla.focus.state.AppAction

/** 历史记录：正式版 PlacesHistoryStorage 本地存储；普通模式记录，隐私模式内核不发历史请求。 */
class EllaHistoryFragment : BaseComposeFragment() {
    override val titleText: String = "历史记录"

    @Composable
    override fun Content() {
        var visits by remember { mutableStateOf<List<VisitInfo>>(emptyList()) }
        var tick by remember { mutableIntStateOf(0) }
        LaunchedEffect(tick) {
            visits = runCatching {
                requireComponents.historyStorage.getVisitsPaginated(0, 500, emptyList())
                    .distinctBy { it.url }
            }.getOrDefault(emptyList())
        }
        Column(Modifier.fillMaxSize()) {
            Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("历史记录", style = MaterialTheme.typography.titleLarge)
                Button(
                    onClick = {
                        lifecycleScope.launch {
                            requireComponents.historyStorage.deleteEverything()
                            tick++
                            Toast.makeText(requireContext(), "历史记录已清除", Toast.LENGTH_SHORT).show()
                        }
                    },
                    enabled = visits.isNotEmpty(),
                ) { Text("全部清除") }
            }
            if (visits.isEmpty()) Text("暂无历史记录", Modifier.padding(16.dp))
            LazyColumn {
                items(visits, key = { it.url + it.visitTime }) { visit ->
                    Row(
                        Modifier.fillMaxWidth().clickable {
                            val tabId = requireComponents.tabsUseCases.addTab(
                                url = visit.url,
                                selectTab = true,
                                private = false,
                            )
                            requireComponents.appStore.dispatch(AppAction.OpenTab(tabId))
                        }.padding(16.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(visit.title?.takeIf { it.isNotBlank() } ?: visit.url,
                                style = MaterialTheme.typography.titleMedium)
                            Text(visit.url)
                            Text(SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.getDefault())
                                .format(Date(visit.visitTime)))
                        }
                        TextButton(onClick = {
                            lifecycleScope.launch {
                                requireComponents.historyStorage.deleteVisitsFor(visit.url)
                                tick++
                            }
                        }) { Text("删除") }
                    }
                    HorizontalDivider()
                }
            }
        }
    }
}
