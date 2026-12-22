#!/usr/bin/env python3
"""Ella 阶段5补丁（工具栏部分）：谷歌图标、圆形数字标签按钮、搜索框圆角。

在上游稀疏取片根目录运行，前提是阶段3、阶段4补丁已先行应用（狐狸
26dp/内边距已直接改在 ella-stage4.py 的生成源头，本文件只做断言核对，
不二次覆盖）。逐处断言锚点唯一，锚点对不上直接失败，避免上游升版后
静默打错。新增 Kotlin 文件 EllaTabCounterAction.kt 在 ella-src/ 下，
由 fetch-upstream.sh 复制进 Focus 源码树（与 addons 同方式）。

内容：
1) 搜索框左侧谷歌图标只在首页，只留彩色 G、无圆底：源图是
   google-b-m.xml 内嵌 96x96 PNG，自带 #F5F5F5 底，彩色 G 本体
   占 63x64px（x 16..78、y 16..79）。生成时按四色品牌色对
   #F5F5F5 底反混合（unblend）抠底：边缘像素还原为品牌色 +
   覆盖率 alpha，底色像素全透明，裁到 63x64 后按高 26dp、
   宽 25.6dp（63/64*26，保持宽高比）放进 40dp 槽居中，胶囊
   底色直接透出，深浅/深黑档同一张、无浅色光晕。首页编辑态用
   EditToolbar 自带 40dp
   icon 槽、显示态用 DisplayToolbar 指示器链最左新增的 40dp 图标
   槽，点击聚焦弹键盘；浏览页不接线，图标槽保持 gone、指示器链
   收拢回上游样子。
2) 标签按钮换圆形数字（EllaTabCounterAction，22dp 圆与狐狸视觉
   一致，权重/显隐逻辑不动）。
3) 搜索框背景圆角 8dp 改 20dp（框高 40dp 不变，即胶囊形）。
4) 打开软件不自动聚焦搜索框：首页停在显示模式不弹键盘，用户点搜索框
   或谷歌图标才进编辑聚焦；覆盖层编辑现有网页地址仍自动聚焦。
"""
import base64
import binascii
import pathlib
import re
import struct
import zlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
TOOLBAR = ROOT / "mobile/android/android-components/components/browser/toolbar"
SEARCH = ROOT / "mobile/android/android-components/components/feature/search"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


# ---------------------------------------------------------------------------
# 0. 前提核对：阶段4 狐狸已是 26dp 且挂框内右侧——编辑态 edit end
#    与首页/浏览页显示态 page action 都是 40dp 槽内边距 7dp，
#    实显 26dp、右缘距框右缘 7dp；首页显示态胶囊 goneEnd 8dp
#    与编辑态一致；狐狸不得再挂框外 browser action。
# ---------------------------------------------------------------------------
_fox = (FOCUS / "app/src/main/res/drawable/ella_fox_toolbar.xml").read_text()
assert _fox.count('android:width="26dp"') == 1 and _fox.count('android:height="26dp"') == 1, (
    "ella_fox_toolbar 不是 26dp，阶段4狐狸尺寸未生效"
)
_input_text = kt("input/InputToolbarIntegration.kt").read_text()
assert _input_text.count("padding = Padding(7, 7, 7, 7)") == 2, (
    "首页狐狸编辑/显示两态内边距应同为 7dp"
)
assert "Padding(5, 5, 5, 5)" not in _input_text, "首页狐狸仍有 5dp 内边距"
assert "toolbar.addPageAction(ellaAddonsPageAction)" in _input_text, "首页狐狸未挂 page action"
assert _input_text.count("8.dpToPx(toolbar.resources.displayMetrics)") == 2, (
    "首页显示态胶囊 DisplayMargins 应为 goneStart/goneEnd 同为 8dp"
)
_browser_text0 = kt("browser/integration/BrowserToolbarIntegration.kt").read_text()
assert "padding = Padding(7, 7, 7, 7)" in _browser_text0, "浏览页狐狸内边距不是 7dp"
assert "Padding(5, 5, 5, 5)" not in _browser_text0, "浏览页狐狸仍有 5dp 内边距"
assert "toolbar.addPageAction(ellaFoxAction)" in _browser_text0, "浏览页狐狸未挂 page action"
assert "toolbar.removePageAction(ellaFoxAction)" in _browser_text0, "浏览页狐狸未同步移除"
assert "addBrowserAction(ellaAddons" not in _input_text + _browser_text0, "狐狸仍挂 browser action"
assert 'mozac:actionContainerItemSize="40dp"' in (
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml"
).read_text(), "page action 槽宽不是 40dp"
print("补丁OK 前提核对 狐狸 26dp/page action 40dp 槽内边距 7dp/胶囊 goneEnd 8dp")

