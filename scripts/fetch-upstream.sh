#!/usr/bin/env bash
# 按 upstream.lock 稀疏取上游 mobile/android 一片，校验 commit，应用 Ella 最小补丁。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/upstream.lock"
DEST="${1:-$ROOT/upstream}"

rm -rf "$DEST"
git clone --filter=blob:none --no-checkout --depth 1 --branch "$upstream_tag" \
  "$upstream_repo" "$DEST"
cd "$DEST"
git sparse-checkout init --cone
git sparse-checkout set mobile/android gradle netwerk/dns browser/extensions/webcompat toolkit/crashreporter/annotations
git checkout --quiet

actual="$(git rev-parse HEAD)"
if [ "$actual" != "$upstream_commit" ]; then
  echo "上游 commit 不符：期望 $upstream_commit，实际 $actual" >&2
  exit 1
fi
echo "上游锁定校验通过：$upstream_tag $actual"

# 补丁1：mozconfig 合成，替代 mach configure 产物
cp "$ROOT/patches/ella-mozconfig.gradle" mobile/android/gradle/mozconfig.gradle

# 补丁2：ABI splits 只留 arm64-v8a
python3 - <<'PY'
from pathlib import Path
p = Path("mobile/android/focus-android/app/build.gradle")
s = p.read_text()
old = 'include "armeabi-v7a", "arm64-v8a", "x86_64"'
new = 'include "arm64-v8a"'
assert s.count(old) == 1, "ABI splits 行未找到或不唯一"
p.write_text(s.replace(old, new))
print("ABI splits 已收窄为 arm64-v8a")
PY

# 补丁3：生成 lib/crash 的 CrashReport.kt。
# 上游由构建系统 GeneratedFile 生成到 objdir，Gradle 把该目录注册为静态源码；
# Gradle 直编没有这一步，这里按上游链路复刻：load.py 校验
# toolkit/crashreporter/CrashAnnotations.yaml 生成 validated.yaml，
# generate.py 读 validated.yaml 生成 CrashReport.kt。
python3 - <<'PY'
import importlib.util
import pathlib
import subprocess
import sys

try:
    import yaml  # noqa: F401
except ImportError:
    target = pathlib.Path("objdir-ella/pylibs").resolve()
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "--quiet",
         "--disable-pip-version-check", "--target", str(target), "pyyaml"]
    )
    sys.path.insert(0, str(target))

base = pathlib.Path("toolkit/crashreporter/annotations").resolve()


def load_py_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validated = pathlib.Path("objdir-ella/validated.yaml").resolve()
validated.parent.mkdir(parents=True, exist_ok=True)
load_module = load_py_module("ella_crash_load", base / "load.py")
with open(validated, "w") as out:
    load_module.main(out)

out_path = pathlib.Path(
    "objdir-ella/mobile/android/android-components/components/lib/crash"
    "/src/main/java/mozilla/components/lib/crash/service/CrashReport.kt"
).resolve()
out_path.parent.mkdir(parents=True, exist_ok=True)
generate_module = load_py_module("ella_crash_generate", base / "generate.py")
with open(out_path, "w") as out:
    generate_module.main(out, str(validated))

content = out_path.read_text()
assert "class CrashReport" in content, "CrashReport.kt 生成内容异常"
print(f"CrashReport.kt 已生成：{out_path}（{len(content)} 字节）")
PY

