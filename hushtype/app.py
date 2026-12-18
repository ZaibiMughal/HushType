"""HushType's orchestrator: a menu bar app that records while the hotkey is
held and hands each recording to the dictation pipeline.

The parts live in their own modules: `pipeline.py` (audio to pasted text),
`menu.py` (the menu bar and the window's actions) and `runtime.py` (log,
notifications, main thread helpers). This file owns startup, the hotkey,
recording, the job queue, and the menu bar icon and overlay.

Threading: the event tap calls back on the main thread and must never block,
so hotkey actions run in order on one worker, and recordings are processed
in order on another. Every UI change hops to the main thread.
"""

import contextlib
import queue
import sys
import threading
import time
import traceback
from pathlib import Path

import rumps
from PyObjCTools import AppHelper

from hushtype import context, focus, permissions, recordings, stats
from hushtype import hotkey as hotkeys
from hushtype.config import HISTORY_PATH, RECORDINGS_DIR, STATS_PATH, load_config
from hushtype.hotkey import HotkeyListener
from hushtype.menu import MenuMixin
from hushtype.overlay import Overlay
from hushtype.pipeline import PipelineMixin, Target
from hushtype.recorder import SAMPLE_RATE, Recorder
from hushtype.runtime import log, notify, play, watch
from hushtype.transcriber import Transcriber

RES = Path(__file__).resolve().parent / "resources"
ICON_IDLE = str(RES / "mic.png")
ICON_REC = str(RES / "mic_rec.png")
ICON_BUSY = str(RES / "mic_busy.png")
ICON_WARN = str(RES / "mic_warn.png")
SOUND_START = "/System/Library/Sounds/Pop.aiff"
SOUND_STOP = "/System/Library/Sounds/Bottle.aiff"
NOTICE_SEC = 4
LEVEL_EVERY_SEC = 0.05  # how often the recording bubble's bars update
ACTION_HANG_SEC = 10  # stack dump if one hotkey action takes longer than this


