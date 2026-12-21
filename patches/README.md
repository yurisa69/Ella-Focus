# Ella 补丁集说明

阶段1补丁只做构建必需的最小改动，不接扩展、不加广告规则、不做品牌大改、不加翻译。

1. `ella-mozconfig.gradle` 覆盖上游 `mobile/android/gradle/mozconfig.gradle`。
   上游原文件要求先跑 mach configure 生成 config.status.json；Ella 阶段1走
   GeckoView Artifact Mode 现成构件加 Gradle 直编，补丁按 `mozconfig.ella`
   和 `upstream.lock` 合成同样的 gradle.mozconfig 结构（topsrcdir、topobjdir、
   substs、defines、source_repo、configureMavenRepositories）。
2. `scripts/fetch-upstream.sh` 把 Focus 的 ABI splits 收窄为只含 arm64-v8a，
   避免一次构建产出三个 ABI 的 APK。
