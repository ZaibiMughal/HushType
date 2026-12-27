"""The menu bar menu and the actions the HushType window calls.

`MenuMixin` is part of `HushTypeApp`, which provides `cfg`, `transcriber`,
`hotkey`, `_model_ready`, `_actions` (the hotkey action queue) and the
overlay methods. Settings changed here are saved to the config file at once.
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import rumps
from PyObjCTools import AppHelper

from hushtype import autostart, chooser, history
from hushtype import hotkey as hotkeys
from hushtype.board import PermissionBoard
from hushtype.config import (
    CONFIG_DIR,
    HISTORY_PATH,
    SNIPPETS_DIR,
    STATS_PATH,
    save_config,
)
from hushtype.hotkey import HotkeyListener
from hushtype.paster import set_clipboard
from hushtype.pipeline import COPIED_NOTICE, RECENT_COPIES
from hushtype.runtime import notify
from hushtype.transcriber import MENU_LANGUAGES, is_supported, language_name

RECENT_MENU = "Copy a recent dictation"
PREVIEW_CHARS = 40


def recent_rows(entries: list[dict], now: datetime | None = None) -> list[tuple]:
    """(menu title, full text) for each history entry, newest first: the
    local date and time and the start of the text on one line. Titles are
    unique, because the menu is keyed by title."""
    now = now or datetime.now().astimezone()
    rows, seen = [], set()
    for entry in entries:
        text = entry["text"]
        preview = " ".join(text.split())
        if len(preview) > PREVIEW_CHARS:
            preview = preview[:PREVIEW_CHARS].rstrip() + "…"
        try:
            when = datetime.fromisoformat(entry["ts"]).astimezone(now.tzinfo)
            # always with the date: the menu is refilled only after a
            # dictation, so "today" would go stale overnight
            title = f"{when.strftime('%-d %b %H:%M')}  {preview}"
        except (ValueError, TypeError):
            title = preview
        base, n = title, 2
        while title in seen:
            title, n = f"{base} ({n})", n + 1
        seen.add(title)
        rows.append((title, text))
    return rows


def _span(days: int) -> str:
    return "24 hours" if days == 1 else f"{days} days"


class MenuMixin:
    def _build_menu(self) -> None:
        """Create the menu items (their checkmarks mirror the settings)."""
        self.enabled_item = rumps.MenuItem("Enabled", callback=self._toggle_enabled)
        self.enabled_item.state = True
        self.fast_item = rumps.MenuItem(
            "Fast mode (smaller model)", callback=self._toggle_fast
        )
        self.fast_item.state = bool(self.cfg["fast_mode"])
        self.translate_item = rumps.MenuItem(
            "Translate to English", callback=self._toggle_translate
        )
        self.translate_item.state = bool(self.cfg["translate"])
        self.polish_item = rumps.MenuItem(
            "AI polish (Ollama)", callback=self._toggle_polish
        )
        self.polish_item.state = bool(self.cfg["polish"])
        self.cleanup_item = rumps.MenuItem(
            "Cleanup filler words", callback=self._toggle_cleanup
        )
        self.cleanup_item.state = bool(self.cfg["cleanup"])
        self.autostart_item = rumps.MenuItem(
            "Start at login", callback=self._toggle_autostart
        )
        self.autostart_item.state = autostart.is_enabled()
        self.main_window = None
        self._recent_menu = rumps.MenuItem(RECENT_MENU)
        self._recent_menu.add(rumps.MenuItem("No dictations yet"))
        self._fill_recent(self._recent_rows())
        self.menu = [
            self.enabled_item,
            rumps.MenuItem("Open HushType", callback=self._show_home),
            rumps.MenuItem("Settings…", callback=self._show_settings),
            None,
            self.fast_item,
            self.translate_item,
            self.polish_item,
            self.cleanup_item,
            self._language_menu(),
            self._hotkey_menu(),
            None,
            rumps.MenuItem("Edit dictionary", callback=self._open_dictionary),
            self._recent_menu,
            rumps.MenuItem(
                "Fix a word in the last dictation…", callback=self._fix_word
            ),
            rumps.MenuItem(
                "Transcribe last recording again", callback=self._retry_last
            ),
            rumps.MenuItem("Open history", callback=self._open_history),
            rumps.MenuItem("Open saved recordings", callback=self._open_snippets),
            rumps.MenuItem("Permissions…", callback=self._show_board),
            rumps.MenuItem("Getting started", callback=self._show_start),
            rumps.MenuItem("Edit settings file", callback=self._open_settings),
            self.autostart_item,
            None,
        ]
        self.board: PermissionBoard | None = None

    # -- toggles -----------------------------------------------------------
    def _toggle_enabled(self, item):
        item.state = not item.state

    def _toggle_fast(self, item):
        item.state = not item.state
        self.cfg["fast_mode"] = bool(item.state)
        save_config(self.cfg)
        self._reconfigure_transcriber()
        notify(
            "Fast mode on: quicker, best for English."
            if item.state
            else "Accurate mode: best for other languages and names."
        )

    def _toggle_translate(self, item):
        item.state = not item.state
        self.cfg["translate"] = bool(item.state)
        save_config(self.cfg)
        self._reconfigure_transcriber()
        notify(
            "Translate mode: speak any language, English gets pasted."
            if item.state
            else "Translate off: text pastes in the language you speak."
        )

    def _toggle_polish(self, item):
        item.state = not item.state
        self.cfg["polish"] = bool(item.state)
        save_config(self.cfg)

    def _toggle_cleanup(self, item):
        item.state = not item.state
        self.cfg["cleanup"] = bool(item.state)
        save_config(self.cfg)

    def _toggle_autostart(self, item):
        if item.state:
            autostart.disable()
        else:
            autostart.enable()
        item.state = autostart.is_enabled()

    # -- language and hotkey -------------------------------------------------
    def _language_menu(self) -> rumps.MenuItem:
        self._language_parent = rumps.MenuItem("Language")
        self._language_items: dict[str, rumps.MenuItem] = {}
        for code, label in MENU_LANGUAGES:
            self._add_language_item(code, label)
        if self.cfg["language"] not in self._language_items:
            self._add_language_item(
                self.cfg["language"], language_name(self.cfg["language"])
            )
        self._language_parent.add(rumps.separator)
        self._language_parent.add(
            rumps.MenuItem("Other language…", callback=self._ask_language)
        )
        return self._language_parent

    def _add_language_item(self, code: str, label: str) -> None:
        item = rumps.MenuItem(label, callback=lambda _, c=code: self._set_language(c))
        item.state = code == self.cfg["language"]
        if "Other language…" in self._language_parent:
            self._language_parent.insert_before("Other language…", item)
        else:
            self._language_parent.add(item)
        self._language_items[code] = item

    def _set_language(self, code: str) -> None:
        self.cfg["language"] = code
        save_config(self.cfg)
        self.transcriber.set_language(code)
        for c, item in self._language_items.items():
            item.state = c == code
        notify(f"Language: {language_name(code)}")

    def _ask_language(self, _):
        reply = rumps.Window(
            "Type a Whisper language code, for example it (Italian), ko "
            "(Korean), nl (Dutch), fa (Persian) or ta (Tamil).",
            "Other language",
            default_text="",
            ok="Use",
            cancel="Cancel",
            dimensions=(220, 24),
        ).run()
        code = reply.text.strip().lower()
        if not reply.clicked or not code:
            return
        if not is_supported(code):
            notify(f'Whisper does not know the language code "{code}".')
            return
        if code not in self._language_items:
            self._add_language_item(code, language_name(code))
        self._set_language(code)

    def _hotkey_menu(self) -> rumps.MenuItem:
        parent = rumps.MenuItem("Hotkey")
        self._hotkey_items: dict[str, rumps.MenuItem] = {}
        for key, label in hotkeys.LABELS.items():
            item = rumps.MenuItem(label, callback=lambda _, k=key: self._set_hotkey(k))
            item.state = key == self.cfg["hotkey"]
            parent.add(item)
            self._hotkey_items[key] = item
        return parent

    def _set_hotkey(self, key: str) -> None:
        if key == self.cfg["hotkey"]:
            return
        new = HotkeyListener(key, self._on_hotkey_action)
        if self._model_ready:  # otherwise warmup starts whichever is current
            self.hotkey.stop()
            new.start()
        self.hotkey = new
        self.cfg["hotkey"] = key
        save_config(self.cfg)
        for k, item in self._hotkey_items.items():
            item.state = k == key
        notify(f"Hotkey: hold {hotkeys.LABELS[key]} to dictate.")

    def _open_settings(self, _):
        self.open_settings_file()

    def open_settings_file(self) -> None:
        save_config(self.cfg)  # make sure the file exists with every option
        subprocess.Popen(["/usr/bin/open", "-t", str(CONFIG_DIR / "config.json")])

    # -- the HushType window ------------------------------------------------
    def open_window(self, page: str = "home") -> None:
        """Main thread only."""
        from hushtype.window import MainWindow

        if self.main_window is None:
            self.main_window = MainWindow(self)
        self.main_window.show(page)

    def _show_home(self, _):
        self.open_window("home")

    def _show_settings(self, _):
        self.open_window("settings")

    def _show_start(self, _):
        self.open_window("start")

    def window_state(self) -> dict:
        from hushtype.window import build_state

        return build_state(self.cfg, HISTORY_PATH, STATS_PATH)

    def save_dictionary(self, words: list[str]) -> None:
        path = Path(self.cfg["dictionary_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        words = [" ".join(w.split()) for w in words if w.strip()]
        path.write_text("".join(w + "\n" for w in words))

    def copy_text(self, text: str) -> None:
        set_clipboard(text)
        self._last_copied = text

    # -- Copy a recent dictation ---------------------------------------------
    def _recent_rows(self) -> list[tuple]:
        try:
            return recent_rows(history.recent(HISTORY_PATH, RECENT_COPIES))
        except OSError:
            return []

    def _refresh_recent(self) -> None:
        """Refill the menu from history; history is read on the calling
        thread and the menu changes on the main thread."""
        rows = self._recent_rows()
        AppHelper.callAfter(self._fill_recent, rows)

    def _fill_recent(self, rows: list[tuple]) -> None:
        self._recent_menu.clear()
        if not rows:
            self._recent_menu.add(rumps.MenuItem("No dictations yet"))
            return
        for title, text in rows:
            # each item keeps its own text, never a position in the list
            self._recent_menu.add(
                rumps.MenuItem(title, callback=lambda _, t=text: self._copy_recent(t))
            )

    def _copy_recent(self, text: str) -> None:
        self.copy_text(text)
        self._overlay_notice(COPIED_NOTICE)

    def open_url(self, url: str) -> None:
        subprocess.Popen(["/usr/bin/open", url])

    def set_option(self, key: str, value: object) -> None:
        """Apply one setting from the Settings window, keeping the menu's
        checkmarks in step."""
        if key == "hotkey":
            self._set_hotkey(value)
            return
        if key == "language":
            if value != self.cfg["language"]:
                self._set_language(value)
            return
        if key == "autostart":
            autostart.enable() if value else autostart.disable()
            self.autostart_item.state = autostart.is_enabled()
            return
        if key == "recent_days":
            self._set_history_days(value)
            return
        self.cfg[key] = value
        save_config(self.cfg)
        item = {
            "fast_mode": self.fast_item,
            "translate": self.translate_item,
            "polish": self.polish_item,
            "cleanup": self.cleanup_item,
        }.get(key)
        if item is not None:
            item.state = value
        if key in ("fast_mode", "translate"):
            self._reconfigure_transcriber()

    def _set_history_days(self, days: int) -> None:
        """History is kept only as long as Home lists it, so a shorter span
        deletes older dictations, after asking."""
        now = datetime.now(UTC)  # one cutoff, so it deletes the N it asked about
        older = history.count_older(HISTORY_PATH, days, now)
        if older and not chooser.confirm(
            f"Delete {older} older dictation{'s' if older != 1 else ''}?",
            f"HushType will keep only the last {_span(days)}. "
            "Dictations older than that are deleted and cannot be restored.",
            "Delete",
        ):
            return  # the span stays as it was
        self.cfg["recent_days"] = days
        save_config(self.cfg)
        history.prune(HISTORY_PATH, days, now)
        self._refresh_recent()  # a deleted dictation must leave the menu too

    def clear_history(self) -> None:
        """Delete every dictation, after asking. Dictionary, settings, stats
        and saved recordings stay."""
        if chooser.confirm(
            "Clear your dictation history?",
            "Every dictation HushType has kept is deleted and cannot be "
            "restored. Your dictionary, settings and saved recordings stay.",
            "Clear history",
        ):
            history.clear(HISTORY_PATH)
            self._refresh_recent()

    def _open_board(self):
        if self.board is None:
            self.board = PermissionBoard()
        self.board.show()

    def _show_board(self, _):
        AppHelper.callAfter(self._open_board)

    def _open_dictionary(self, _):
        path = Path(self.cfg["dictionary_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
        subprocess.Popen(["/usr/bin/open", "-t", str(path)])

    def _retry_last(self, _):
        self._actions.put("retry")

    def _fix_word(self, _):
        """Teach a correction from the last dictation: it is applied to every
        dictation from now on."""
        last = history.last_text(HISTORY_PATH) or ""
        shown = last if len(last) <= 300 else last[:300] + "…"
        wrong = rumps.Window(
            f"Last dictation:\n\n{shown}\n\nWhich word or words came out wrong? "
            "Type them exactly as they appear.",
            "Fix a word",
            default_text="",
            ok="Next",
            cancel="Cancel",
            dimensions=(320, 24),
        ).run()
        if not wrong.clicked or not wrong.text.strip():
            return
        right = rumps.Window(
            f'What did you mean instead of "{wrong.text.strip()}"?',
            "Fix a word",
            default_text="",
            ok="Save",
            cancel="Cancel",
            dimensions=(320, 24),
        ).run()
        if not right.clicked or not right.text.strip():
            return
        fixed = self.learn_correction(wrong.text, right.text)
        if fixed and fixed != last:
            set_clipboard(fixed)
            notify("Learned. The fixed last dictation is on your clipboard.")
        else:
            notify(
                f'Learned: "{wrong.text.strip()}" will become "{right.text.strip()}".'
            )

    def _open_snippets(self, _):
        SNIPPETS_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["/usr/bin/open", str(SNIPPETS_DIR)])

    def _open_history(self, _):
        path = HISTORY_PATH
        path.touch(exist_ok=True)
        subprocess.Popen(["/usr/bin/open", "-t", str(path)])
