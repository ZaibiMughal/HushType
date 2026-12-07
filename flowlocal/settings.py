"""Settings window. Every change applies at once and is saved. Main thread
only (open it from a menu callback or AppHelper.callAfter)."""
import json
import threading
import urllib.request
from pathlib import Path

import objc
from AppKit import (NSApp, NSBackingStoreBuffered, NSButton, NSFont, NSMakeRect,
                    NSMenu, NSMenuItem, NSObject, NSPopUpButton, NSScrollView,
                    NSTextField, NSTextView, NSWindow, NSWindowStyleMaskClosable,
                    NSWindowStyleMaskTitled, NSColor, NSBezelStyleRounded)
from PyObjCTools import AppHelper

from flowlocal import autostart
from flowlocal.cleanup import format_corrections, parse_corrections
from flowlocal import hotkey as hotkeys
from flowlocal.transcriber import MENU_LANGUAGES, language_name

_W, _H, _PAD = 520, 830, 20
_ROW = 26

# (option key, label, help text). Help text stays short: one line.
_CHECKS = {
    "General": [
        ("autostart", "Start at login", None),
        ("sound_cues", "Play sounds when recording starts and stops", None),
        ("show_overlay", "Show the status bubble while recording", None),
    ],
    "Speech": [
        ("fast_mode", "Fast mode", "A smaller model: quicker, best for English."),
        ("translate", "Translate to English", "Speak any language, English is pasted."),
        ("cleanup", "Remove filler words", "Drops um, uh and repeated words."),
    ],
    "Smart features": [
        ("context_awareness", "Spell names from the screen",
         "Reads names near your cursor so they are spelled right. Stays on this Mac."),
        ("self_corrections", "Fix self-corrections",
         "\"Tuesday, no wait, Wednesday\" becomes \"Wednesday\". Uses Ollama."),
        ("command_mode", "Command Mode",
         "Select text, hold the hotkey and say \"make this shorter\". Uses Ollama."),
        ("polish", "AI polish", "Rewrites every dictation more cleanly. Uses Ollama."),
    ],
}


def _ollama_running() -> bool:
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags",
                                    timeout=1) as resp:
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
    for title, action, key in [("Undo", "undo:", "z"), ("Redo", "redo:", "Z"),
                               ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
                               ("Paste", "paste:", "v"),
                               ("Select All", "selectAll:", "a")]:
        edit.addItemWithTitle_action_keyEquivalent_(title, action, key)
    holder = NSMenuItem.alloc().init()
    holder.setSubmenu_(edit)
    main.addItem_(holder)
    NSApp().setMainMenu_(main)


class _SettingsActions(NSObject):
    def initWithWindow_(self, owner):
        self = objc.super(_SettingsActions, self).init()
        self.owner = owner
        return self

    def checkChanged_(self, sender):
        self.owner.check_changed(sender)

    def hotkeyChanged_(self, sender):
        self.owner.hotkey_changed(sender)

    def languageChanged_(self, sender):
        self.owner.language_changed(sender)

    def saveDictionary_(self, sender):
        self.owner.save_dictionary()

    def openAdvanced_(self, sender):
        self.owner.open_advanced()


