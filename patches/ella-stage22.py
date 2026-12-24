#!/usr/bin/env python3
"""Ella 阶段22：删安全两处粉色「详细了解」及链接。

只删隐私与安全 → 安全的拦截危险网站、HTTPS-Only 两处；
搜索自动完成两处保留，LearnMoreSwitchPreference 共用组件保留。
HTTPS-Only 开关的即时生效监听保留，只去掉链接。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def kt(r):
    return FOCUS / "app/src/main/java/org/mozilla/focus" / r


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


# 1. 安全浏览开关改普通开关，删只有链接的类文件。
patch(
    FOCUS / "app/src/main/res/xml/privacy_security_settings.xml",
    "<org.mozilla.focus.settings.SafeBrowsingSwitchPreference",
    "<androidx.preference.SwitchPreference",
    "安全浏览改普通开关",
)
safe = kt("settings/SafeBrowsingSwitchPreference.kt")
assert safe.exists()
safe.unlink()
print("补丁OK 删除 SafeBrowsingSwitchPreference.kt")

# 2. HTTPS-Only 类改普通开关基类，删链接方法与 SupportUtils 引用，保留监听。
https = kt("settings/HttpsOnlyModePreference.kt")
patch(https, "import org.mozilla.focus.utils.SupportUtils\n", "", "HTTPS 删 SupportUtils 引用")
patch(
    https,
    ") : LearnMoreSwitchPreference(context, attrs) {\n\n"
    "    override fun getLearnMoreUrl() = SupportUtils.getGenericSumoURLForTopic(SupportUtils.SumoTopic.HTTPS_ONLY)\n",
    ") : androidx.preference.SwitchPreference(context, attrs) {\n",
    "HTTPS 改普通开关删链接",
)

# 3. 安全浏览链接地址函数无其他引用，整删。
patch(
    kt("utils/SupportUtils.kt"),
    """    /** Returns the Mozilla Support (SUMO) URL for safe browsing. */
    fun getSafeBrowsingURL(): String {
        val langTag = Locales.getLanguageTag(Locale.getDefault())
        return "https://support.mozilla.org/$langTag/kb/how-does-phishing-and-malware-protection-work"
    }

""",
    "",
    "删除 getSafeBrowsingURL 链接地址",
)

# 4. 断言：两处链接残留为零，自动完成两处仍在。
privacy = (FOCUS / "app/src/main/res/xml/privacy_security_settings.xml").read_text()
assert "SafeBrowsingSwitchPreference" not in privacy
assert "getLearnMoreUrl" not in https.read_text()
assert "getSafeBrowsingURL" not in kt("utils/SupportUtils.kt").read_text()
assert (FOCUS / "app/src/main/res/xml/autocomplete.xml").read_text().count("Autocomplete") >= 2
print("补丁OK 残留断言")
print("阶段22补丁完成：删安全两处详细了解")
