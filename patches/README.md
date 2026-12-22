# Ella 补丁集说明

阶段1补丁只做构建必需的最小改动，不接扩展、不加广告规则、不做品牌大改、不加翻译。

1. `ella-mozconfig.gradle` 覆盖上游 `mobile/android/gradle/mozconfig.gradle`。
   上游原文件要求先跑 mach configure 生成 config.status.json；Ella 阶段1走
   GeckoView Artifact Mode 现成构件加 Gradle 直编，补丁按 `mozconfig.ella`
   和 `upstream.lock` 合成同样的 gradle.mozconfig 结构（topsrcdir、topobjdir、
   substs、defines、source_repo、configureMavenRepositories）。
2. `scripts/fetch-upstream.sh` 把 Focus 的 ABI splits 收窄为只含 arm64-v8a，
   避免一次构建产出三个 ABI 的 APK。

阶段3补丁（应用名 Ella + 扩展最小闭环，图标保持官方 Focus 不动）：

3. `ella-stage3.py` 在取片后逐处断言应用：应用名改 Ella（main/beta/nightly
   的 app.xml）、`feature-addons` 依赖、Components 四件套装配（AMO 集合
   mozilla/Extensions-for-Android，client 用未包装的 GeckoViewFetchClient）、
   FocusApplication 补全扩展初始化回调、浏览器菜单与设置页扩展入口、
   高级设置总开关「允许扩展在隐私页运行」默认开并即时生效、MainActivity
   挂 popup/options 观察者与权限提示 feature、Ella 中文文案。
4. `ella-src/org/mozilla/focus/addons/` 三个新文件复制进 Focus 源码：
   扩展管理页、安装/权限/更新提示调度、popup/options 承载页。

阶段6补丁（正版书签移植，取代阶段5自写书签）：

5. `ella-stage6.py` 接入官方 Places 书签存储
   （`browser-storage-sync` 的 `PlacesBookmarksStorage`）与官方 HTML
   导入（`lib-bookmarks-file`），Components 单例、设置页与首页/浏览页
   菜单入口、星标收藏切换、文案。同步、遥测、私密锁不接入。
6. `ella-src/org/mozilla/focus/bookmarks/` 两个新文件复制进 Focus
   源码：书签管理页（照正式版书签界面结构适配 Focus 导航与主题）
   与 HTML 导出生成器（读官方书签树）。旧自写书签四文件已删除，
   旧数据不迁移。

阶段7补丁（深黑主题档，Brave 深灰）：

7. `ella-stage7.py` 在原浅色/深色/跟随系统三档之外加第四档「深黑」：
   偏好键同正式版 `pref_key_oled_theme`，与三档同组互斥持久化；
   配色整套照 Brave 深色阶梯（底 `#1B1B1F`、低容器 `#24242A`、
   卡片 `#2A2A30`、最高 `#34343B`、选中 `#3A3A42`、文字 `#D6D5DA`），
   搜索框保留现色 `#121114` 独立解耦；
   主要表面改走主题 attr，`AppTheme.Oled` 覆盖，现三档不变。
   强调色保留 Focus 粉色，与深色档一致。

阶段8补丁（界面修复）：

8. `ella-stage8.py` 删除浏览页左侧垃圾桶按钮与清除 CFR，
   「清除浏览数据」移入右侧三点菜单。狐狸边距统一、谷歌去圆底、
   盾牌删干净、站点信息图标、简短域名在阶段4/5补丁内；
   书签页 Brave 布局与标签圆数字在 ella-src 内。

阶段9补丁（站点信息卡）：

9. `ella-stage9.py` 给地址栏左侧滑杆按钮接站点信息卡
   （`ella-src/org/mozilla/focus/browser/EllaSiteInfoPanel.kt`）：
   域名、连接是安全的、Cookie 和网站数据、上次访问时间；
   狐狸仍开跟踪保护面板。连接行进证书/连接详情，Cookie 行进
   隐私设置，Cookie 副标题按当前拦截设置如实写，上次访问写
   「本次浏览」（不存历史，不照抄「今天」）。


阶段11补丁（网页底部颜色同步 Android 系统导航区域）：

10. `ella-stage11.py` 在 FocusApplication 的现有 WebExtensionSupport 初始化之后，
    安装 Ella 内置 GeckoView WebExtension，并通过 Native Messaging 接收当前活动
    标签页的颜色；MainActivity 监听页面颜色与 Fragment 可见状态，更新底部安全区域
    背景及导航图标明暗。非浏览器页面恢复原主题导航栏颜色。实现不调用 WebView API，
    不改变 Edge-to-Edge / Insets padding 逻辑。
11. `ella-src/org/mozilla/focus/browser/EllaPageColorSync.kt` 负责原生扩展安装、
    当前标签页 URL 校验、颜色消息校验、系统栏更新与非网页界面恢复。
12. `ella-webextension/ella-page-color/` 是内置扩展：content script 优先读取
    `meta theme-color`，否则读取视口底部可见元素及祖先背景；监听 DOM/主题属性变化、
    滚动、尺寸变化、SPA history 与标签页重新激活。渐变/图片背景无法可靠还原为
    单一像素颜色时，回退到可计算的背景色。
