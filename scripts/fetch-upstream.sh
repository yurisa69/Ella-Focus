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

echo "上游取片完成：$DEST"