class SettingsWindow:
    def __init__(self, app):
        self.app = app  # FlowLocalApp: owns the config and applies changes
        self._actions = _SettingsActions.alloc().initWithWindow_(self)
        self._checks: list[tuple[str, NSButton]] = []
        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, _W, _H),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered, False)
        self._window.setTitle_("HushType Settings")
        self._window.setReleasedWhenClosed_(False)
        self._content = self._window.contentView()
        self._y = _H - _PAD
        self._build()
        self._window.center()

    # -- layout helpers ---------------------------------------------------
    def _place(self, view, height: float, x: float = _PAD,
               width: float = _W - 2 * _PAD, gap: float = 6):
        self._y -= height
        view.setFrame_(NSMakeRect(x, self._y, width, height))
        self._content.addSubview_(view)
        self._y -= gap
        return view

    def _heading(self, text: str):
        self._y -= 8
        label = NSTextField.labelWithString_(text)
        label.setFont_(NSFont.boldSystemFontOfSize_(13))
        self._place(label, 18)

    def _note(self, text: str, x: float = _PAD):
        label = NSTextField.labelWithString_(text)
        label.setFont_(NSFont.systemFontOfSize_(11))
        label.setTextColor_(NSColor.secondaryLabelColor())
        return self._place(label, 15, x=x, width=_W - _PAD - x, gap=4)

    def _popup(self, title: str, items: list[str], action: str):
        label = NSTextField.labelWithString_(title)
        self._y -= 4  # line the label up with the popup's text
        self._place(label, 18, width=90, gap=0)
        self._y += 22  # the popup sits on the same row
        popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(0, 0, 0, 0), False)
        popup.addItemsWithTitles_(items)
        popup.setTarget_(self._actions)
        popup.setAction_(action)
        return self._place(popup, _ROW, x=_PAD + 95, width=260, gap=8)

    def _build(self):
        self._heading("General")
        self._hotkey_keys = list(hotkeys.LABELS)
        self._hotkey_popup = self._popup(
            "Hotkey", [hotkeys.LABELS[k] for k in self._hotkey_keys],
            "hotkeyChanged:")
        self._language_popup = self._popup("Language", [], "languageChanged:")
        self._checkboxes("General")
        for section in ("Speech", "Smart features"):
            self._heading(section)
            self._checkboxes(section)
        self._ollama_label = self._note("Checking for Ollama…")

        self._heading("Your words")
        col = (_W - 2 * _PAD - 16) / 2
        right_x = _PAD + col + 16
        top = self._y
        for x, title, hint in [
                (_PAD, "Dictionary", "Names and terms, one per line."),
                (right_x, "Corrections", "what it types = what you meant")]:
            self._y = top
            label = NSTextField.labelWithString_(title)
            label.setFont_(NSFont.systemFontOfSize_weight_(12, 0.3))
            self._place(label, 16, x=x, width=col, gap=2)
            self._note(hint, x=x).setFrameSize_((col, 15))
        self._dictionary = self._text_box(_PAD, col)
        self._y += 130 + 6
        self._corrections = self._text_box(right_x, col)
        self._note("Tip: after a wrong dictation, use \"Fix a word in the last "
                   "dictation…\" in the menu.")
        save = NSButton.buttonWithTitle_target_action_(
            "Save words", self._actions, "saveDictionary:")
        save.setBezelStyle_(NSBezelStyleRounded)
        self._place(save, _ROW, width=150, gap=0)
        self._y += _ROW
        advanced = NSButton.buttonWithTitle_target_action_(
            "Open advanced settings file", self._actions, "openAdvanced:")
        advanced.setBezelStyle_(NSBezelStyleRounded)
        self._place(advanced, _ROW, x=_W - _PAD - 230, width=230)

    def _text_box(self, x: float, width: float) -> NSTextView:
        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(0, 0, 0, 0))
        scroll.setHasVerticalScroller_(True)
        scroll.setBorderType_(1)  # line border
        text = NSTextView.alloc().initWithFrame_(NSMakeRect(0, 0, width, 130))
        text.setRichText_(False)
        text.setFont_(NSFont.monospacedSystemFontOfSize_weight_(12, 0))
        text.setAutomaticQuoteSubstitutionEnabled_(False)
        text.setAutomaticSpellingCorrectionEnabled_(False)
        text.setAutomaticTextReplacementEnabled_(False)
        scroll.setDocumentView_(text)
        self._place(scroll, 130, x=x, width=width)
        return text

    def _checkboxes(self, section: str):
        for key, title, help_text in _CHECKS[section]:
            box = NSButton.checkboxWithTitle_target_action_(
                title, self._actions, "checkChanged:")
            box.setTag_(len(self._checks))
            self._checks.append((key, box))
            self._place(box, 18, gap=2 if help_text else 4)
            if help_text:
                self._note(help_text, x=_PAD + 20)

    # -- state ------------------------------------------------------------
    def refresh(self):
        cfg = self.app.cfg
        for key, box in self._checks:
            on = autostart.is_enabled() if key == "autostart" else bool(cfg[key])
            box.setState_(1 if on else 0)
        self._hotkey_popup.selectItemAtIndex_(
            self._hotkey_keys.index(cfg["hotkey"]))
        self._language_codes = [code for code, _ in MENU_LANGUAGES]
        if cfg["language"] not in self._language_codes:
            self._language_codes.append(cfg["language"])
        self._language_popup.removeAllItems()
        self._language_popup.addItemsWithTitles_(
            [language_name(c) for c in self._language_codes])
        self._language_popup.selectItemAtIndex_(
            self._language_codes.index(cfg["language"]))
        path = Path(cfg["dictionary_path"])
        self._dictionary.setString_(path.read_text() if path.exists() else "")
        self._corrections.setString_(format_corrections(cfg["corrections"]))
        threading.Thread(target=self._check_ollama, daemon=True).start()

    def _check_ollama(self):
        running = _ollama_running()
        text = ("Ollama is running: the AI features are available." if running
                else "Ollama is not running. Features marked \"Uses Ollama\" "
                     "need it (ollama.com).")
        AppHelper.callAfter(self._ollama_label.setStringValue_, text)

    def show(self):
        install_edit_menu()
        self.refresh()
        NSApp().activateIgnoringOtherApps_(True)
        self._window.makeKeyAndOrderFront_(None)

    # -- actions ----------------------------------------------------------
    def check_changed(self, sender):
        key, _ = self._checks[sender.tag()]
        self.app.set_option(key, bool(sender.state()))

    def hotkey_changed(self, sender):
        self.app.set_option("hotkey",
                            self._hotkey_keys[sender.indexOfSelectedItem()])

    def language_changed(self, sender):
        self.app.set_option("language",
                            self._language_codes[sender.indexOfSelectedItem()])

    def save_dictionary(self):
        path = Path(self.app.cfg["dictionary_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [line.strip() for line in str(self._dictionary.string()).splitlines()]
        path.write_text("\n".join(line for line in lines if line) + "\n")
        self.app.set_option(
            "corrections", parse_corrections(str(self._corrections.string())))
        self.app.notify("Dictionary and corrections saved.")

    def open_advanced(self):
        self.app.open_settings_file()
