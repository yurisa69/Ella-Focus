# Ella Focus 补丁集说明

阶段1补丁只做构建必需的最小改动，不接扩展、不加广告规则、不做品牌大改、不加翻译。

1. `ella-mozconfig.gradle` 覆盖上游 `mobile/android/gradle/mozconfig.gradle`。
   上游原文件要求先跑 mach configure 生成 config.status.json；Ella 阶段1走
   GeckoView Artifact Mode 现成构件加 Gradle 直编，补丁按 `mozconfig.ella`
   和 `upstream.lock` 合成同样的 gradle.mozconfig 结构（topsrcdir、topobjdir、
   substs、defines、source_repo、configureMavenRepositories）。
2. `scripts/fetch-upstream.sh` 把 Focus 的 ABI splits 收窄为只含 arm64-v8a，
   避免一次构建产出三个 ABI 的 APK。

阶段3补丁（应用名 Ella Focus + 扩展最小闭环，图标保持官方 Focus 不动）：

3. `ella-stage3.py` 在取片后逐处断言应用：应用名改 Ella Focus（main/beta/nightly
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

阶段14补丁（软件层遥测删除）：删 Glean 使用统计/每日报告/标签统计、Nimbus 实验、Remote Settings 接线、广告与搜索页统计、崩溃报告组件与界面及直接依赖/生成插件；实验默认值写死。Gecko 内核统计在现成构件里删不了，创建引擎后显式关闭不发送。

阶段15补丁（三点菜单模式区分）：首页与网页右上角三点改自绘圆点（直径 3.9dp、间距 2.2dp），普通标签三点同工具栏图标色，隐私标签上红中黄下绿，按当前选中标签实际模式显示，不看高级开关。

阶段16补丁（首页标签圆按钮）：首页三点菜单左侧显示标签圆按钮，与浏览页共用同一按钮；打开浏览器无标签默认显示 1，有标签显示实际数；点击打开标签列表。添加新标签页直接进首页不预建空白标签（阶段12）。三点圆点直径 3.9dp、间距 2.2dp（阶段15）。

阶段17补丁（Brave式新标签+网格标签页）：首页是真标签（about:home 哨兵），点添加立刻建标签计数 +1，首页搜索本标签打开不新建，关闭全部自动补首页标签，计数为真实数。标签页换全屏网格卡片（DialogFragment 承载，狐狸图走安卓平台渲染）：圆形加号与选中卡片开关粉色 #FF4AA2、中间标签数加分组四方块、魔爪清理销毁数据卡片、三点菜单只留选择标签页/新标签页分组/关闭所有标签页/打开新的标签页。分组存本地偏好、选择可批量关闭/分组，均为真接线。Focus 无网页缩略图捕获，卡片预览区显示站点图标与网址。

阶段18补丁（首页三点扩展+返回直达首页）：首页三点菜单在书签（阶段6已有）旁加扩展项；从首页直达扩展/书签带 fromHome 标记，返回直达首页不经设置首页。NavigateUp 带 isHome，选中 about:home 首页标签时退出设置回首页界面，不再落空白浏览页；设置首页移除扩展/书签入口只放首页三点、页面保留，普通网页返回仍回网页。

阶段19补丁（历史移首页三点+删帮助）：历史入口从设置首页移到首页三点菜单书签上方，菜单文案改「历史」（只改这一处，历史页内标题仍「历史记录」），首页直达返回直达首页；设置首页移除历史入口、页面保留。首页三点顶部帮助彻底删除（菜单项、HomeMenuItem.Help、分发与 openHelpPage）；menu_help 文案与 HELP_URL 仍被设置关于页帮助入口使用，保留。

阶段20补丁（高级设置后台播放）：高级页新增「在后台播放」开关，默认开，
接内核 suspendMediaWhenInactive 的反值；拨动即时同步默认设置、引擎设置
与已打开会话。高级页顺序定为隐私模式、在后台播放、允许扩展在隐私页运行、
用外部应用打开链接、通过 USB/Wi-Fi 远程调试。

阶段21补丁（密码页加号菜单）：BaseComposeFragment 顶栏加右侧动作位；
密码页锁定提示水平居中，删导入/添加大按钮，右上角「＋」菜单顺序
添加密码、导入密码、导出密码（卡片宽 126dp），导出 CSV 与导入同格式
name,url,username,password；「已保存的密码」下方加发丝分割线。

阶段22补丁（删安全两处详细了解）：隐私与安全 → 安全的拦截危险网站、
HTTPS-Only 两处粉色「详细了解」及链接地址删干净；搜索自动完成两处保留。
HTTPS-Only 开关即时生效监听保留。

阶段23补丁（Mozilla 改 Ella Focus）：设置首页入口与页标题 Mozilla 改 Ella Focus，
帮助/隐私声明/使用条款/许可信息四行右侧图标删除，关于页标题改「关于」。

阶段24补丁（加载条跟文字同色）：网页加载条由粉色改跟工具栏文字同色，
浅色黑、深色白、深黑白自动适配；开关与链接粉色不动。

阶段25补丁（后台暂停同步通知）：在后台播放关着切后台时主动暂停媒体会话，
通知栏进度条不再跑、按钮变播放；画中画不暂停。

阶段26补丁（删 Report broken site）：报告扩展不安装，浏览器与自定义标签
菜单报告项、点击处理与计数删干净，站点兼容修复保留。

阶段27补丁（书签扩展返回直达）：浏览器菜单书签/扩展与首页狐狸扩展管理
带直达标记，返回按当前标签直达首页或原网页，不落设置首页。
