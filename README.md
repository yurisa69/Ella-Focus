# Ella

以 Firefox Focus 简洁体验为基础的安卓浏览器。GeckoView 内核加 Mozilla
Android Components，逐步接入 WebExtensions 扩展能力，广告拦截第一期用
uBlock Origin。不接入火狐自带翻译。

本仓库不存放上游源码。构建时按 `upstream.lock` 锁定版本稀疏取
mozilla-firefox/firefox 的 mobile/android 一片，应用 `patches/` 最小补丁，
用 GitHub Actions 只编 arm64-v8a APK。GeckoView 用 Mozilla Maven 现成
构件（Artifact Mode），不编译 Gecko 内核。

阶段1只证明构建链：不接扩展、不加广告规则、不做品牌大改。


## 网页底部颜色同步

阶段11使用 Firefox 162.0.2 已提供的 GeckoView 内置 WebExtension 与 Native Messaging。
扩展读取网页的 `meta theme-color`；没有有效值时，读取视口底部可见元素的计算背景色，
并监听 DOM、SPA 路由、滚动、尺寸与标签页激活变化。Android 只在 BrowserFragment 可见、
且消息 URL 与当前活动标签页 URL 一致时更新系统导航区域；其他界面恢复原主题颜色。
该功能不使用 WebView 的 JavaScript 注入 API，不修改现有 Edge-to-Edge / Insets padding。

内置扩展资源位于 `patches/ella-webextension/ella-page-color/`，由
`scripts/fetch-upstream.sh` 复制到 APK assets；原生逻辑位于
`patches/ella-src/org/mozilla/focus/browser/EllaPageColorSync.kt`。
