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
git sparse-checkout set mobile/android gradle netwerk/dns browser/extensions/webcompat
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

echo "上游取片完成：$DEST"
