"""Small helpers every part of the app shares: the log, notifications, and
hopping onto the main thread (AppKit is not thread safe)."""

import faulthandler
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import rumps
from PyObjCTools import AppHelper


def log(message: str) -> None:
    """Timestamped pipeline step in ~/Library/Logs/HushType.log. Never logs
    dictated text, only sizes and timings."""
    print(
        f"[hushtype] {time.strftime('%Y-%m-%d %H:%M:%S')} {message}",
        file=sys.stderr,
        flush=True,
    )


@contextmanager
def watch(step: str, limit_sec: float) -> Iterator[None]:
    """If a step runs longer than limit_sec, write every thread's stack to the
    log so the next hang identifies itself."""

    def dump():
        log(f"STUCK: '{step}' still running after {limit_sec}s; thread stacks:")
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
        # the message is passed as an argument, never written into the script
        subprocess.Popen(
            [
                "/usr/bin/osascript",
                "-e",
                "on run argv",
                "-e",
                'display notification (item 1 of argv) with title "HushType"',
                "-e",
                "end run",
                message,
            ]
        )


def notify(message: str) -> None:
    """A macOS notification. Safe from any thread."""
    AppHelper.callAfter(_notify_now, message)


def on_main[T](fn: Callable[[], T]) -> T | None:
    """Run fn on the main thread and wait for its result (for AppKit UI)."""
    done, box = threading.Event(), {}

    def run():
        try:
            box["value"] = fn()
        except Exception:
            log(f"main thread call failed:\n{traceback.format_exc()}")
        finally:
            done.set()

    AppHelper.callAfter(run)
    done.wait()
    return box.get("value")


def play(sound: str) -> None:
    subprocess.Popen(["/usr/bin/afplay", sound])
