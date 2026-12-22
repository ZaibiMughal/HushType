"""The HushType window: Home (stats and recent dictations), Dictionary,
Style, Settings and Getting started.

The pages are a local HTML file (resources/ui/index.html) shown in a
WKWebView; nothing is loaded from the internet. The page talks to the app
through one message handler and gets state back as JSON. Main thread only.
"""

import json
import threading
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import objc
from AppKit import (
    NSApp,
    NSBackingStoreBuffered,
    NSMakeRect,
    NSMenu,
    NSMenuItem,
    NSObject,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskResizable,
    NSWindowStyleMaskTitled,
)
from Foundation import NSURL
from PyObjCTools import AppHelper
from WebKit import (
    WKNavigationActionPolicyAllow,
    WKNavigationActionPolicyCancel,
    WKUserContentController,
    WKWebView,
    WKWebViewConfiguration,
)

from hushtype import autostart, guards, history, permissions, stats
from hushtype import hotkey as hotkeys
from hushtype.transcriber import MENU_LANGUAGES, is_supported, language_name

UI = Path(__file__).resolve().parent / "resources" / "ui" / "index.html"
VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"
RECENT_DAY_CHOICES = (1, 7, 14, 30)
RECENT_MAX = history.MAX_ENTRIES  # all that is kept, so no day is cut short
# sites the page may open in the browser
_OPENABLE_HOSTS = ("ollama.com", "github.com")
_SETTING_KEYS = (
    "hotkey",
    "language",
    "recent_days",
    "sound_cues",
    "show_overlay",
    "fast_mode",
    "translate",
    "cleanup",
    "context_awareness",
    "self_corrections",
    "command_mode",
    "polish",
    "learn_from_edits",
)


def _valid_setting(key: str, value: object) -> bool:
    """The page may only send values the app understands: a known hotkey, a
    language Whisper knows, and true or false for every switch."""
    if key == "hotkey":
        return isinstance(value, str) and value in hotkeys.LABELS
    if key == "language":
        return isinstance(value, str) and is_supported(value)
    if key == "recent_days":
        return type(value) is int and value in RECENT_DAY_CHOICES
    return isinstance(value, bool)


def _recent(history_path: Path, days: int, now: datetime | None = None) -> list[dict]:
    """Dictations from the last days, newest first."""
    if not Path(history_path).exists():
        return []
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    out = []
    for line in reversed(Path(history_path).read_text().splitlines()):
        ts = history.entry_time(line)
        if ts is None:
            continue
        if ts < cutoff:
            break  # the file is oldest first
        entry = json.loads(line)
        out.append(
            {
                "ts": entry.get("ts", ""),
                "text": entry.get("text", ""),
                "seconds": entry.get("duration_sec", 0),
            }
        )
        if len(out) >= RECENT_MAX:
            break
    return out


def recent_days(cfg: dict) -> int:
    """The Home list's span in days; a bad value in the settings file falls
    back to the default."""
    days = cfg.get("recent_days")
    return days if type(days) is int and days in RECENT_DAY_CHOICES else 7


def build_state(cfg: dict, history_path: Path, stats_path: Path) -> dict:
    """Everything the page shows, as plain JSON data."""
    languages = [{"code": c, "name": n} for c, n in MENU_LANGUAGES]
    if cfg["language"] not in (c for c, _ in MENU_LANGUAGES):
        languages.append(
            {"code": cfg["language"], "name": language_name(cfg["language"])}
        )
    try:
        version = VERSION_FILE.read_text().strip()
    except OSError:
        version = ""
    return {
        "version": version,
        "settings": {k: cfg[k] for k in _SETTING_KEYS},
        "autostart": autostart.is_enabled(),
        "onboarded": bool(cfg.get("onboarded")),
        "hotkeys": [{"key": k, "label": v} for k, v in hotkeys.LABELS.items()],
        "hotkey_label": hotkeys.LABELS.get(cfg["hotkey"], cfg["hotkey"]),
        "languages": languages,
        "dictionary": guards.dictionary_terms(cfg["dictionary_path"]),
        "corrections": cfg["corrections"],
        "styles": cfg["styles"],
        "app_categories": cfg["app_categories"],
        "stats": stats.summary(stats_path),
        "recent": _recent(history_path, recent_days(cfg)),
        "recent_days": recent_days(cfg),
    }


def ollama_running() -> bool:
    try:
        with urllib.request.urlopen(
            "http://localhost:11434/api/tags", timeout=1
        ) as resp:
            json.loads(resp.read())
        return True
    except Exception:
        return False


def install_edit_menu() -> None:
    """Menu bar apps have no Edit menu, so ⌘C, ⌘V, ⌘A and ⌘Z do nothing in
    text fields. An Edit menu (never shown) brings them back."""
    if NSApp().mainMenu() is not None:
        return
    main, edit = NSMenu.alloc().init(), NSMenu.alloc().initWithTitle_("Edit")
    for title, action, key in [
        ("Undo", "undo:", "z"),
        ("Redo", "redo:", "Z"),
        ("Cut", "cut:", "x"),
        ("Copy", "copy:", "c"),
        ("Paste", "paste:", "v"),
        ("Select All", "selectAll:", "a"),
    ]:
        edit.addItemWithTitle_action_keyEquivalent_(title, action, key)
    holder = NSMenuItem.alloc().init()
    holder.setSubmenu_(edit)
    main.addItem_(holder)
    NSApp().setMainMenu_(main)


