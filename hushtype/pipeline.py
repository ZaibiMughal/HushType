"""The dictation pipeline: from recorded audio to text at the cursor.

Each recording runs through `PipelineMixin._process_inner` on the job worker,
one at a time, in this order: guards, Whisper, the voice dictionary command,
self corrections, cleanup, corrections, on-screen spelling, then routing
(Command Mode, saved recordings, notes, formatting, or a normal paste).

`PipelineMixin` is part of `HushTypeApp`, which provides `cfg`, `transcriber`,
the `cleanup_item` and `polish_item` menu states, the target of the current
job (`_target_app`, `_target_focus`, `_screen`), and the UI methods `_status`,
`_overlay_hide` and `_show_result`.
"""

import contextlib
import threading
import time
import traceback
from pathlib import Path

from hushtype import (
    chooser,
    context,
    edits,
    focus,
    guards,
    history,
    learn,
    notes,
    snippets,
    stats,
    style,
    vocab,
)
from hushtype import hotkey as hotkeys
from hushtype.classify import classify
from hushtype.cleanup import apply_corrections, clean, parse_corrections
from hushtype.commands import extract_command
from hushtype.config import HISTORY_PATH, SNIPPETS_DIR, STATS_PATH, save_config
from hushtype.formatter import FormatError, extract_format_target, format_text
from hushtype.frontapp import TONE_PROMPTS, frontmost_app
from hushtype.paster import get_clipboard, paste_text, press_enter, set_clipboard
from hushtype.polish import polish
from hushtype.recorder import SAMPLE_RATE
from hushtype.runtime import log, notify, on_main, watch

COPIED_NOTICE = "Copied. Press ⌘V to paste"
# a copy replaced an earlier copied dictation that the menu still lists
REPLACED_NOTICE = "Copied. The one before is in the menu bar"
RECENT_COPIES = 5  # dictations listed under Copy a recent dictation
PROCESS_HANG_SEC = 90  # stack dump if one dictation takes longer than this
SCREEN_WAIT_SEC = 1.0  # how long processing waits for the on-screen context


class Target:
    """Where one dictation goes, captured when its recording starts. The
    on-screen context is read on a side thread so recording starts at once."""

    def __init__(self, want_terms: bool):
        self.app = frontmost_app()
        self.focus = focus.snapshot()
        self._screen = context.Screen()
        self._ready = threading.Event()

        def read():
            try:
                self._screen = context.capture(want_terms)
            finally:
                self._ready.set()

        threading.Thread(target=read, daemon=True).start()

    def screen(self) -> context.Screen:
        self._ready.wait(SCREEN_WAIT_SEC)
        return self._screen


