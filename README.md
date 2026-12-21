# Ella

以 Firefox Focus 简洁体验为基础的安卓浏览器。GeckoView 内核加 Mozilla
Android Components，逐步接入 WebExtensions 扩展能力，广告拦截第一期用
uBlock Origin。不接入火狐自带翻译。

本仓库不存放上游源码。构建时按 `upstream.lock` 锁定版本稀疏取
mozilla-firefox/firefox 的 mobile/android 一片，应用 `patches/` 最小补丁，
用 GitHub Actions 只编 arm64-v8a APK。GeckoView 用 Mozilla Maven 现成
构件（Artifact Mode），不编译 Gecko 内核。

阶段1只证明构建链：不接扩展、不加广告规则、不做品牌大改。
