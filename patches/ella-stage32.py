#!/usr/bin/env python3
"""Ella 阶段32：恢复 ellaForcePrivate 豁免。

旧版（0b07311）stage12 给 AddNewTabUseCase.invoke 加
ellaForcePrivate 参数，扩展选项页传 true 时标签强制落隐私分区，
不受高级隐私模式开关覆盖；09aac01 删掉该豁免后，阶段31 传的
private=true 被开关 provider 覆盖，普通模式下选项页实际建普通标签，
与固定隐私的扩展上下文不一致，返回闪退。现按旧版原样恢复：
参数默认 false，其余 addTab 调用点行为不变；选项页与安装后设置
链接在 ella-src 传 ellaForcePrivate=true。锚点对阶段12改过的现写法。
"""
import pathlib

ROOT = pathlib.Path.cwd()
TABS = (
    ROOT
    / "mobile/android/android-components/components/feature/tabs"
    / "src/main/java/mozilla/components/feature/tabs/TabsUseCases.kt"
)


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


patch(
    TABS,
    "            textDirectiveUserActivation: Boolean = false,\n        ): String {",
    "            textDirectiveUserActivation: Boolean = false,\n"
    "            // Ella: extension options pages pin the private partition (existing addon config lives there);\n"
    "            // exempt from the privacy-mode switch override below. Normal web tabs still follow the switch.\n"
    "            ellaForcePrivate: Boolean = false,\n"
    "        ): String {",
    "addTab 强制隐私参数",
)
patch(
    TABS,
    "                    private = ellaPrivateModeProvider?.invoke() ?: private,",
    "                    private = if (ellaForcePrivate) true else ellaPrivateModeProvider?.invoke() ?: private,",
    "addTab 强制隐私豁免",
)
assert TABS.read_text().count("ellaForcePrivate") == 2, "ellaForcePrivate 残留计数"
print("阶段32补丁完成：ellaForcePrivate 豁免恢复")