class PipelineMixin:
    def _save_history(self, text, duration):
        # kept only as long as Home lists it (Settings, "Dictations on Home")
        history.append(text, duration, HISTORY_PATH, history.keep_days(self.cfg))

    def _process(self, audio):
        with watch("transcribe and paste", PROCESS_HANG_SEC):
            self._process_inner(audio)

    def _process_inner(self, audio):
        text, saved, notice = "", False, None
        duration = 0.0
        try:
            duration = audio.shape[0] / SAMPLE_RATE
            if duration < self.cfg["min_duration_sec"]:
                return
            if guards.is_silent(audio):
                # never drop a recording without saying so
                log(
                    f"dropped {duration:.1f}s recording: no sound from the "
                    f"microphone (rms {guards.rms(audio):.5f})"
                )
                if duration >= 1.0:
                    notify(
                        "No sound from the microphone. Check the input "
                        "device and level in System Settings, Sound."
                    )
                return
            started = time.monotonic()
            screen = getattr(self, "_screen", None) or context.Screen()
            text = self.transcriber.transcribe(guards.boost(audio), hints=screen.terms)
            retried = getattr(self.transcriber, "retried", False)
            log(
                f"transcribed {len(text)} chars in "
                f"{time.monotonic() - started:.1f}s "
                f"({len(screen.terms)} screen hints"
                f"{', prompt echoed so ran again without it' if retried else ''})"
            )
            if not text or guards.is_hallucination(text, audio):
                log(
                    f"dropped a {len(text)}-char transcript as a likely "
                    f"hallucination (rms {guards.rms(audio):.5f})"
                )
                text = ""
                return
            # "add Vercel to the dictionary, spelled V E R C E L": an action.
            # Checked on the raw transcript: cleanup would merge letters.
            added = vocab.extract_add_word(text)
            if added is not None:
                text, saved = "", True
                notice = self._add_to_dictionary(*added)
                return
            if self.cfg["self_corrections"] and edits.has_self_correction(text):
                # before cleanup, which removes "I mean"
                self._status("Fixing…")
                text = edits.fix_self_corrections(
                    text, self.cfg["format_model"], self.cfg["format_timeout_sec"]
                )
            if self.cleanup_item.state:
                text = clean(text)
            text = apply_corrections(text, self.cfg["corrections"])
            text = context.snap(
                text,
                list(screen.terms)
                + guards.dictionary_terms(self.cfg["dictionary_path"]),
            )
            if (
                self.cfg["command_mode"]
                and screen.selection.strip()
                and edits.is_edit_instruction(text)
            ):
                saved = True  # an instruction, not text to keep
                notice = self._edit_selection(screen.selection, text)
                return
            # "paste saved <description>": a search, not content to keep
            query = notes.extract_note(text, self.cfg["recall_phrases"])
            if query is not None:
                text, saved = "", True
                notice = self._recall(query)
                return
            keep = snippets.extract_save(
                text, self.cfg["save_phrases"], self.cfg["save_as_phrases"]
            )
            if keep is not None:
                text = keep[0]
                notice = self._save_snippet(text, keep[1], audio, duration)
                saved = True
                return
            note = notes.extract_note(text, self.cfg["notes_phrases"])
            if note is not None:
                saved = True  # the note path stores it (cloud or history)
                self._save_note(note, text, duration)
                return
            text, target = extract_format_target(text, self.cfg["format_profiles"])
            if target is not None:
                saved = True  # the format path copies and stores it
                self._format_to_clipboard(text, target, duration)
                return
            text, action = extract_command(text, self.cfg["submit_phrases"])
            category = style.category_for(
                getattr(self, "_target_app", "") or "",
                getattr(self._target_focus, "window", None) or "",
                self.cfg["app_categories"],
            )
            chosen = self.cfg["styles"].get(category, "formal")
            if self.polish_item.state and text:
                self._status("Polishing…")
                tone = TONE_PROMPTS.get(style.polish_tone(category, chosen))
                text = polish(
                    text,
                    self.cfg["polish_model"],
                    self.cfg["polish_timeout_sec"],
                    tone=tone,
                )
            text = style.apply(text, chosen, context.is_common)
            if not text and action is None:
                return
            moved = focus.changed(self._target_focus, focus.snapshot())
            if text:
                # save before pasting: a failed or misplaced paste never loses it
                self._save_history(text, duration)
                saved = True
                # stats are nice to have, never worth a failed paste
                with contextlib.suppress(OSError):
                    stats.record(STATS_PATH, text, duration)
                if moved:
                    # never guess where to paste; keep it on the clipboard
                    notice = self._copy(text)
                    log("focus changed during dictation: copied, not pasted")
                    return
                paste_text(text, self.cfg["clipboard_restore_delay_sec"])
                log("pasted")
                self._watch_edits(text)
            if action == "enter" and not moved:  # never submit somewhere else
                time.sleep(0.25)  # let the paste land before submitting
                press_enter()
        except Exception as e:
            log(f"pipeline failed:\n{traceback.format_exc()}")
            if text:
                if not saved:
                    self._save_history(text, duration)
                notice = self._copy(text)
            else:
                notify(f"Transcription failed: {e}")
        finally:
            self._busy = False
            self._show_result(notice)
            try:  # the menu is a convenience; it never blocks a result
                self._refresh_recent()
            except Exception:
                log(f"could not refresh recent dictations:\n{traceback.format_exc()}")

    def _copy(self, text: str) -> str:
        """Put text HushType did not paste on the clipboard, and return the
        notice. It says the one before is in the menu only when this copy
        replaces an earlier copy still on the clipboard that Copy a recent
        dictation really lists."""
        replaced = False
        with contextlib.suppress(Exception):  # the copy itself must happen
            before = get_clipboard()
            replaced = (
                before is not None
                and before != text
                and before == getattr(self, "_last_copied", None)
                and any(
                    e["text"] == before
                    for e in history.recent(HISTORY_PATH, RECENT_COPIES)
                )
            )
        set_clipboard(text)
        self._last_copied = text
        return REPLACED_NOTICE if replaced else COPIED_NOTICE

    # -- learning from edits ------------------------------------------------
    def _watch_edits(self, pasted: str) -> None:
        element = getattr(self._target_focus, "element", None)
        if not self.cfg["learn_from_edits"] or element is None:
            return
        old = getattr(self, "_edit_watch", None)
        if old is not None:
            old.stop()
        self._edit_watch = learn.EditWatch(
            element, pasted, self._learned_from_edit, keystrokes=hotkeys.keystroke_count
        )

    def _learned_from_edit(self, wrong: str, right: str) -> None:
        if not context.is_common(wrong):
            # a misheard non-word: safe to rewrite everywhere from now on
            corrections = dict(self.cfg["corrections"])
            corrections[wrong.lower()] = right
            self.cfg["corrections"] = corrections
            save_config(self.cfg)
        # a real word ("versal") is never rewritten globally; the dictionary
        # only makes Whisper expect the name
        vocab.add_word(Path(self.cfg["dictionary_path"]), right)
        log("learned a word from an edit")
        notify(f'Learned "{right}" from your edit.')

    # -- Command Mode --------------------------------------------------------
    def _edit_selection(self, selection: str, instruction: str) -> str | None:
        """Rewrite the selected text as spoken and paste it over itself."""
        self._status("Editing selection…")
        try:
            edited = edits.apply_edit(
                selection,
                instruction,
                self.cfg["format_model"],
                self.cfg["format_timeout_sec"],
            )
        except edits.EditError as e:
            log(f"command mode failed: {e}")
            return "Command Mode needs Ollama running"
        log(f"edited a {len(selection)}-char selection into {len(edited)} chars")
        self._save_history(f"[edit] {edited}", 0.0)
        if focus.changed(self._target_focus, focus.snapshot()):
            return self._copy(edited)
        paste_text(edited, self.cfg["clipboard_restore_delay_sec"])
        return "Edited"

    # -- saved recordings ----------------------------------------------------
    def _save_snippet(self, text: str, name: str | None, audio, duration: float) -> str:
        if self.polish_item.state:
            self._status("Polishing…")
            text = polish(
                text, self.cfg["polish_model"], self.cfg["polish_timeout_sec"]
            )
        self._status("Saving…")
        title, keywords = snippets.describe(
            text, self.cfg["classify_model"], self.cfg["format_timeout_sec"]
        )
        if name:
            title = name[:1].upper() + name[1:]
        snippets.save(SNIPPETS_DIR, text, audio, title, keywords)
        self._save_history(f"[saved] {text}", duration)
        log(f"saved a recording ({len(text)} chars)")
        # index it now so the first search later is instant
        threading.Thread(target=self._index_snippets, daemon=True).start()
        return f"Saved: {title}"

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return snippets.embed(
            texts, self.cfg["embed_model"], self.cfg["embed_timeout_sec"]
        )

    def _index_snippets(self):
        try:
            return snippets.ensure_vectors(
                SNIPPETS_DIR,
                snippets.load_all(SNIPPETS_DIR),
                self._embed,
                self.cfg["embed_model"],
            )
        except Exception as e:
            log(f"search by meaning unavailable ({e}); using keywords only")
            return None

    def _recall(self, query: str) -> str | None:
        items = snippets.load_all(SNIPPETS_DIR)
        if not items:
            return "No saved recordings yet"
        if not query:
            return 'Say what to find after "paste saved"'
        self._status("Searching saved recordings…")
        vectors = self._index_snippets()
        query_vec = None
        if vectors is not None:
            try:
                query_vec = self._embed([snippets.query_text(query)])[0]
            except Exception as e:
                log(f"could not embed the search ({e}); using keywords only")
        ranked = snippets.rank(query, items, vectors, query_vec)
        log(
            "search top scores: " + ", ".join(f"{score:.2f}" for score, _ in ranked[:3])
        )
        pick = snippets.choose(ranked)
        asked = False
        if pick is None:
            options = snippets.candidates(ranked)
            if not options:
                return "No saved recording matches that"
            self._overlay_hide()
            index = on_main(
                lambda: chooser.ask(
                    "Which saved recording?",
                    [
                        f"{s.title}  ({s.created[:10]})\n{snippets.preview(s.text)}"
                        for s in options
                    ],
                )
            )
            pid = self._target_focus.pid if self._target_focus else None
            if pid:
                on_main(lambda: chooser.reactivate(pid))
                time.sleep(0.3)  # let the app take focus before pasting
            if index is None:
                return None
            pick, asked = options[index], True
        if not asked and focus.changed(self._target_focus, focus.snapshot()):
            self._copy(pick.text)
            return f'Copied "{pick.title}". Press ⌘V to paste'
        paste_text(pick.text, self.cfg["clipboard_restore_delay_sec"])
        log("pasted a saved recording")
        return f"Pasted: {pick.title}"

    # -- notes -------------------------------------------------------------
    def _save_note(self, note: str, raw_text: str, duration: float):
        if not note:
            notify("Empty note ignored.")
            return
        if self.polish_item.state:
            self._status("Polishing…")
            note = polish(
                note, self.cfg["polish_model"], self.cfg["polish_timeout_sec"]
            )
        self._status("Tagging…")
        tags = classify(
            note, self.cfg["classify_model"], self.cfg["classify_timeout_sec"]
        )
        self._save_history(f"[NOTE] {note}", duration)
        notify(f"Note saved · {tags['category']} · {tags['emotion']}")

    def _format_to_clipboard(self, text: str, target: str, duration: float):
        self._status(f"Formatting for {target}…")
        prompt = self.cfg["format_profiles"][target]["prompt"].replace(
            "{name}", self.cfg["signature_name"] or "[Your name]"
        )
        try:
            formatted = format_text(
                text, prompt, self.cfg["format_model"], self.cfg["format_timeout_sec"]
            )
            self._copy(formatted)
            notify(f"Formatted for {target} and copied. Paste where you need it.")
        except FormatError:
            self._copy(text)
            notify("Ollama is not running, so the text was copied as you said it.")
            formatted = text
        self._save_history(f"[{target}] {formatted}", duration)

    def _add_to_dictionary(self, word: str, heard: str | None) -> str:
        """Voice command: add a word, and learn how Whisper misheard it."""
        added = vocab.add_word(Path(self.cfg["dictionary_path"]), word)
        if heard:
            corrections = dict(self.cfg["corrections"])
            corrections[heard.lower()] = word
            self.cfg["corrections"] = corrections
            save_config(self.cfg)
        log(
            f"dictionary word {'added' if added else 'already present'}"
            f"{', with a correction' if heard else ''}"
        )
        return (
            f'Added "{word}" to your dictionary'
            if added
            else f'"{word}" is already in your dictionary'
        )

    def learn_correction(self, wrong: str, right: str) -> str | None:
        """Save a correction (and a new name to the dictionary) and return the
        last dictation with it applied."""
        wrong, right = " ".join(wrong.split()), " ".join(right.split())
        corrections = dict(self.cfg["corrections"])
        corrections.update(parse_corrections(f"{wrong} = {right}"))
        self.cfg["corrections"] = corrections
        save_config(self.cfg)
        if not all(context.is_common(w.strip(".,'")) for w in right.split()):
            # a name or term: Whisper should also expect to hear it
            vocab.add_word(Path(self.cfg["dictionary_path"]), right)
        log("learned a correction")
        last = history.last_text(HISTORY_PATH)
        return apply_corrections(last, corrections) if last else None