class HushTypeApp(MenuMixin, PipelineMixin, rumps.App):
    def __init__(self):
        super().__init__(
            "HushType",
            icon=ICON_BUSY,
            template=True,
            quit_button=rumps.MenuItem("Quit"),
        )
        self.cfg = load_config()
        self._build_menu()
        self.recorder = Recorder()
        self.transcriber = Transcriber(
            self._active_model(), self.cfg["language"], self.cfg["dictionary_path"]
        )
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
        AppHelper.callAfter(
            lambda: setattr(self, "icon", path) or setattr(self, "template", template)
        )

    def _overlay_show(self, text: str, busy: bool = False) -> None:
        self._overlay_gen += 1
        if not self.cfg["show_overlay"]:
            return

        def go():
            if self.overlay is None:
                self.overlay = Overlay()
            self.overlay.show(text, busy=busy)

        AppHelper.callAfter(go)

    def _overlay_recording(self) -> None:
        """The recording bubble, with bars fed by the live microphone level."""
        self._overlay_gen += 1
        if not self.cfg["show_overlay"]:
            return

        def go():
            if self.overlay is None:
                self.overlay = Overlay()
            self.overlay.show_recording()

        AppHelper.callAfter(go)
        self._level_gen = getattr(self, "_level_gen", 0) + 1
        threading.Thread(
            target=self._level_loop, args=(self._level_gen,), daemon=True
        ).start()

    def _level_loop(self, gen: int) -> None:
        """Feeds the bubble's bars while this recording lasts. The recorder
        never waits here, so start and stop are not slowed down."""
        while self._recording and self._level_gen == gen:
            level = self.recorder.level()
            overlay = self.overlay
            if overlay is not None:
                AppHelper.callAfter(overlay.set_level, level)
            time.sleep(LEVEL_EVERY_SEC)

    def _status(self, text: str) -> None:
        """Progress text, unless a newer recording is using the overlay."""
        if not getattr(self, "_recording", False):
            self._overlay_show(text, busy=True)

    def _overlay_hide(self) -> None:
        self._overlay_gen += 1
        if self.overlay is not None:
            AppHelper.callAfter(self.overlay.hide)

    def _overlay_notice(self, text: str) -> None:
        """Show text for a few seconds, unless something newer replaces it."""
        if not self.cfg["show_overlay"]:
            notify(text)
            return
        self._overlay_show(text)
        gen = self._overlay_gen

        def hide_if_current():
            if self._overlay_gen == gen:
                self._overlay_hide()

        timer = threading.Timer(NOTICE_SEC, hide_if_current)
        timer.daemon = True
        timer.start()

    def _show_result(self, notice: str | None) -> None:
        """A dictation finished: show its notice and go back to idle."""
        if getattr(self, "_recording", False):
            # a newer recording owns the overlay and icon
            if notice:
                notify(notice)
            return
        if notice:
            self._overlay_notice(notice)
        else:
            self._overlay_hide()
        self._set_icon(ICON_IDLE)

    # -- startup -----------------------------------------------------------
    def _warmup(self):
        with contextlib.suppress(OSError):  # stats are optional
            stats.seed_from_history(STATS_PATH, HISTORY_PATH)
        print(
            f"[hushtype] permissions as seen by app: {permissions.status()}",
            file=sys.stderr,
            flush=True,
        )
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
            print(
                f"[hushtype] hotkey tap healthy: {self.hotkey.is_healthy()}",
                file=sys.stderr,
                flush=True,
            )
            self._tap_watchdog = rumps.Timer(self._check_tap, 2)
            self._tap_watchdog.start()
            key = hotkeys.LABELS[self.cfg["hotkey"]]
            notify(f"Ready. Hold {key} and speak. Double-tap for hands-free.")
        except Exception as e:  # model download/load failure
            self._set_icon(ICON_WARN)
            notify(f"Model load failed: {e}")

    # -- hotkey actions ----------------------------------------------------
    def _on_hotkey_action(self, action: str):
        # Called inside the event tap callback on the main thread: never block.
        self._actions.put(action)

    def _action_loop(self):
        while True:
            action = self._actions.get()
            try:
                with watch(f"hotkey {action}", ACTION_HANG_SEC):
                    if action == "start":
                        self._start_recording()
                    elif action == "stop_process":
                        self._stop_recording(process=True)
                    elif action == "stop_discard":
                        self._stop_recording(process=False)
                    elif action == "retry":
                        self._retry_recording()
            except Exception:
                log(f"hotkey {action} failed:\n{traceback.format_exc()}")

    def _start_recording(self):
        if not self._model_ready or not self.enabled_item.state:
            return
        try:
            self.recorder.start()
        except Exception as e:
            log(f"microphone failed to start: {e}")
            self._set_icon(ICON_WARN)
            notify(f"Microphone error: {e}")
            return
        self._recording = True
        if self.recorder.last_start_retried:
            log("audio helper failed or hung (device change?); restarted it")
        log("recording started")
        watch = getattr(self, "_edit_watch", None)
        if watch is not None:
            watch.stop()  # a new dictation: learn from what was seen so far
        self._next_target = Target(bool(self.cfg["context_awareness"]))
        self._set_icon(ICON_REC)
        self._overlay_recording()
        if self.cfg["sound_cues"]:
            play(SOUND_START)

    def _stop_recording(self, process: bool):
        if not self._recording:
            return
        self._recording = False
        audio = self.recorder.stop()
        if self.recorder.last_stop_hung:
            log(
                "audio stop deadlocked in CoreAudio; audio kept, audio helper restarted"
            )
        log(
            f"recording stopped ({audio.shape[0] / SAMPLE_RATE:.1f}s, "
            f"{'process' if process else 'discard'})"
        )
        if not process:
            if self._busy:
                self._overlay_show("Transcribing…", busy=True)
                self._set_icon(ICON_BUSY)
            else:
                self._overlay_hide()
                self._set_icon(ICON_IDLE)
            return
        if self.cfg["sound_cues"]:
            play(SOUND_STOP)
        try:
            recordings.save(audio, RECORDINGS_DIR)  # kept for "transcribe again"
        except Exception:
            log(f"could not save recording:\n{traceback.format_exc()}")
        self._begin_processing(audio, self._next_target)

    def _begin_processing(self, audio, target: Target):
        self._set_icon(ICON_BUSY)
        self._overlay_show("Transcribing…", busy=True)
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
                self._overlay_show("Transcribing…", busy=True)
            self._process(audio)

    def _retry_recording(self):
        """Runs on the action worker, so it never overlaps a recording."""
        if self._recording or not self._model_ready:
            notify("Finish the current recording first.")
            return
        path = recordings.latest(RECORDINGS_DIR)
        if path is None:
            notify("No saved recording yet.")
            return
        log(f"transcribing saved recording again: {path.name}")
        # paste where the cursor is now
        target = Target(bool(self.cfg["context_awareness"]))
        self._begin_processing(recordings.load(path), target)

    def _check_tap(self, _):
        """Self-heal the hotkey: macOS kills event taps on permission changes,
        and Secure Input (password fields) hides key releases from the tap."""
        if not self._model_ready:
            return
        if not self.hotkey.is_healthy():
            try:
                self.hotkey.restart()
                log("hotkey tap re-created")
                notify("Hotkey re-armed after a permission change.")
            except Exception as e:  # permission fully revoked; the board shows it
                log(f"hotkey re-arm failed: {type(e).__name__}")
        self.hotkey.resync()


def main() -> None:
    from AppKit import NSApplication

    # Accessory policy: menu-bar only. Never a Dock icon (or Python rocket),
    # even if bundle association fails.
    NSApplication.sharedApplication().setActivationPolicy_(1)
    HushTypeApp().run()
