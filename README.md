# Ella Focus

以 Firefox Focus 简洁体验为基础的安卓浏览器。GeckoView 内核加 Mozilla
Android Components，接入 WebExtensions 扩展能力，广告拦截靠手动安装
uBlock Origin 等扩展。不接入火狐自带翻译。

- 包名：`com.ella.focus`（与正式版 Ella 不同，两个软件可同时安装）
- 桌面名字：Ella Focus
- 签名：别名与 CN 均为 `EllaFocus`（RSA 4096，有效期 100 年）；加密
  keystore 的 base64 在 `patches/ella-release.keystore.b64`，密码走仓库
  Secret `ELLA_KEYSTORE_PASSWORD`，不入库

换包名后数据不自动迁移：从旧包名版本升级前，先在旧版导出书签、密码并
备份扩展配置，再导入本版。

本仓库不存放上游源码。构建时按 `upstream.lock` 锁定版本稀疏取
mozilla-firefox/firefox 的 mobile/android 一片，应用 `patches/` 补丁，
用 GitHub Actions 只编 arm64-v8a APK。GeckoView 用 Mozilla Maven 现成
构件（Artifact Mode），不编译 Gecko 内核。