# 补丁4：阶段3 应用名 Ella + 扩展最小闭环
python3 "$ROOT/patches/ella-stage3.py"
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/addons
cp "$ROOT"/patches/ella-src/org/mozilla/focus/addons/*.kt \
  mobile/android/focus-android/app/src/main/java/org/mozilla/focus/addons/
echo "阶段3扩展补丁已应用"

# 补丁6：阶段4 只留谷歌/包名/删搜索建议/首页图标/去遥测
python3 "$ROOT/patches/ella-stage4.py"
echo "阶段4补丁已应用"

# 补丁7：阶段5 谷歌图标/狐狸26/圆形标签/圆角/不自动聚焦
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/tabs
cp "$ROOT"/patches/ella-src/org/mozilla/focus/tabs/*.kt \
  mobile/android/focus-android/app/src/main/java/org/mozilla/focus/tabs/
python3 "$ROOT/patches/ella-stage5.py"
echo "阶段5补丁已应用"

# 补丁8：阶段6 正版书签（官方 Places 存储 + 正式版界面适配 + 官方导入）
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/bookmarks
cp "$ROOT"/patches/ella-src/org/mozilla/focus/bookmarks/*.kt \
  mobile/android/focus-android/app/src/main/java/org/mozilla/focus/bookmarks/
python3 "$ROOT/patches/ella-stage6.py"
echo "阶段6补丁已应用"

# 补丁9：阶段7 深黑主题档（Brave 深灰阶梯，保留原深浅三档）
python3 "$ROOT/patches/ella-stage7.py"
echo "阶段7补丁已应用"

# 补丁10：阶段8 垃圾桶删掉、清除进三点菜单
python3 "$ROOT/patches/ella-stage8.py"
echo "阶段8补丁已应用"

# 补丁11：阶段9 地址栏左侧站点信息卡
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/browser
cp "$ROOT"/patches/ella-src/org/mozilla/focus/browser/*.kt \
  mobile/android/focus-android/app/src/main/java/org/mozilla/focus/browser/
python3 "$ROOT/patches/ella-stage9.py"
python3 "$ROOT/patches/ella-stage10.py"
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/logins
cp "$ROOT"/patches/ella-src/org/mozilla/focus/logins/*.kt mobile/android/focus-android/app/src/main/java/org/mozilla/focus/logins/
python3 "$ROOT/patches/ella-stage11.py"
python3 "$ROOT/patches/ella-stage12.py"
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/history mobile/android/focus-android/app/src/main/java/org/mozilla/focus/privacy
cp "$ROOT"/patches/ella-src/org/mozilla/focus/history/*.kt mobile/android/focus-android/app/src/main/java/org/mozilla/focus/history/
cp "$ROOT"/patches/ella-src/org/mozilla/focus/privacy/*.kt mobile/android/focus-android/app/src/main/java/org/mozilla/focus/privacy/
python3 "$ROOT/patches/ella-stage13.py"
python3 "$ROOT/patches/ella-stage14.py"
python3 "$ROOT/patches/ella-stage15.py"
python3 "$ROOT/patches/ella-stage16.py"
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/session/ui
cp "$ROOT"/patches/ella-src/org/mozilla/focus/session/ui/*.kt \
  mobile/android/focus-android/app/src/main/java/org/mozilla/focus/session/ui/
python3 "$ROOT/patches/ella-stage17.py"
python3 "$ROOT/patches/ella-stage18.py"
python3 "$ROOT/patches/ella-stage19.py"
python3 "$ROOT/patches/ella-stage20.py"
python3 "$ROOT/patches/ella-stage21.py"
python3 "$ROOT/patches/ella-stage22.py"
python3 "$ROOT/patches/ella-stage23.py"
python3 "$ROOT/patches/ella-stage24.py"
python3 "$ROOT/patches/ella-stage25.py"
python3 "$ROOT/patches/ella-stage26.py"
python3 "$ROOT/patches/ella-stage27.py"
python3 "$ROOT/patches/ella-stage28.py"
python3 "$ROOT/patches/ella-stage29.py"
python3 "$ROOT/patches/ella-stage30.py"
python3 "$ROOT/patches/ella-stage31.py"
mkdir -p mobile/android/focus-android/app/src/main/java/org/mozilla/focus/crash
cp "$ROOT"/patches/ella-src/org/mozilla/focus/crash/*.kt mobile/android/focus-android/app/src/main/java/org/mozilla/focus/crash/
python3 "$ROOT/patches/ella-stage32.py"
python3 "$ROOT/patches/ella-stage33.py"
python3 "$ROOT/patches/ella-stage34.py"
python3 "$ROOT/patches/ella-stage35.py"
echo "阶段9补丁已应用"

# 补丁5：release 固定签名注入（只动构建配置）。
# 上游 release 默认借 signingConfigs.debug（官方包由外部服务签名），
# 无环境变量/属性入口读自定义 keystore，故在 app/build.gradle 末尾追加
# signingConfigs.ella 并挂到 release。加密 keystore 的 base64 在仓库
# patches/ella-release.keystore.b64，工作流还原后注入环境变量：
# ELLA_KEYSTORE_PATH / ELLA_KEYSTORE_PASSWORD（唯一 Secret），
# 别名固定 Ella、密钥密码与库密码相同，缺省即按此取值。
# 缺路径或密码时不注入（保持上游 debug 兜底），工作流会在构建前以「签名未配置」
# 报错、构建后以证书 CN=Ella 断言兜底，不会静默发 debug 签名包。
python3 - <<'PY'
from pathlib import Path

p = Path("mobile/android/focus-android/app/build.gradle")
s = p.read_text()
assert "signingConfigs.debug" in s, "上游 release 签名锚点未找到"
assert "ELLA_KEYSTORE_PATH" not in s, "签名注入补丁重复应用"
s += '''

// Ella 固定签名（fetch-upstream.sh 补丁5 注入，勿手改上游文件）
def ellaKeystorePath = System.getenv("ELLA_KEYSTORE_PATH")
def ellaKeystorePassword = System.getenv("ELLA_KEYSTORE_PASSWORD")
def ellaKeyAlias = System.getenv("ELLA_KEY_ALIAS") ?: "Ella"
def ellaKeyPassword = System.getenv("ELLA_KEY_PASSWORD") ?: ellaKeystorePassword
if (ellaKeystorePath && ellaKeystorePassword) {
    android {
        signingConfigs {
            ella {
                storeFile file(ellaKeystorePath)
                storePassword ellaKeystorePassword
                keyAlias ellaKeyAlias
                keyPassword ellaKeyPassword
                storeType "PKCS12"
                enableV2Signing true
                enableV3Signing true
            }
        }
        buildTypes {
            release {
                signingConfig = signingConfigs.ella
            }
        }
    }
} else {
    println "Ella 签名未配置：缺 ELLA_KEYSTORE_PATH 等环境变量，release 将沿用上游 debug 签名"
}
'''
p.write_text(s)
print("release 签名注入补丁已应用")
PY

echo "上游取片完成：$DEST"
