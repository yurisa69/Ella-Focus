#!/usr/bin/env python3
"""Ella stage 11: GeckoView webpage color -> Android bottom system area."""
from pathlib import Path

ROOT = Path.cwd()
FOCUS = ROOT / "mobile/android/focus-android"
APP = FOCUS / "app/src/main/java/org/mozilla/focus"


def patch(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    count = text.count(old)
    assert count == 1, f"{label}: anchor count {count}, expected 1: {path}"
    path.write_text(text.replace(old, new))
    print(f"Patch OK: {label}")


# The app already owns GeckoRuntime and initializes WebExtensionSupport here.
app = APP / "FocusApplication.kt"
patch(
    app,
    "import org.mozilla.focus.biometrics.LockObserver\n",
    "import org.mozilla.focus.browser.EllaPageColorSync\n"
    "import org.mozilla.focus.biometrics.LockObserver\n",
    "FocusApplication import page color sync",
)
patch(
    app,
    """            onNewTabOverride = { _, engineSession, url, selected, isPrivate ->
                components.tabsUseCases.addTab(
                    url = url,
                    selectTab = selected,
                    engineSession = engineSession,
                    private = isPrivate,
                )
            },
            onCloseTabOverride = { _, sessionId -> components.tabsUseCases.removeTab(sessionId) },
            onSelectTabOverride = { _, sessionId -> components.tabsUseCases.selectTab(sessionId) },
            onExtensionsLoaded = { extensions ->
                components.addonUpdater.registerForFutureUpdates(extensions)
                if (extensions.any { it.isUnsupported() }) {
                    components.supportedAddonsChecker.registerForChecks()
                } else {
                    components.supportedAddonsChecker.unregisterForChecks()
                }
            },
            onUpdatePermissionRequest = components.addonUpdater::onUpdatePermissionRequest,
        )
    }""",
    """            onUpdatePermissionRequest = components.addonUpdater::onUpdatePermissionRequest,
        )
        EllaPageColorSync.initialize(this, components.store)
    }""",
    "FocusApplication initialize page color extension",
)

main = APP / "activity/MainActivity.kt"
patch(
    main,
    "import org.mozilla.focus.fragment.BrowserFragment\n",
    "import org.mozilla.focus.browser.EllaPageColorSync\n"
    "import org.mozilla.focus.fragment.BrowserFragment\n",
    "MainActivity import page color sync",
)
patch(
    main,
    "        setContentView(binding.root)\n",
    "        setContentView(binding.root)\n"
    "        EllaPageColorSync.attach(this, components.store)\n",
    "MainActivity attach page color sync",
)

print("Stage 11 page color sync patch applied")
