#!/usr/bin/env python3
"""Ella 阶段33：面包屑日志定位闪退。

#143 崩溃日志无记录，打开网页/扩展界面手势返回闪退都不留日志，
说明不是 Java 未捕获异常，可能是原生崩溃/进程被杀/finish 退出。
在返回链路关键点同步写面包屑并落盘，最后一步即定位点。
锚点对阶段18/29/30/31 改过的现写法。
"""
import pathlib

ROOT = pathlib.Path.cwd()
KT = ROOT / "mobile/android/focus-android/app/src/main/java/org/mozilla/focus"
BC = "org.mozilla.focus.crash.EllaCrashLog.breadcrumb"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


main = KT / "activity/MainActivity.kt"
# MainActivity 返回入口与各分发分支。
patch(
    main,
    """    private fun handleBackPressed() {
        val fragmentManager = supportFragmentManager
""",
    f"""    private fun handleBackPressed() {{
        {BC}(this, "MainActivity.handleBackPressed 入口 screen=${{components.appStore.state.screen}}")
        val fragmentManager = supportFragmentManager
""",
    "面包屑 MainActivity 入口",
)
patch(
    main,
    """        if (addonFragment != null && addonFragment.isVisible) {
            if (!addonFragment.onBackPressed()) {
                fragmentManager.popBackStack()
            }
            return
        }""",
    f"""        if (addonFragment != null && addonFragment.isVisible) {{
            {BC}(this, "MainActivity 分发扩展承载")
            val handled = addonFragment.onBackPressed()
            {BC}(this, "MainActivity 扩展承载 onBackPressed=$handled")
            if (!handled) {{
                {BC}(this, "MainActivity popBackStack 前")
                fragmentManager.popBackStack()
                {BC}(this, "MainActivity popBackStack 后")
            }}
            return
        }}""",
    "面包屑 扩展承载分发",
)
patch(
    main,
    """        if (urlInputFragment != null && urlInputFragment.isVisible && urlInputFragment.onBackPressed()) {""",
    f"""        {BC}(this, "MainActivity 检查 UrlInputFragment visible=${{urlInputFragment?.isVisible}}")
        if (urlInputFragment != null && urlInputFragment.isVisible && urlInputFragment.onBackPressed()) {{
            {BC}(this, "MainActivity UrlInputFragment 已处理返回")""",
    "面包屑 UrlInput 分发",
)
patch(
    main,
    """        if (browserFragment != null && browserFragment.isVisible && browserFragment.onBackPressed()) {""",
    f"""        {BC}(this, "MainActivity 检查 BrowserFragment visible=${{browserFragment?.isVisible}}")
        if (browserFragment != null && browserFragment.isVisible && browserFragment.onBackPressed()) {{
            {BC}(this, "MainActivity BrowserFragment 已处理返回")""",
    "面包屑 Browser 分发",
)
patch(
    main,
    """        // If no fragments are handling the back press, finish the activity.
        finish()""",
    f"""        // If no fragments are handling the back press, finish the activity.
        {BC}(this, "MainActivity 无分发 finish 前")
        finish()
        {BC}(this, "MainActivity finish 后")""",
    "面包屑 finish",
)

browser = KT / "fragment/BrowserFragment.kt"
# BrowserFragment 各分支。context 可能为空，用 requireContext 前先判 isAdded 不行，
# 面包屑需要 Context：用 context?.let 保证不因埋点本身闪退。
def bc(step):
    return f'context?.let {{ {BC}(it, "{step}") }}'


patch(
    browser,
    """    override fun onBackPressed(): Boolean {
        if (findInPageIntegration.onBackPressed()) {
            return true
        } else if (fullScreenIntegration.onBackPressed()) {
            return true
        } else if (sessionFeature.get()?.onBackPressed() == true) {
            return true""",
    f"""    override fun onBackPressed(): Boolean {{
        {bc("BrowserFragment.onBackPressed 入口")}
        if (findInPageIntegration.onBackPressed()) {{
            {bc("BrowserFragment findInPage 已处理")}
            return true
        }} else if (fullScreenIntegration.onBackPressed()) {{
            {bc("BrowserFragment fullScreen 已处理")}
            return true
        }} else if (sessionFeature.get()?.onBackPressed() == true) {{
            {bc("BrowserFragment sessionFeature goBack 已处理")}
            return true""",
    "面包屑 BrowserFragment 分支",
)
patch(
    browser,
    """            // Ella：普通模式多标签返回保留标签，切回首页/上一标签，
            // 不走 erase 删标签竞态。隐私模式仍走下方 erase 清除。""",
    f"""            {bc("BrowserFragment 普通模式多标签分支")}
            // Ella：普通模式多标签返回保留标签，切回首页/上一标签，
            // 不走 erase 删标签竞态。隐私模式仍走下方 erase 清除。""",
    "面包屑 普通模式分支",
)
patch(
    browser,
    """            if (target != null) {
                requireComponents.tabsUseCases.selectTab(target.id)""",
    f"""            {bc("BrowserFragment 普通模式 target 已定")}
            if (target != null) {{
                {bc("BrowserFragment selectTab 前")}
                requireComponents.tabsUseCases.selectTab(target.id)
                {bc("BrowserFragment selectTab 后 NavigateUp 前")}""",
    "面包屑 普通模式 selectTab",
)
patch(
    browser,
    """        } else if (tab.source is SessionState.Source.Internal.TextSelection) {
            erase()""",
    f"""        }} else if (tab.source is SessionState.Source.Internal.TextSelection) {{
            {bc("BrowserFragment TextSelection erase 前")}
            erase()""",
    "面包屑 TextSelection",
)
patch(
    browser,
    """            if (tab.source is SessionState.Source.External || tab.isCustomTab()) {""",
    f"""            {bc("BrowserFragment erase 兜底分支")}
            if (tab.source is SessionState.Source.External || tab.isCustomTab()) {{""",
    "面包屑 erase 兜底",
)
# erase 内 removeTab 前后与 NavigateUp 派发（阶段29 现写法）。
patch(
    browser,
    """    fun erase(shouldEraseAllTabs: Boolean = false) {
        if (shouldEraseAllTabs) {""",
    f"""    fun erase(shouldEraseAllTabs: Boolean = false) {{
        {bc("BrowserFragment.erase 入口")}
        if (shouldEraseAllTabs) {{""",
    "面包屑 erase 入口",
)
patch(
    browser,
    """            requireComponents.tabsUseCases.removeTab(tab.id)
            val selectedTabId = requireComponents.store.state.selectedTabId""",
    f"""            {bc("BrowserFragment removeTab 前")}
            requireComponents.tabsUseCases.removeTab(tab.id)
            {bc("BrowserFragment removeTab 后")}
            val selectedTabId = requireComponents.store.state.selectedTabId""",
    "面包屑 removeTab 前后",
)
print("阶段33补丁完成：面包屑日志")
