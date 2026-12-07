import faulthandler
import queue
import subprocess
import sys
import time
import threading
import traceback
from contextlib import contextmanager
from pathlib import Path

import rumps
from PyObjCTools import AppHelper

from flowlocal import (autostart, chooser, context, dictsync, edits, focus,
                       guards, history, learn, notes, permissions, recordings,
                       secrets, snippets, stats, style, sync, vocab)
from flowlocal.classify import classify
from flowlocal.board import PermissionBoard
from flowlocal.cleanup import apply_corrections, clean, parse_corrections
from flowlocal.commands import extract_command
from flowlocal.formatter import FormatError, extract_format_target, format_text
from flowlocal.frontapp import TONE_PROMPTS, frontmost_app
from flowlocal.config import CONFIG_DIR, load_config, save_config
from flowlocal import hotkey as hotkeys
from flowlocal.hotkey import HotkeyListener
from flowlocal.overlay import Overlay
from flowlocal.paster import paste_text, press_enter, set_clipboard
from flowlocal.polish import polish
from flowlocal.recorder import SAMPLE_RATE, Recorder
from flowlocal.transcriber import (MENU_LANGUAGES, Transcriber, is_supported,
                                   language_name)

RES = Path(__file__).resolve().parent / "resources"
ICON_IDLE = str(RES / "mic.png")
ICON_REC = str(RES / "mic_rec.png")
ICON_BUSY = str(RES / "mic_busy.png")
ICON_WARN = str(RES / "mic_warn.png")
SOUND_START = "/System/Library/Sounds/Pop.aiff"
SOUND_STOP = "/System/Library/Sounds/Bottle.aiff"
HISTORY_PATH = CONFIG_DIR / "history.jsonl"
RECORDINGS_DIR = CONFIG_DIR / "recordings"
SNIPPETS_DIR = CONFIG_DIR / "snippets"
STATS_PATH = CONFIG_DIR / "stats.json"
COPIED_NOTICE = "Copied. Press ⌘V to paste"
NOTICE_SEC = 4
HANG_DUMP_SEC = {"action": 10, "process": 90}  # stack dump if a step exceeds this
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


def _log(message: str) -> None:
    """Timestamped pipeline step in ~/Library/Logs/HushType.log. Never logs
    dictated text, only sizes and timings."""
    print(f"[hushtype] {time.strftime('%Y-%m-%d %H:%M:%S')} {message}",
          file=sys.stderr, flush=True)


@contextmanager
def _watch(step: str, limit_sec: float):
    """If a step runs longer than limit_sec, write every thread's stack to the
    log so the next hang identifies itself."""
    def dump():
        _log(f"STUCK: '{step}' still running after {limit_sec}s; thread stacks:")
        faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
    timer = threading.Timer(limit_sec, dump)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()


def _notify_now(message: str) -> None:
    try:
        rumps.notification("HushType", "", message)  # uses the app's own icon
    except Exception:
        subprocess.Popen(["osascript", "-e",
                          f'display notification "{message}" with title "HushType"'])


def _notify(message: str) -> None:
    # AppKit is not thread-safe; callers include background threads
    AppHelper.callAfter(_notify_now, message)


def _on_main(fn):
    """Run fn on the main thread and wait for its result (for AppKit UI)."""
    done, box = threading.Event(), {}
    def run():
        try:
            box["value"] = fn()
        except Exception:
            _log(f"main thread call failed:\n{traceback.format_exc()}")
        finally:
            done.set()
    AppHelper.callAfter(run)
    done.wait()
    return box.get("value")


def _play(sound: str) -> None:
    subprocess.Popen(["afplay", sound])