# ---------------------------------------------------------------------------
# 1. 谷歌图标资源：从 google-b-m.xml 提取内嵌图，反混合抠底裁 G 后生成 layer-list
# ---------------------------------------------------------------------------
def _extract_google_g(png: bytes) -> bytes:
    """从 96x96 谷歌图标抠出彩色 G 本体（63x64 RGBA PNG）。只用
    标准库，CI 无 PIL 也能跑。

    源图 G 压在 #F5F5F5 底上、边缘是品牌色与底色的混合像素。
    直接把底色置透明会留浅色光晕（深色胶囊上尤其明显），故按
    反混合还原：每个非底像素找最近的品牌色线段（底色 -> 品牌
    色），投影系数即覆盖率 alpha，再按 fg=(C-(1-alpha)*底色)/
    alpha 还原前景色。纯边缘像素恰在某条线段上、还原为品牌色
    本身；两色交界像素保留混合前景色。底色像素（含 G 中央的
    底）全透明，胶囊底色透出。"""
    palette: list[tuple[int, int, int]] = []
    alphas: list[int] = []
    idat = b""
    pos = 8
    while pos < len(png):
        length, kind = struct.unpack(">I4s", png[pos : pos + 8])
        data = png[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            assert struct.unpack(">IIBBBBB", data) == (96, 96, 8, 3, 0, 0, 0), (
                "谷歌图标 PNG 不是 96x96 8bit 调色板格式，上游已变更需重新核对"
            )
        elif kind == b"PLTE":
            palette = [tuple(data[i : i + 3]) for i in range(0, len(data), 3)]  # type: ignore[misc]
        elif kind == b"tRNS":
            alphas = list(data)
        elif kind == b"IDAT":
            idat += data
        pos += 12 + length
    assert palette and idat, "谷歌图标 PNG 缺 PLTE/IDAT"

    # 解码扫描线（每像素 1 字节调色板索引，bpp=1 还原五种滤波）。
    raw = zlib.decompress(idat)
    assert len(raw) == 96 * 97, "谷歌图标 PNG 扫描线长度异常"
    rows: list[bytearray] = []
    prev = bytearray(96)
    for y in range(96):
        ftype = raw[y * 97]
        line = bytearray(raw[y * 97 + 1 : (y + 1) * 97])
        for x in range(96):
            left = line[x - 1] if x else 0
            up = prev[x]
            up_left = prev[x - 1] if x else 0
            if ftype == 1:
                line[x] = (line[x] + left) & 0xFF
            elif ftype == 2:
                line[x] = (line[x] + up) & 0xFF
            elif ftype == 3:
                line[x] = (line[x] + (left + up) // 2) & 0xFF
            elif ftype == 4:
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                pred = left if pa <= pb and pa <= pc else up if pb <= pc else up_left
                line[x] = (line[x] + pred) & 0xFF
            else:
                assert ftype == 0, f"谷歌图标 PNG 未知滤波 {ftype}"
        rows.append(line)
        prev = line

    def pixel(x: int, y: int) -> tuple[int, int, int, int]:
        idx = rows[y][x]
        r, g, b = palette[idx]
        return r, g, b, alphas[idx] if idx < len(alphas) else 255

    # 底色与 G 本体范围锚点：变了就停下重核，不静默抠错。
    background = (245, 245, 245)
    assert pixel(48, 4) == (*background, 255), f"谷歌图标底色已变：{pixel(48, 4)}"
    brands = [(234, 67, 53), (52, 168, 83), (66, 133, 244), (251, 188, 5)]
    body = [
        (x, y)
        for y in range(96)
        for x in range(96)
        if pixel(x, y)[3] == 255
        and max(abs(pixel(x, y)[i] - background[i]) for i in range(3)) > 10
    ]
    assert body, "谷歌 G 本体未找到"
    bbox = (
        min(x for x, _ in body),
        min(y for _, y in body),
        max(x for x, _ in body),
        max(y for _, y in body),
    )
    assert bbox == (16, 16, 78, 79), f"谷歌 G 本体范围已变：{bbox}（期望 63x64）"
    for brand in brands:
        assert any(pixel(x, y)[:3] == brand for x, y in body), f"谷歌品牌色缺失：{brand}"

    def unblend(x: int, y: int) -> tuple[int, int, int, int]:
        r, g, b, a = pixel(x, y)
        assert a == 255, f"谷歌 G 裁剪区出现非不透明像素：{(x, y, a)}"
        if (r, g, b) == background:
            return 0, 0, 0, 0
        best_alpha = 0.0
        best_error = None
        for brand in brands:
            direction = [brand[i] - background[i] for i in range(3)]
            value = [c - background[i] for i, c in enumerate((r, g, b))]
            alpha = sum(value[i] * direction[i] for i in range(3)) / sum(
                d * d for d in direction
            )
            error = sum((value[i] - alpha * direction[i]) ** 2 for i in range(3))
            if best_error is None or error < best_error:
                best_error = error
                best_alpha = alpha
        alpha = min(1.0, max(0.0, best_alpha))
        if alpha <= 0:
            return 0, 0, 0, 0
        foreground = tuple(
            min(255, max(0, round((c - (1 - alpha) * background[i]) / alpha)))
            for i, c in enumerate((r, g, b))
        )
        return *foreground, round(255 * alpha)

    out = bytearray()
    for y in range(16, 80):
        out.append(0)  # filter None
        for x in range(16, 79):
            out += bytes(unblend(x, y))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", binascii.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 63, 64, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(out), 9))
        + chunk(b"IEND", b"")
    )


_plugin = (SEARCH / "src/main/assets/searchplugins/google-b-m.xml").read_text()
_matches = re.findall(r"data:image/png;base64,([A-Za-z0-9+/=]+)", _plugin)
assert len(_matches) == 1, f"google-b-m.xml 内嵌 PNG 出现 {len(_matches)} 处（期望 1）"
_png = base64.b64decode(_matches[0])
assert _png[:8] == b"\x89PNG\r\n\x1a\n", "google-b-m.xml 内嵌图不是 PNG"
_width, _height = struct.unpack(">II", _png[16:24])
assert (_width, _height) == (96, 96), f"谷歌 G 尺寸 {_width}x{_height}（期望 96x96）"
_g_dir = FOCUS / "app/src/main/res/drawable-nodpi"
_g_dir.mkdir(parents=True, exist_ok=True)
(_g_dir / "ella_google_g.png").write_bytes(_extract_google_g(_png))
print(f"补丁OK 提取谷歌图标 {_width}x{_height} 反混合抠底裁 63x64 G -> drawable-nodpi/ella_google_g.png")

# G 本体高 26dp、宽 25.6dp（63/64*26=25.59375，取 25.6 保持
# 宽高比不变形），无圆底无描边，胶囊底色透出。item 显式宽高
# 决定固有尺寸，放进 40dp 图标槽 scaleType=center 实显该尺寸。
(FOCUS / "app/src/main/res/drawable/ella_google_toolbar.xml").write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<!-- Ella 搜索框左侧谷歌图标：只留彩色 G（25.6x26dp），无圆底，
     由 ella-stage5.py 从包内 google-b-m.xml 内嵌 PNG 反混合抠
     #F5F5F5 底、裁 63x64 本体生成，深浅色同一张。 -->
<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item
        android:width="25.6dp"
        android:height="26dp"
        android:gravity="center">
        <bitmap
            android:antialias="true"
            android:filter="true"
            android:gravity="fill"
            android:src="@drawable/ella_google_g" />
    </item>
</layer-list>
"""
)
print("补丁OK 生成 ella_google_toolbar 25.6x26dp 谷歌 G（无圆底）")

# 文案：谷歌图标与标签按钮的无障碍描述。
patch(
    FOCUS / "app/src/main/res/values/strings.xml",
    "</resources>",
    """    <string name="ella_google_search_description">使用 Google 搜索</string>
    <string name="ella_tab_counter_description">标签页，当前 %1$d 个</string>
</resources>""",
    "阶段5文案",
)

# ---------------------------------------------------------------------------
# 2. 首页显示态：DisplayToolbar 指示器链最左新增 40dp 谷歌图标槽
# ---------------------------------------------------------------------------
# 布局：新槽贴地址框背景左缘，原 empty 指示器改接在新槽右侧，
# 其余指示器链（empty -> tracking -> separator -> siteInfo -> origin）
# 不动。槽默认 gone，只有首页（InputToolbarIntegration）接线显示；
# 浏览页不接线，槽保持 gone、约束收拢到背景左缘不留空位。
patch(
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml",
    """    <ImageView
        android:id="@+id/mozac_browser_toolbar_empty_indicator"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:importantForAccessibility="no"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toStartOf="@id/mozac_browser_toolbar_background"
        app:layout_constraintTop_toTopOf="parent"
        app:srcCompat="@drawable/mozac_ic_search_24" />
""",
    """    <!-- Ella: search-engine icon slot at the far left of the indicator chain. -->
    <ImageView
        android:id="@+id/mozac_browser_toolbar_ella_google_indicator"
        tools:ignore="ContentDescription"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toStartOf="@id/mozac_browser_toolbar_background"
        app:layout_constraintTop_toTopOf="parent" />

    <ImageView
        android:id="@+id/mozac_browser_toolbar_empty_indicator"
        android:layout_width="40dp"
        android:layout_height="40dp"
        android:layout_marginTop="8dp"
        android:importantForAccessibility="no"
        android:scaleType="center"
        android:visibility="gone"
        app:layout_constraintStart_toEndOf="@id/mozac_browser_toolbar_ella_google_indicator"
        app:layout_constraintTop_toTopOf="parent"
        app:srcCompat="@drawable/mozac_ic_search_24" />
""",
    "DisplayToolbar 布局谷歌图标槽",
)

_display = TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/DisplayToolbar.kt"
patch(
    _display,
    "            emptyIndicator = rootView.findViewById(R.id.mozac_browser_toolbar_empty_indicator),",
    "            ellaGoogleIndicator = rootView.findViewById(R.id.mozac_browser_toolbar_ella_google_indicator),\n"
    "            emptyIndicator = rootView.findViewById(R.id.mozac_browser_toolbar_empty_indicator),",
    "DisplayToolbar views 谷歌槽",
)
patch(
    _display,
    "    val emptyIndicator: ImageView,",
    "    val ellaGoogleIndicator: ImageView,\n    val emptyIndicator: ImageView,",
    "DisplayToolbarViews 谷歌槽",
)
# API：传 null 图标即隐藏。不参与 colors/icons 的 tint 与覆盖，
# updateIndicatorVisibility 也不碰它，地址空/非空都常显（由调用方决定）。
patch(
    _display,
    "    /** Sets a lambda to be invoked when the menu is dismissed */",
    """    /**
     * Ella: shows a search-engine icon at the far left of the indicator chain, inside the URL background. The icon
     * is not tinted. Pass a null [icon] to hide the slot (e.g. for custom tabs).
     */
    fun setEllaGoogleIcon(icon: Drawable?, contentDescription: String?, listener: (() -> Unit)?) {
        if (icon == null) {
            views.ellaGoogleIndicator.setImageDrawable(null)
            views.ellaGoogleIndicator.contentDescription = null
            views.ellaGoogleIndicator.setOnClickListener(null)
            views.ellaGoogleIndicator.background = null
            views.ellaGoogleIndicator.visibility = View.GONE
            return
        }

        views.ellaGoogleIndicator.setImageDrawable(icon)
        views.ellaGoogleIndicator.contentDescription = contentDescription
        views.ellaGoogleIndicator.visibility = View.VISIBLE
        views.ellaGoogleIndicator.setOnClickListener { listener?.invoke() }

        val outValue = TypedValue()
        context.theme.resolveAttribute(
            android.R.attr.selectableItemBackgroundBorderless,
            outValue,
            true,
        )
        views.ellaGoogleIndicator.setBackgroundResource(outValue.resourceId)
    }

    /** Sets a lambda to be invoked when the menu is dismissed */""",
    "DisplayToolbar setEllaGoogleIcon API",
)

# ---------------------------------------------------------------------------
# 3. 谷歌图标接线：只首页（编辑态 + 显示态）聚焦弹键盘，浏览页不接线
# ---------------------------------------------------------------------------
_input_toolbar = kt("input/InputToolbarIntegration.kt")
patch(
    _input_toolbar,
    "import mozilla.components.support.ktx.android.util.dpToPx",
    "import mozilla.components.support.ktx.android.util.dpToPx\n"
    "import mozilla.components.support.ktx.android.view.showKeyboard",
    "InputToolbarIntegration showKeyboard import",
)
patch(
    _input_toolbar,
    """        toolbar.addEditActionEnd(ellaAddonsEditAction)
        toolbar.addPageAction(ellaAddonsPageAction)
    }""",
    """        toolbar.addEditActionEnd(ellaAddonsEditAction)
        toolbar.addPageAction(ellaAddonsPageAction)

        // Ella：搜索框左侧谷歌图标，挂 EditToolbar 自带 40dp icon 槽
        // （框内左侧），点击聚焦输入框并弹键盘。edit colors 的 icon
        // tint 为 null，彩色 G 不会被染色。
        toolbar.edit.setIcon(
            AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_google_toolbar)!!,
            fragment.resources.getString(R.string.ella_google_search_description),
        )
        toolbar.edit.setIconClickListener {
            toolbar.edit.focus()
            toolbar.showKeyboard()
        }

        // Ella：首页启动停在显示模式（不自动聚焦弹键盘），显示态同样
        // 显示谷歌图标，点击进编辑模式聚焦弹键盘，与点搜索框一致。
        toolbar.display.setEllaGoogleIcon(
            AppCompatResources.getDrawable(toolbar.context, R.drawable.ella_google_toolbar),
            fragment.resources.getString(R.string.ella_google_search_description),
        ) {
            toolbar.editMode()
        }
    }""",
    "InputToolbarIntegration 谷歌图标",
)

# 浏览页（BrowserToolbarIntegration）不接谷歌图标：打开网站后地址框
# 左侧回到上游指示器（锁/盾），谷歌图标只在首页。收尾断言兜底零残留。
_browser_toolbar = kt("browser/integration/BrowserToolbarIntegration.kt")

# ---------------------------------------------------------------------------
# 4. 标签按钮换圆形数字：22dp 圆（与狐狸视觉一致，见 EllaTabCounterAction），
#    权重、显隐（tabs 非空才装配）与点击回调不动
# ---------------------------------------------------------------------------
patch(
    _browser_toolbar,
    "import mozilla.components.feature.tabs.toolbar.TabCounterToolbarButton\n",
    "",
    "删 TabCounterToolbarButton import",
)
patch(
    _browser_toolbar,
    "import org.mozilla.focus.state.AppAction\n",
    "import org.mozilla.focus.state.AppAction\nimport org.mozilla.focus.tabs.EllaTabCounterAction\n",
    "EllaTabCounterAction import",
)
patch(
    _browser_toolbar,
    """    private val tabsAction =
        TabCounterToolbarButton(
            lifecycleOwner = fragment,
            showTabs = {
                toolbar.hideKeyboard()
                tabCounterListener.invoke()
            },
            store = store,
            showMaskInPrivateMode = false,
            weight = { TAB_COUNTER_ACTION_WEIGHT },
        )""",
    """    private val tabsAction =
        EllaTabCounterAction(
            store = store,
            weight = { TAB_COUNTER_ACTION_WEIGHT },
        ) {
            toolbar.hideKeyboard()
            tabCounterListener.invoke()
        }""",
    "tabsAction 换圆形数字按钮",
)

# ---------------------------------------------------------------------------
# 5. 搜索框圆角 8dp -> 20dp（框高 40dp 不变）
# ---------------------------------------------------------------------------
patch(
    FOCUS / "app/src/main/res/drawable/toolbar_url_background.xml",
    '<corners android:radius="8dp" />',
    '<corners android:radius="20dp" />',
    "搜索框圆角 20dp",
)

# ---------------------------------------------------------------------------
# 收尾断言
# ---------------------------------------------------------------------------
_browser_text = _browser_toolbar.read_text()
assert "TabCounterToolbarButton" not in _browser_text, "TabCounterToolbarButton 残留"
assert "EllaTabCounterAction" in _browser_text, "EllaTabCounterAction 未接线"
assert "setEllaGoogleIcon" not in _browser_text, "浏览页谷歌图标接线残留"
assert "ella_google_toolbar" not in _browser_text, "浏览页谷歌图标资源残留"
assert "ella_google_toolbar" in _input_toolbar.read_text(), "首页谷歌图标未接线"
assert "toolbar.addPageAction(ellaFoxAction)" in _browser_text, "浏览页狐狸未挂 page action"
assert "addBrowserAction(ellaFox" not in _browser_text, "浏览页狐狸仍挂 browser action"
assert "fragment.showTrackingProtectionPanel()" in _browser_text, "浏览页狐狸未接跟踪保护面板"
for _shield in ["mozac_ic_shield", "TRACKING_PROTECTION", "addTrackingProtectionIndicator",
                "setOnTrackingProtectionClickedListener", "observeTrackingProtectionCfr",
                "toolbarShieldClicked",
                "observerSecurityIndicatorChanges", "securityIndicatorScope",
                "Indicators"]:
    assert _shield not in _browser_text, f"浏览页盾牌残留：{_shield}"
assert "addSecurityIndicator()" in _browser_text, "站点信息指示器未装配"
assert "setOnSiteInfoClickedListener" in _browser_text, "站点信息点击未接线"
assert "urlFormatter = { url -> ellaShortDomain(url) }" in _browser_text, (
    "简短域名 formatter 未接线"
)
assert "urlFormatter" not in _input_toolbar.read_text(), (
    "首页/编辑态不得挂简短域名 formatter（编辑须全网址）"
)
assert "addSecurityIndicator" not in _input_toolbar.read_text(), "首页不得显示站点信息图标"
_selector_text = (TOOLBAR / "src/main/res/drawable/mozac_ic_site_info.xml").read_text()
for _icon in ["mozac_ic_lock_24", "mozac_ic_information_24", "mozac_ic_warning_24"]:
    assert _icon in _selector_text, f"站点信息图标缺失：{_icon}"
assert "mozac_ic_shield" not in _selector_text, "站点信息选择器仍有盾形"
_display_text = (
    TOOLBAR / "src/main/java/mozilla/components/browser/toolbar/display/DisplayToolbar.kt"
).read_text()
assert "views.trackingProtectionIndicator.visibility = View.GONE" in _display_text, (
    "DisplayToolbar 盾牌未强制 GONE（加载态会漏）"
)
_google_layer = (FOCUS / "app/src/main/res/drawable/ella_google_toolbar.xml").read_text()
assert 'android:width="25.6dp"' in _google_layer, "谷歌 G layer 宽不是 25.6dp"
assert 'android:height="26dp"' in _google_layer, "谷歌 G layer 高不是 26dp"
_google_png = (FOCUS / "app/src/main/res/drawable-nodpi/ella_google_g.png").read_bytes()
assert struct.unpack(">II", _google_png[16:24]) == (63, 64), "谷歌 G PNG 不是 63x64"
assert "OpenSettings(page = Screen.Settings.Page.Addons)" in _input_toolbar.read_text(), (
    "首页狐狸未接扩展管理页"
)
_layout_text = (
    TOOLBAR / "src/main/res/layout/mozac_browser_toolbar_displaytoolbar.xml"
).read_text()
assert _layout_text.count("mozac_browser_toolbar_ella_google_indicator") == 2, (
    "谷歌图标槽 id 出现次数异常（定义 + empty 约束应为 2）"
)
_site_info_block = _layout_text.split("mozac_browser_toolbar_site_info_indicator", 1)[1].split(
    "/>", 1
)[0]
assert 'android:visibility="gone"' in _site_info_block, "site_info 布局默认不是 gone"
assert 'android:radius="20dp"' in (
    FOCUS / "app/src/main/res/drawable/toolbar_url_background.xml"
).read_text(), "搜索框圆角未改到 20dp"
print("补丁OK 阶段5收尾断言通过")
print("阶段5工具栏补丁全部应用完成")

# ---------------------------------------------------------------------------
# 6. 打开软件不自动聚焦搜索框
# ---------------------------------------------------------------------------
_url_input = kt("fragment/UrlInputFragment.kt")
# 上游首页两处无条件 editMode()（initializeViewStates + onResume 首次），
# editMode 内部 edit.focus() 弹键盘，即打开软件自动聚焦。改法：只有覆盖层
# （isOverlay，用户在浏览页点了地址栏编辑现有网页）才自动进编辑聚焦；
# 首页停在显示模式，用户点搜索框（DisplayToolbar 默认 onUrlClicked 进
# editMode）或谷歌图标（上面 display 图标点击 editMode）才聚焦弹键盘。
patch(
    _url_input,
    """        if (!isInitialized) {
            // Explicitly switching to "edit mode" here in order to focus the toolbar and select
            // all text in it. We only want to do this once per fragment.
            binding.browserToolbar.editMode()
            isInitialized = true
        }""",
    """        if (!isInitialized) {
            // Ella: only auto-focus when editing an existing tab's URL (overlay).
            // On the home screen stay in display mode so opening the app does
            // not focus the search box or pop up the keyboard; tapping the
            // search box or the Google icon enters edit mode and focuses.
            if (isOverlay) {
                binding.browserToolbar.editMode()
            }
            isInitialized = true
        }""",
    "UrlInputFragment onResume 不自动聚焦",
)
patch(
    _url_input,
    """        binding.browserToolbar.editMode()
        setHomeMenu()""",
    """        // Ella: home stays in display mode (no auto-focus/keyboard on open);
        // the overlay editing an existing tab still starts in edit mode.
        if (isOverlay) {
            binding.browserToolbar.editMode()
        } else {
            binding.browserToolbar.displayMode()
        }
        setHomeMenu()""",
    "UrlInputFragment initializeViewStates 不自动聚焦",
)
_url_input_text = _url_input.read_text()
assert _url_input_text.count("binding.browserToolbar.editMode()") == 2, (
    "UrlInputFragment editMode 应只剩覆盖层两处"
)
assert _url_input_text.count("if (isOverlay) {") >= 2, "覆盖层聚焦条件未接线"
assert "toolbar.display.setEllaGoogleIcon(" in _input_toolbar.read_text(), (
    "首页显示态谷歌图标未接线"
)
print("补丁OK 打开软件不自动聚焦断言通过")
print("阶段5补丁全部应用完成（书签接线已移至阶段6）")