def _openable(url: str) -> bool:
    parts = urlparse(url)
    return parts.scheme == "https" and parts.hostname in _OPENABLE_HOSTS


class _Bridge(NSObject):
    """Receives messages from the page (WKScriptMessageHandler) and keeps
    navigation on the local page (WKNavigationDelegate)."""

    def initWithOwner_(self, owner):
        self = objc.super(_Bridge, self).init()
        self.owner = owner
        return self

    def userContentController_didReceiveScriptMessage_(self, controller, message):
        try:
            body = json.loads(str(message.body()))
        except (TypeError, ValueError):
            return
        self.owner.handle(body)

    def webView_decidePolicyForNavigationAction_decisionHandler_(
        self, webview, action, handler
    ):
        url = action.request().URL()
        handler(
            WKNavigationActionPolicyAllow
            if url is not None and url.isFileURL()
            else WKNavigationActionPolicyCancel
        )


class MainWindow:
    def __init__(self, app):
        self.app = app  # HushTypeApp: owns config and applies every change
        self._bridge = _Bridge.alloc().initWithOwner_(self)
        controller = WKUserContentController.alloc().init()
        controller.addScriptMessageHandler_name_(self._bridge, "hushtype")
        config = WKWebViewConfiguration.alloc().init()
        config.setUserContentController_(controller)
        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 980, 680),
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskMiniaturizable
            | NSWindowStyleMaskResizable,
            NSBackingStoreBuffered,
            False,
        )
        self._window.setTitle_("HushType")
        self._window.setMinSize_((760, 520))
        self._window.setReleasedWhenClosed_(False)
        self._web = WKWebView.alloc().initWithFrame_configuration_(
            self._window.contentView().bounds(), config
        )
        self._web.setAutoresizingMask_(18)  # width and height follow the window
        self._web.setNavigationDelegate_(self._bridge)
        self._window.contentView().addSubview_(self._web)
        self._window.center()
        self._page = "home"
        self._loaded = False
        url = NSURL.fileURLWithPath_(str(UI))
        self._web.loadFileURL_allowingReadAccessToURL_(
            url, url.URLByDeletingLastPathComponent()
        )

    # -- showing ------------------------------------------------------------
    def show(self, page: str = "home") -> None:
        install_edit_menu()
        self._page = page
        if self._loaded:
            self._send({"type": "navigate", "page": page})
            self.push_state()
        NSApp().activateIgnoringOtherApps_(True)
        self._window.makeKeyAndOrderFront_(None)

    def is_visible(self) -> bool:
        return bool(self._window.isVisible())

    def _send(self, payload: dict):
        js = f"window.hushtype && window.hushtype.receive({json.dumps(payload)})"
        self._web.evaluateJavaScript_completionHandler_(js, None)

    def push_state(self) -> None:
        self._send({"type": "state", "state": self.app.window_state()})
        threading.Thread(target=self._push_slow_checks, daemon=True).start()

    def _push_slow_checks(self):
        payload = {
            "type": "checks",
            "ollama": ollama_running(),
            "permissions": permissions.status(),
        }
        AppHelper.callAfter(self._send, payload)

    # -- messages from the page ----------------------------------------------
    def handle(self, msg: dict) -> None:
        action = msg.get("action")
        app = self.app
        if action == "ready":
            self._loaded = True
            self._send({"type": "navigate", "page": self._page})
        elif action == "refresh":
            pass
        elif (
            action == "set"
            and msg.get("key") in (*_SETTING_KEYS, "autostart")
            and _valid_setting(msg["key"], msg.get("value"))
        ):
            app.set_option(msg["key"], msg.get("value"))
        elif action == "style" and isinstance(msg.get("styles"), dict):
            app.set_option("styles", {str(k): str(v) for k, v in msg["styles"].items()})
        elif action == "dictionary" and isinstance(msg.get("words"), list):
            app.save_dictionary([str(w) for w in msg["words"]])
        elif action == "corrections" and isinstance(msg.get("corrections"), dict):
            app.set_option(
                "corrections",
                {str(k).lower(): str(v) for k, v in msg["corrections"].items()},
            )
        elif action == "copy":
            app.copy_text(str(msg.get("text", "")))
            return
        elif action == "permission" and msg.get("key") in (
            "microphone",
            "input_monitoring",
            "accessibility",
        ):
            permissions.open_settings(msg["key"])
            if msg["key"] == "microphone":
                permissions.request_microphone()
            elif msg["key"] == "input_monitoring":
                permissions.request_input_monitoring()
            return
        elif action == "open_url" and _openable(str(msg.get("url", ""))):
            app.open_url(msg["url"])
            return
        elif action == "settings_file":
            app.open_settings_file()
            return
        elif action == "onboarded":
            app.set_option("onboarded", True)
        else:
            return
        self.push_state()
