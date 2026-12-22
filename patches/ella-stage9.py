#!/usr/bin/env python3
"""Ella 阶段9补丁：地址栏左侧按钮改站点信息卡。

左按钮此前与框内紫色狐狸同开跟踪保护（拦截信息）面板，真机反馈
应像参考浏览器那样显示站点信息卡：域名、连接是安全的、Cookie 和
网站数据、上次访问时间。本阶段在 BrowserFragment 加
showEllaSiteInfoPanel()，卡片本体在 ella-src/browser/
EllaSiteInfoPanel.kt（fetch-upstream.sh 复制进源码）；左按钮点击
目标在阶段4补丁内改到该函数，狐狸仍开跟踪保护面板不变。
连接行点击进现有证书/连接详情（返回站点信息卡），Cookie 行点击
进隐私设置，均为真实功能。Cookie 副标题按当前拦截设置如实写
（默认跨站隔离不写成已阻止）；上次访问写「本次浏览」，Ella 不存
历史，不照抄参考浏览器的「今天」。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: 锚点出现 {count} 次（期望 1）：{path}"
    path.write_text(text.replace(old, new))
    print(f"补丁OK {label}")


def kt(rel: str) -> pathlib.Path:
    return FOCUS / "app/src/main/java/org/mozilla/focus" / rel


_fragment = kt("fragment/BrowserFragment.kt")
patch(
    _fragment,
    "import mozilla.components.browser.state.state.SessionState\n",
    "import mozilla.components.browser.state.state.SecurityInfo\n"
    "import mozilla.components.browser.state.state.SessionState\n",
    "BrowserFragment SecurityInfo import",
)
patch(
    _fragment,
    "import org.mozilla.focus.browser.integration.BrowserToolbarIntegration\n",
    "import org.mozilla.focus.browser.EllaConnectionState\n"
    "import org.mozilla.focus.browser.EllaSiteInfoPanel\n"
    "import org.mozilla.focus.browser.integration.BrowserToolbarIntegration\n",
    "BrowserFragment 站点信息卡 import",
)
patch(
    _fragment,
    "import org.mozilla.focus.state.AppAction\n",
    "import org.mozilla.focus.state.AppAction\n"
    "import org.mozilla.focus.state.Screen\n",
    "BrowserFragment Screen import",
)
patch(
    _fragment,
    "    private fun reloadCurrentTab() {",
    '''    /**
     * Ella site information card from the address bar left icon:
     * host, connection security, cookie policy and last visit.
     * The fox button keeps opening the tracking protection panel.
     */
    fun showEllaSiteInfoPanel() {
        val url = tab.content.url
        val uri = url.toUri()
        val connectionState =
            when {
                tab.content.securityInfo.isSecure -> EllaConnectionState.SECURE
                tab.content.loading ||
                    tab.content.securityInfo is SecurityInfo.Unknown ||
                    (uri.scheme != "http" && uri.scheme != "https") ->
                    EllaConnectionState.UNKNOWN
                else -> EllaConnectionState.INSECURE
            }
        val cookieSummary =
            when (requireContext().settings.shouldBlockCookiesValue) {
                getString(R.string.yes) -> "已阻止所有 Cookie"
                getString(R.string.third_party_only) -> "已阻止第三方 Cookie"
                getString(R.string.third_party_tracker) -> "已阻止第三方跟踪 Cookie"
                getString(R.string.no) -> "未阻止 Cookie"
                else -> "第三方 Cookie 已隔离"
            }
        EllaSiteInfoPanel(
                context = requireContext(),
                host = uri.host ?: url,
                favicon = tab.content.icon,
                connectionState = connectionState,
                cookieSummary = cookieSummary,
                onConnectionClick = { showEllaConnectionInfo() },
                onCookieClick = {
                    requireComponents.appStore.dispatch(
                        AppAction.OpenSettings(page = Screen.Settings.Page.Privacy)
                    )
                },
            )
            .show()
    }

    /** Certificate / connection details from the site information card. */
    private fun showEllaConnectionInfo() {
        val panel =
            if (showCertificateDetailsLink()) {
                CertificateDetailsPanel(
                    context = requireContext(),
                    qwacStatusRequest =
                        qwacStatusRequest ?: QwacStatusRequest(tab.engineState.engineSession),
                    tabUrl = tab.content.url,
                    certificate = tab.content.securityInfo.certificate,
                    goBack = { showEllaSiteInfoPanel() },
                )
            } else {
                ConnectionDetailsPanel(
                    context = requireContext(),
                    tabTitle = tab.content.title,
                    tabUrl = tab.content.url,
                    isConnectionSecure = tab.content.securityInfo.isSecure,
                    goBack = { showEllaSiteInfoPanel() },
                )
            }
        panel.show()
    }

    private fun reloadCurrentTab() {''',
    "BrowserFragment 站点信息卡函数",
)



# 不安全警告三角照参考浏览器：实心红三角带深色感叹号镂空，
# 上游 mozac 警告是描边三角，不还原。
(FOCUS / "app/src/main/res/drawable/ella_ic_warning_solid.xml").write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#E5484D"
        android:fillType="evenOdd"
        android:pathData="M12,3.2L21.4,19.6Q21.8,20.4 20.9,20.4H3.1Q2.2,20.4 2.6,19.6ZM11.1,9.6h1.8v5.4h-1.8zM12,16.4a1.15,1.15 0,1 0,0 2.3a1.15,1.15 0,1 0,0 -2.3z" />
</vector>
"""
)
print("补丁OK 实心红警告三角")


