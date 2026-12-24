#!/usr/bin/env python3
"""Ella 阶段25：后台暂停时同步媒体通知状态。

在后台播放关着时，内核 suspendMediaWhenInactive 会停声音，但不向
媒体会话发暂停事件，通知栏仍显示播放中、进度条继续跑。切后台时
主动 controller.pause()，让通知状态跟着停。画中画及 Activity 配置变更（如屏幕旋转）时不主动暂停。
"""
import pathlib

ROOT = pathlib.Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"


def patch(p, old, new, label):
    s = p.read_text()
    assert s.count(old) == 1, (label, s.count(old), p)
    p.write_text(s.replace(old, new))
    print("补丁OK", label)


patch(
    FOCUS / "app/src/main/java/org/mozilla/focus/activity/MainActivity.kt",
    "    override fun onCreate(savedInstanceState: Bundle?) {\n",
    """    override fun onStop() {
        super.onStop()
        // Ella: background playback off -> pause media session too, so the
        // notification stops showing playing/progress advancing. Ignore
        // configuration changes (for example, screen rotation).
        if (!isChangingConfigurations && !isInPictureInPictureMode && !settings.ellaBackgroundPlayback) {
            (components.store.state.tabs + components.store.state.customTabs).forEach {
                it.mediaSessionState?.controller?.pause()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
""",
    "切后台同步暂停媒体会话",
)
print("阶段25补丁完成：后台暂停同步通知状态")