class FlowLocalApp(rumps.App):
    def __init__(self):
        super().__init__("HushType", icon=ICON_BUSY, template=True,
                         quit_button=rumps.MenuItem("Quit"))
        self.cfg = load_config()
        self.enabled_item = rumps.MenuItem("Enabled", callback=self._toggle_enabled)
        self.enabled_item.state = True
        self.fast_item = rumps.MenuItem("Fast mode (smaller model)",
                                        callback=self._toggle_fast)
        self.fast_item.state = bool(self.cfg["fast_mode"])
        self.translate_item = rumps.MenuItem("Translate to English",
                                             callback=self._toggle_translate)
        self.translate_item.state = bool(self.cfg["translate"])
        self.polish_item = rumps.MenuItem("AI polish (Ollama)",
                                          callback=self._toggle_polish)
        self.polish_item.state = bool(self.cfg["polish"])
        self.cleanup_item = rumps.MenuItem("Cleanup filler words",
                                           callback=self._toggle_cleanup)
        self.cleanup_item.state = bool(self.cfg["cleanup"])
        self.autostart_item = rumps.MenuItem("Start at login",
                                             callback=self._toggle_autostart)
        self.autostart_item.state = autostart.is_enabled()
        self.sync_item = rumps.MenuItem("Cloud sync", callback=self._toggle_sync)
        self.sync_item.state = bool(self.cfg["sync_enabled"])
        self.main_window = None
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
            rumps.MenuItem("Copy last dictation", callback=self._copy_last),
            rumps.MenuItem("Fix a word in the last dictation…",
                           callback=self._fix_word),
            rumps.MenuItem("Transcribe last recording again",
                           callback=self._retry_last),
            rumps.MenuItem("Open history", callback=self._open_history),
            rumps.MenuItem("Open saved recordings",
                           callback=self._open_snippets),
            rumps.MenuItem("Permissions…", callback=self._show_board),
            rumps.MenuItem("Getting started", callback=self._show_start),
            rumps.MenuItem("Edit settings file", callback=self._open_settings),
            self.sync_item,
            rumps.MenuItem("Open dashboard", callback=self._open_dashboard),
            self.autostart_item,
            None,
        ]
        self.creds = secrets.load_secrets()
        self.sync_worker: sync.SyncWorker | None = None
        if self.creds and self.cfg["sync_enabled"]:
            self.sync_worker = sync.SyncWorker(self.creds["supabase_url"],
                                               self.creds["service_key"])
            self.sync_worker.start()
        self.board: PermissionBoard | None = None
        self.recorder = Recorder()
        self.transcriber = Transcriber(self._active_model(), self.cfg["language"],
                                       self.cfg["dictionary_path"])
        self._reconfigure_transcriber()  # applies translate task if saved on
        self.hotkey = HotkeyListener(self.cfg["hotkey"], self._on_hotkey_action)
        self.overlay: Overlay | None = None
        self._overlay_gen = 0  # bumps on every show/hide; stale hide timers skip
        self._busy = False
        self._recording = False
        self._model_ready = False
        self._target_focus: focus.Focus | None = None
        self._screen = context.Screen()
        self._next_target: Target | None = None
        # Recordings are transcribed one at a time, in order, on their own
        # worker, so a new recording can start while the last is processed.
        self._jobs: queue.Queue = queue.Queue()
        threading.Thread(target=self._job_loop, daemon=True).start()
        # Hotkey actions run on one worker thread, in order. The event tap
        # callback runs on the main thread, and audio start/stop can block
        # (CoreAudio device changes); blocking there froze the whole app.
        self._actions: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._action_loop, daemon=True).start()
        threading.Thread(target=self._warmup, daemon=True).start()

    # -- helpers (UI mutations hop to the main thread) ---------------------
    def _active_model(self) -> str:
        if self.cfg["translate"]:
            return self.cfg["translate_model"]  # turbo can't translate
        return self.cfg["fast_model"] if self.cfg["fast_mode"] else self.cfg["model"]

    def _active_task(self) -> str | None:
        return "translate" if self.cfg["translate"] else None

    def _reconfigure_transcriber(self) -> None:
        self.transcriber.configure(self._active_model(), self._active_task())

    def _set_icon(self, path: str) -> None:
        template = path != ICON_REC  # red dot keeps its color
        AppHelper.callAfter(lambda: setattr(self, "icon", path) or
                            setattr(self, "template", template))

    def _overlay_show(self, text: str) -> None:
        self._overlay_gen += 1
        if not self.cfg["show_overlay"]:
            return
        def go():
            if self.overlay is None:
                self.overlay = Overlay()
            self.overlay.show(text)
        AppHelper.callAfter(go)

    def _status(self, text: str) -> None:
        """Progress text, unless a newer recording is using the overlay."""
        if not getattr(self, "_recording", False):
            self._overlay_show(text)

    def _overlay_hide(self) -> None:
        self._overlay_gen += 1
        if self.overlay is not None:
            AppHelper.callAfter(self.overlay.hide)

    def _overlay_notice(self, text: str) -> None:
        """Show text for a few seconds, unless something newer replaces it."""
        if not self.cfg["show_overlay"]:
            _notify(text)
            return
        self._overlay_show(text)
        gen = self._overlay_gen
        def hide_if_current():
            if self._overlay_gen == gen:
                self._overlay_hide()
        timer = threading.Timer(NOTICE_SEC, hide_if_current)
        timer.daemon = True
        timer.start()

    # -- startup -----------------------------------------------------------
    def _warmup(self):
        import sys
        try:
            stats.seed_from_history(STATS_PATH, HISTORY_PATH)
        except OSError:
            pass
        print(f"[hushtype] permissions as seen by app: {permissions.status()}",
              file=sys.stderr, flush=True)
        if not self.cfg.get("onboarded"):
            # first launch: the Getting started page walks through permissions
            AppHelper.callAfter(self.open_window, "start")
        elif not permissions.all_granted():
            permissions.request_microphone()
            if not permissions.input_monitoring_granted():
                permissions.request_input_monitoring()
            AppHelper.callAfter(self._open_board)
        try:
            self.transcriber.warmup()
            self._model_ready = True
            self._set_icon(ICON_IDLE)
            self.hotkey.start()
            print(f"[hushtype] hotkey tap healthy: {self.hotkey.is_healthy()}",
                  file=sys.stderr, flush=True)
            self._tap_watchdog = rumps.Timer(self._check_tap, 2)
            self._tap_watchdog.start()
            self._dict_sync()  # initial dictionary pull
            self._dict_timer = rumps.Timer(self._dict_sync, 300)
            self._dict_timer.start()
            key = hotkeys.LABELS[self.cfg["hotkey"]]
            _notify(f"Ready. Hold {key} and speak. Double-tap for hands-free.")
        except Exception as e:  # model download/load failure
            self._set_icon(ICON_WARN)
            _notify(f"Model load failed: {e}")

    # -- hotkey actions ----------------------------------------------------
    def _on_hotkey_action(self, action: str):
        # Called inside the event tap callback on the main thread: never block.
        self._actions.put(action)

    def _action_loop(self):
        while True:
            action = self._actions.get()
            try:
                with _watch(f"hotkey {action}", HANG_DUMP_SEC["action"]):
                    if action == "start":
                        self._start_recording()
                    elif action == "stop_process":
                        self._stop_recording(process=True)
                    elif action == "stop_discard":
                        self._stop_recording(process=False)
                    elif action == "retry":
                        self._retry_recording()
            except Exception:
                _log(f"hotkey {action} failed:\n{traceback.format_exc()}")

    def _start_recording(self):
        if not self._model_ready or not self.enabled_item.state:
            return
        try:
            self.recorder.start()
        except Exception as e:
            _log(f"microphone failed to start: {e}")
            self._set_icon(ICON_WARN)
            _notify(f"Microphone error: {e}")
            return
        self._recording = True
        if self.recorder.last_start_retried:
            _log("audio helper failed or hung (device change?); restarted it")
        _log("recording started")
        watch = getattr(self, "_edit_watch", None)
        if watch is not None:
            watch.stop()  # a new dictation: learn from what was seen so far
        self._next_target = Target(bool(self.cfg["context_awareness"]))
        self._set_icon(ICON_REC)
        self._overlay_show("●  Recording · Esc to cancel")
        if self.cfg["sound_cues"]:
            _play(SOUND_START)

    def _stop_recording(self, process: bool):
        if not self._recording:
            return
        self._recording = False
        audio = self.recorder.stop()
        if self.recorder.last_stop_hung:
            _log("audio stop deadlocked in CoreAudio; audio kept, "
                 "audio helper restarted")
        _log(f"recording stopped ({audio.shape[0] / SAMPLE_RATE:.1f}s, "
             f"{'process' if process else 'discard'})")
        if not process:
            if self._busy:
                self._overlay_show("Transcribing…")
                self._set_icon(ICON_BUSY)
            else:
                self._overlay_hide()
                self._set_icon(ICON_IDLE)
            return
        if self.cfg["sound_cues"]:
            _play(SOUND_STOP)
        try:
            recordings.save(audio, RECORDINGS_DIR)  # kept for "transcribe again"
        except Exception:
            _log(f"could not save recording:\n{traceback.format_exc()}")
        self._begin_processing(audio, self._next_target)

    def _begin_processing(self, audio, target: Target):
        self._set_icon(ICON_BUSY)
        self._overlay_show("Transcribing…")
        self._busy = True
        self._jobs.put((audio, target))

    def _job_loop(self):
        while True:
            audio, target = self._jobs.get()
            self._busy = True
            self._target_app = target.app if target else ""
            self._target_focus = target.focus if target else None
            self._screen = target.screen() if target else context.Screen()
            if self._recording:
                self._set_icon(ICON_REC)
            else:
                self._set_icon(ICON_BUSY)
                self._overlay_show("Transcribing…")
            self._process(audio)

    def _retry_recording(self):
        """Runs on the action worker, so it never overlaps a recording."""
        if self._recording or not self._model_ready:
            _notify("Finish the current recording first.")
            return
        path = recordings.latest(RECORDINGS_DIR)
        if path is None:
            _notify("No saved recording yet.")
            return
        _log(f"transcribing saved recording again: {path.name}")
        # paste where the cursor is now
        target = Target(bool(self.cfg["context_awareness"]))
        self._begin_processing(recordings.load(path), target)

    # -- pipeline ----------------------------------------------------------
    def _process(self, audio):
        with _watch("transcribe and paste", HANG_DUMP_SEC["process"]):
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
                _log(f"dropped {duration:.1f}s recording: no sound from the "
                     f"microphone (rms {guards.rms(audio):.5f})")
                if duration >= 1.0:
                    _notify("No sound from the microphone. Check the input "
                            "device and level in System Settings, Sound.")
                return
            started = time.monotonic()
            screen = getattr(self, "_screen", None) or context.Screen()
            text = self.transcriber.transcribe(guards.boost(audio),
                                               hints=screen.terms)
            _log(f"transcribed {len(text)} chars in "
                 f"{time.monotonic() - started:.1f}s "
                 f"({len(screen.terms)} screen hints)")
            if not text or guards.is_hallucination(text, audio):
                _log(f"dropped a {len(text)}-char transcript as a likely "
                     f"hallucination (rms {guards.rms(audio):.5f})")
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
                    text, self.cfg["format_model"], self.cfg["format_timeout_sec"])
            if self.cleanup_item.state:
                text = clean(text)
            text = apply_corrections(text, self.cfg["corrections"])
            text = context.snap(text, list(screen.terms) + guards.dictionary_terms(
                self.cfg["dictionary_path"]))
            if self.cfg["command_mode"] and screen.selection.strip() \
                    and edits.is_edit_instruction(text):
                saved = True  # an instruction, not text to keep
                notice = self._edit_selection(screen.selection, text)
                return
            # "paste saved <description>": a search, not content to keep
            query = notes.extract_note(text, self.cfg["recall_phrases"])
            if query is not None:
                text, saved = "", True
                notice = self._recall(query)
                return
            keep = snippets.extract_save(text, self.cfg["save_phrases"],
                                         self.cfg["save_as_phrases"])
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
                self.cfg["app_categories"])
            chosen = self.cfg["styles"].get(category, "formal")
            if self.polish_item.state and text:
                self._status("Polishing…")
                tone = TONE_PROMPTS.get(style.polish_tone(category, chosen))
                text = polish(text, self.cfg["polish_model"],
                              self.cfg["polish_timeout_sec"], tone=tone)
            text = style.apply(text, chosen, context.is_common)
            if not text and action is None:
                return
            moved = focus.changed(self._target_focus, focus.snapshot())
            if text:
                # save before pasting: a failed or misplaced paste never loses it
                history.append(text, duration, HISTORY_PATH)
                saved = True
                try:
                    stats.record(STATS_PATH, text, duration)
                except OSError:
                    pass  # stats are nice to have, never worth a failed paste
                if self._sync_on():
                    mode = ("translate" if self.cfg["translate"]
                            else "fast" if self.cfg["fast_mode"] else "accurate")
                    sync.enqueue("dictations", {
                        "text": text, "duration_sec": round(duration, 2),
                        "source_app": getattr(self, "_target_app", "")[:120],
                        "mode": mode, "polished": bool(self.polish_item.state),
                    })
                if moved:
                    # never guess where to paste; keep it on the clipboard
                    set_clipboard(text)
                    notice = COPIED_NOTICE
                    _log("focus changed during dictation: copied, not pasted")
                    return
                paste_text(text, self.cfg["clipboard_restore_delay_sec"])
                _log("pasted")
                self._watch_edits(text)
            if action == "enter" and not moved:  # never submit somewhere else
                time.sleep(0.25)  # let the paste land before submitting
                press_enter()
        except Exception as e:
            _log(f"pipeline failed:\n{traceback.format_exc()}")
            if text:
                if not saved:
                    history.append(text, duration, HISTORY_PATH)
                set_clipboard(text)
                notice = COPIED_NOTICE
            else:
                _notify(f"Transcription failed: {e}")
        finally:
            self._busy = False
            if getattr(self, "_recording", False):
                # a newer recording owns the overlay and icon
                if notice:
                    _notify(notice)
            else:
                if notice:
                    self._overlay_notice(notice)
                else:
                    self._overlay_hide()
                self._set_icon(ICON_IDLE)

    # -- learning from edits ------------------------------------------------
    def _watch_edits(self, pasted: str) -> None:
        element = getattr(self._target_focus, "element", None)
        if not self.cfg["learn_from_edits"] or element is None:
            return
        old = getattr(self, "_edit_watch", None)
        if old is not None:
            old.stop()
        self._edit_watch = learn.EditWatch(element, pasted, self._learned_from_edit,
                                           keystrokes=hotkeys.keystroke_count)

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
        _log("learned a word from an edit")
        _notify(f"Learned \"{right}\" from your edit.")

    # -- Command Mode --------------------------------------------------------
    def _edit_selection(self, selection: str, instruction: str) -> str | None:
        """Rewrite the selected text as spoken and paste it over itself."""
        self._status("Editing selection…")
        try:
            edited = edits.apply_edit(selection, instruction,
                                      self.cfg["format_model"],
                                      self.cfg["format_timeout_sec"])
        except edits.EditError as e:
            _log(f"command mode failed: {e}")
            return "Command Mode needs Ollama running"
        _log(f"edited a {len(selection)}-char selection into {len(edited)} chars")
        history.append(f"[edit] {edited}", 0.0, HISTORY_PATH)
        if focus.changed(self._target_focus, focus.snapshot()):
            set_clipboard(edited)
            return COPIED_NOTICE
        paste_text(edited, self.cfg["clipboard_restore_delay_sec"])
        return "Edited"

    # -- saved recordings ----------------------------------------------------
    def _save_snippet(self, text: str, name: str | None, audio,
                      duration: float) -> str:
        if self.polish_item.state:
            self._status("Polishing…")
            text = polish(text, self.cfg["polish_model"],
                          self.cfg["polish_timeout_sec"])
        self._status("Saving…")
        title, keywords = snippets.describe(text, self.cfg["classify_model"],
                                            self.cfg["format_timeout_sec"])
        if name:
            title = name[:1].upper() + name[1:]
        item = snippets.save(SNIPPETS_DIR, text, audio, title, keywords)
        history.append(f"[saved] {text}", duration, HISTORY_PATH)
        _log(f"saved a recording ({len(text)} chars)")
        # index it now so the first search later is instant
        threading.Thread(target=self._index_snippets, daemon=True).start()
        return f"Saved: {title}"

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return snippets.embed(texts, self.cfg["embed_model"],
                              self.cfg["embed_timeout_sec"])

    def _index_snippets(self):
        try:
            return snippets.ensure_vectors(SNIPPETS_DIR,
                                           snippets.load_all(SNIPPETS_DIR),
                                           self._embed, self.cfg["embed_model"])
        except Exception as e:
            _log(f"search by meaning unavailable ({e}); using keywords only")
            return None

    def _recall(self, query: str) -> str | None:
        items = snippets.load_all(SNIPPETS_DIR)
        if not items:
            return "No saved recordings yet"
        if not query:
            return "Say what to find after \"paste saved\""
        self._status("Searching saved recordings…")
        vectors = self._index_snippets()
        query_vec = None
        if vectors is not None:
            try:
                query_vec = self._embed([snippets.query_text(query)])[0]
            except Exception as e:
                _log(f"could not embed the search ({e}); using keywords only")
        ranked = snippets.rank(query, items, vectors, query_vec)
        _log("search top scores: " + ", ".join(
            f"{score:.2f}" for score, _ in ranked[:3]))
        pick = snippets.choose(ranked)
        asked = False
        if pick is None:
            options = snippets.candidates(ranked)
            if not options:
                return "No saved recording matches that"
            self._overlay_hide()
            index = _on_main(lambda: chooser.ask(
                "Which saved recording?",
                [f"{s.title}  ({s.created[:10]})\n{snippets.preview(s.text)}"
                 for s in options]))
            pid = self._target_focus.pid if self._target_focus else None
            if pid:
                _on_main(lambda: chooser.reactivate(pid))
                time.sleep(0.3)  # let the app take focus before pasting
            if index is None:
                return None
            pick, asked = options[index], True
        if not asked and focus.changed(self._target_focus, focus.snapshot()):
            set_clipboard(pick.text)
            return f"Copied \"{pick.title}\". Press ⌘V to paste"
        paste_text(pick.text, self.cfg["clipboard_restore_delay_sec"])
        _log("pasted a saved recording")
        return f"Pasted: {pick.title}"

    # -- notes -------------------------------------------------------------
    def _sync_on(self) -> bool:
        return bool(self.creds and self.sync_item.state)

    def _save_note(self, note: str, raw_text: str, duration: float):
        if not note:
            _notify("Empty note ignored.")
            return
        if self.polish_item.state:
            self._status("Polishing…")
            note = polish(note, self.cfg["polish_model"],
                          self.cfg["polish_timeout_sec"])
        self._status("Tagging…")
        tags = classify(note, self.cfg["classify_model"],
                        self.cfg["classify_timeout_sec"])
        if self._sync_on():
            sync.enqueue("notes", {
                "text": note, "raw_text": raw_text,
                "emotion": tags["emotion"], "category": tags["category"],
                "duration_sec": round(duration, 2),
                "source_app": getattr(self, "_target_app", "")[:120],
            })
            self._flush_soon()
            _notify(f"Note saved · {tags['category']} · {tags['emotion']}")
        else:
            history.append(f"[NOTE] {note}", duration,
                           HISTORY_PATH)
            _notify("Note kept locally (cloud sync off or secrets missing).")

    def _flush_soon(self):
        """Fire-and-forget flush so notes reach Supabase within seconds."""
        threading.Thread(
            target=lambda: sync.flush(self.creds["supabase_url"],
                                      self.creds["service_key"]),
            daemon=True).start()

    def _format_to_clipboard(self, text: str, target: str, duration: float):
        from flowlocal.paster import set_clipboard
        self._status(f"Formatting for {target}…")
        prompt = self.cfg["format_profiles"][target]["prompt"].replace(
            "{name}", self.cfg["signature_name"] or "[Your name]")
        try:
            formatted = format_text(text, prompt, self.cfg["format_model"],
                                    self.cfg["format_timeout_sec"])
            set_clipboard(formatted)
            _notify(f"Formatted for {target} — copied. Paste where you need it.")
        except FormatError:
            set_clipboard(text)
            _notify("Ollama unavailable — raw text copied instead.")
            formatted = text
        history.append(f"[{target}] {formatted}", duration,
                       HISTORY_PATH)
        if self._sync_on():
            sync.enqueue("dictations", {
                "text": formatted, "duration_sec": round(duration, 2),
                "source_app": f"format:{target}",
                "mode": "accurate", "polished": True,
            })

    # -- dictionary sync ---------------------------------------------------
    def _dict_sync(self, _=None):
        # rumps.Timer fires on the main loop; never do network there
        threading.Thread(target=self._dict_sync_now, daemon=True).start()

    def _dict_sync_now(self):
        if not self._sync_on():
            return
        try:
            dictsync.sync_dictionary(
                self.creds["supabase_url"], self.creds["service_key"],
                Path(self.cfg["dictionary_path"]),
                CONFIG_DIR / "dictionary.snapshot")
        except Exception:
            pass  # offline or transient; next timer tick retries

    # -- menu callbacks ----------------------------------------------------
    def _toggle_sync(self, item):
        item.state = not item.state
        self.cfg["sync_enabled"] = bool(item.state)
        save_config(self.cfg)
        if item.state and not self.creds:
            path = secrets.write_template()
            _notify(f"Add your Supabase keys to {path} and relaunch.")
            subprocess.Popen(["open", "-t", str(path)])

    def _open_dashboard(self, _):
        url = self.cfg.get("dashboard_url") or ""
        if url:
            subprocess.Popen(["open", url])
        else:
            _notify("Set dashboard_url in ~/.flowlocal/config.json first.")

    def _toggle_enabled(self, item):
        item.state = not item.state

    def _toggle_fast(self, item):
        item.state = not item.state
        self.cfg["fast_mode"] = bool(item.state)
        save_config(self.cfg)
        self._reconfigure_transcriber()
        _notify("Fast mode on: quicker, best for English."
                if item.state else
                "Accurate mode: best for other languages and names.")

    def _toggle_translate(self, item):
        item.state = not item.state
        self.cfg["translate"] = bool(item.state)
        save_config(self.cfg)
        self._reconfigure_transcriber()
        _notify("Translate mode: speak any language, English gets pasted."
                if item.state else "Translate off: text pastes in the language you speak.")

    # -- language and hotkey -------------------------------------------------
    def _language_menu(self) -> rumps.MenuItem:
        self._language_parent = rumps.MenuItem("Language")
        self._language_items: dict[str, rumps.MenuItem] = {}
        for code, label in MENU_LANGUAGES:
            self._add_language_item(code, label)
        if self.cfg["language"] not in self._language_items:
            self._add_language_item(self.cfg["language"],
                                    language_name(self.cfg["language"]))
        self._language_parent.add(rumps.separator)
        self._language_parent.add(rumps.MenuItem(
            "Other language…", callback=self._ask_language))
        return self._language_parent

    def _add_language_item(self, code: str, label: str) -> None:
        item = rumps.MenuItem(label,
                              callback=lambda _, c=code: self._set_language(c))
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
        _notify(f"Language: {language_name(code)}")

    def _ask_language(self, _):
        reply = rumps.Window(
            "Type a Whisper language code, for example it (Italian), ko "
            "(Korean), nl (Dutch), fa (Persian) or ta (Tamil).",
            "Other language", default_text="", ok="Use", cancel="Cancel",
            dimensions=(220, 24)).run()
        code = reply.text.strip().lower()
        if not reply.clicked or not code:
            return
        if not is_supported(code):
            _notify(f"Whisper does not know the language code \"{code}\".")
            return
        if code not in self._language_items:
            self._add_language_item(code, language_name(code))
        self._set_language(code)

    def _hotkey_menu(self) -> rumps.MenuItem:
        parent = rumps.MenuItem("Hotkey")
        self._hotkey_items: dict[str, rumps.MenuItem] = {}
        for key, label in hotkeys.LABELS.items():
            item = rumps.MenuItem(label,
                                  callback=lambda _, k=key: self._set_hotkey(k))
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
        _notify(f"Hotkey: hold {hotkeys.LABELS[key]} to dictate.")

    def _open_settings(self, _):
        self.open_settings_file()

    def open_settings_file(self):
        save_config(self.cfg)  # make sure the file exists with every option
        subprocess.Popen(["open", "-t", str(CONFIG_DIR / "config.json")])

    # -- the HushType window ------------------------------------------------
    def open_window(self, page: str = "home"):
        """Main thread only."""
        from flowlocal.window import MainWindow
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
        from flowlocal.window import build_state
        return build_state(self.cfg, HISTORY_PATH, STATS_PATH)

    def save_dictionary(self, words: list[str]) -> None:
        path = Path(self.cfg["dictionary_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        words = [" ".join(w.split()) for w in words if w.strip()]
        path.write_text("".join(w + "\n" for w in words))

    def copy_text(self, text: str) -> None:
        set_clipboard(text)

    def open_url(self, url: str) -> None:
        subprocess.Popen(["open", url])

    def notify(self, message: str) -> None:
        _notify(message)

    def set_option(self, key: str, value) -> None:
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
        self.cfg[key] = value
        save_config(self.cfg)
        item = {"fast_mode": self.fast_item, "translate": self.translate_item,
                "polish": self.polish_item, "cleanup": self.cleanup_item}.get(key)
        if item is not None:
            item.state = value
        if key in ("fast_mode", "translate"):
            self._reconfigure_transcriber()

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

    def _check_tap(self, _):
        """Self-heal the hotkey: macOS kills event taps on permission changes,
        and Secure Input (password fields) hides key releases from the tap."""
        if not self._model_ready:
            return
        if not self.hotkey.is_healthy():
            try:
                self.hotkey.restart()
                _log("hotkey tap re-created")
                _notify("Hotkey re-armed after a permission change.")
            except Exception:
                pass  # permission fully revoked; the board will surface it
        self.hotkey.resync()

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
        subprocess.Popen(["open", "-t", str(path)])

    def _retry_last(self, _):
        self._actions.put("retry")

    def _copy_last(self, _):
        text = history.last_text(HISTORY_PATH)
        if not text:
            _notify("No dictation in history yet.")
            return
        set_clipboard(text)
        self._overlay_notice(COPIED_NOTICE)

    def _fix_word(self, _):
        """Teach a correction from the last dictation: it is applied to every
        dictation from now on."""
        last = history.last_text(HISTORY_PATH) or ""
        shown = last if len(last) <= 300 else last[:300] + "…"
        wrong = rumps.Window(
            f"Last dictation:\n\n{shown}\n\nWhich word or words came out wrong? "
            "Type them exactly as they appear.",
            "Fix a word", default_text="", ok="Next", cancel="Cancel",
            dimensions=(320, 24)).run()
        if not wrong.clicked or not wrong.text.strip():
            return
        right = rumps.Window(
            f"What did you mean instead of \"{wrong.text.strip()}\"?",
            "Fix a word", default_text="", ok="Save", cancel="Cancel",
            dimensions=(320, 24)).run()
        if not right.clicked or not right.text.strip():
            return
        fixed = self.learn_correction(wrong.text, right.text)
        if fixed and fixed != last:
            set_clipboard(fixed)
            _notify("Learned. The fixed last dictation is on your clipboard.")
        else:
            _notify(f"Learned: \"{wrong.text.strip()}\" will become "
                    f"\"{right.text.strip()}\".")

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
        _log("learned a correction")
        last = history.last_text(HISTORY_PATH)
        return apply_corrections(last, corrections) if last else None

    def _add_to_dictionary(self, word: str, heard: str | None) -> str:
        """Voice command: add a word, and learn how Whisper misheard it."""
        added = vocab.add_word(Path(self.cfg["dictionary_path"]), word)
        if heard:
            corrections = dict(self.cfg["corrections"])
            corrections[heard.lower()] = word
            self.cfg["corrections"] = corrections
            save_config(self.cfg)
        _log(f"dictionary word {'added' if added else 'already present'}"
             f"{', with a correction' if heard else ''}")
        return (f"Added \"{word}\" to your dictionary" if added
                else f"\"{word}\" is already in your dictionary")

    def _open_snippets(self, _):
        SNIPPETS_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["open", str(SNIPPETS_DIR)])

    def _open_history(self, _):
        path = HISTORY_PATH
        path.touch(exist_ok=True)
        subprocess.Popen(["open", "-t", str(path)])


def main():
    from AppKit import NSApplication
    # Accessory policy: menu-bar only. Never a Dock icon (or Python rocket),
    # even if bundle association fails.
    NSApplication.sharedApplication().setActivationPolicy_(1)
    FlowLocalApp().run()