# Cookie 图标用描边线条版：咬口轮廓描边加实心圆点，
# 颜色随主题 tint。
(FOCUS / "app/src/main/res/drawable/ella_ic_cookie_solid.xml").write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="@android:color/transparent"
        android:strokeColor="@android:color/white"
        android:strokeWidth="1.8"
        android:strokeLineCap="round"
        android:strokeLineJoin="round"
        android:pathData="M17,3.3A10,10 0,1 0,22 12Q19.2,10.8 18.9,8.2Q18.7,5.2 17,3.3Z" />
    <path
        android:fillColor="@android:color/white"
        android:pathData="M11,8.3a1.2,1.2 0,1 0,0 2.4a1.2,1.2 0,1 0,0 -2.4zM8.5,13.2a1.3,1.3 0,1 0,0 2.6a1.3,1.3 0,1 0,0 -2.6zM15,14.5a1,1 0,1 0,0 2a1,1 0,1 0,0 -2z" />
</vector>
"""
)
print("补丁OK 描边曲奇 Cookie 图标")

# 三点菜单图标：上游圆点半径 1.5 且偏右，真机看着像小方块。
# 改居中圆点半径 2.1，上下点 y=4.8/19.2。
_dots = ROOT / "mobile/android/android-components/components/ui/icons/src/main/res/drawable/mozac_ic_more_vertical_round_24.xml"
_dots.write_text(
    """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="@color/mozac_ui_icons_fill"
        android:pathData="M12,2.7a2.1,2.1 0,1 0,0 4.2a2.1,2.1 0,1 0,0 -4.2zM12,9.9a2.1,2.1 0,1 0,0 4.2a2.1,2.1 0,1 0,0 -4.2zM12,17.1a2.1,2.1 0,1 0,0 4.2a2.1,2.1 0,1 0,0 -4.2z" />
</vector>
"""
)
print("补丁OK 三点菜单圆形大圆点")

# 收尾断言：左按钮开站点信息卡、狐狸仍开跟踪保护面板
_toolbar = kt("browser/integration/BrowserToolbarIntegration.kt").read_text()
assert "fragment.showEllaSiteInfoPanel()" in _toolbar, "左按钮未接站点信息卡"
assert _toolbar.count("fragment.showTrackingProtectionPanel()") == 1, (
    "跟踪保护面板应只剩狐狸一处入口"
)
_fragment_text = _fragment.read_text()
for _needle in ["fun showEllaSiteInfoPanel()", "EllaSiteInfoPanel(", "已阻止第三方 Cookie"]:
    assert _needle in _fragment_text, f"站点信息卡接线缺失：{_needle}"
print("补丁OK 阶段9收尾断言通过")
print("阶段9站点信息卡补丁全部应用完成")
