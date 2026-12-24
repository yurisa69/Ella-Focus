#!/usr/bin/env python3
"""Ella 阶段24：加载条颜色跟工具栏文字同色，三档主题自动适配。

加载条是 Android Components 工具栏里的 ProgressBar，默认走主题
colorAccent（accentBright 粉 #FF4AA2）。只给这一条上色，不动全局
强调色，开关/链接粉色保留。颜色取 primaryText：浅色黑、深色白、
深黑白；自定义标签有背景色时取可读文字色。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


integration = (
    FOCUS / "app/src/main/java/org/mozilla/focus/browser/integration/BrowserToolbarIntegration.kt"
)
patch(
    integration,
    "import android.graphics.Color\n",
    "import android.content.res.ColorStateList\nimport android.graphics.Color\nimport android.widget.ProgressBar\n",
    "加载条 imports",
)
patch(
    integration,
    """    init {
        val context = toolbar.context
""",
    """    init {
        val context = toolbar.context

        // Ella: loading bar follows toolbar text color per theme, not accent pink.
        toolbar
            .findViewById<ProgressBar>(mozilla.components.browser.toolbar.R.id.mozac_browser_toolbar_progress)
            ?.let { progressBar ->
                val barColor =
                    backgroundColor?.let { getReadableTextColor(it) }
                        ?: ContextCompat.getColor(
                            context,
                            context.theme.resolveAttribute(R.attr.primaryText),
                        )
                progressBar.progressTintList = ColorStateList.valueOf(barColor)
                progressBar.progressBackgroundTintList =
                    ColorStateList.valueOf(ColorUtils.setAlphaComponent(barColor, 40))
            }
""",
    "加载条跟文字同色",
)
patch(
    integration,
    "import mozilla.components.support.utils.ColorUtils.getReadableTextColor\n",
    "import androidx.core.graphics.ColorUtils\nimport mozilla.components.support.utils.ColorUtils.getReadableTextColor\n",
    "ColorUtils import",
)
print("阶段24补丁完成：加载条跟文字同色")
