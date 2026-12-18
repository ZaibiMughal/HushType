"""Microphone capture in a helper process.

Stopping a PortAudio stream can deadlock inside CoreAudio (PortAudio's "is
running" listener on CoreAudio's IO thread waits for the audio unit's lock
while AudioOutputUnitStop holds it). Hang samples from the app showed this
three times, and after it the device lock stays held for the rest of the
process, so no new stream can open. CoreAudio's locks are per process, so the
microphone runs in a helper process: if it hangs, the app kills it and starts
a fresh one with a clean microphone.

The helper sends the recorded audio back *before* stopping the stream, so a
deadlock during the stop never loses the dictation.

Inside HushType.app the helper is started as `HushType-python --audio-helper
<fd>`, a fixed entry point that first checks the socket on fd was made by
HushType itself (scripts/hushtype_python.c). Run from source, it is
`python -m hushtype.recorder <fd> <stream factory>`.
"""

import contextlib
import importlib
import os
import socket
import subprocess
import sys
import threading
from multiprocessing.connection import Connection

import numpy as np

SAMPLE_RATE = 16000
START_TIMEOUT_SEC = 3.0  # includes a freshly spawned helper's startup
STOP_TIMEOUT_SEC = 2.0  # a healthy stop takes milliseconds
LEVEL_TIMEOUT_SEC = 0.05  # the bubble just keeps its last level if late
_LEVEL_WINDOW = SAMPLE_RATE // 10  # the last 0.1 s of audio
_FLOOR_DB, _CEIL_DB = -50.0, -15.0  # room noise .. loud speech


def _concat(frames: list[np.ndarray]) -> np.ndarray:
    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(frames)[:, 0].astype(np.float32)


def loudness(samples: np.ndarray) -> float:
    """How loud audio is, from 0 (silence) to 1 (loud speech), on a decibel
    scale so quiet talking still moves the bubble's bars."""
    if samples.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    if rms <= 0.0:
        return 0.0
    db = 20.0 * np.log10(rms)
    return float(min(1.0, max(0.0, (db - _FLOOR_DB) / (_CEIL_DB - _FLOOR_DB))))


def _load(path: str):
    module, _, name = path.partition(":")
    return getattr(importlib.import_module(module), name)


DEFAULT_STREAM = "sounddevice:InputStream"
_IN_APP = os.path.basename(sys.executable) == "HushType-python"


def helper_main(fd: int, stream_factory: str = DEFAULT_STREAM) -> None:
    """Entry point of the helper process: serve the app on socket fd."""
    _serve(Connection(fd), stream_factory)


def _helper_command(fd: int, stream_factory: str):
    """The command that starts a helper, and its environment (None: same)."""
    if _IN_APP:
        return [sys.executable, "--audio-helper", str(fd)], None
    # from source: the helper sees the same modules as this process
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    return [sys.executable, "-m", "hushtype.recorder", str(fd), stream_factory], env


# Messages are plain bytes, never pickled objects: a command ("start",
# "stop", "level"), and replies of a kind, a NUL byte and a payload (UTF-8 text, or
# raw float32 samples for "audio").
_MAX_COMMAND = 16


def _send(conn, kind: str, payload: bytes = b"") -> None:
    conn.send_bytes(kind.encode() + b"\0" + payload)


def _decode(message: bytes):
    kind, _, payload = message.partition(b"\0")
    kind = kind.decode("ascii", "replace")
    if kind == "audio":
        return kind, np.frombuffer(payload, dtype=np.float32).copy()
    return kind, payload.decode("utf-8", "replace")


def _serve(conn, stream_factory: str) -> None:
    """Helper process loop: "start" opens the mic, "stop" returns the audio."""
    factory = _load(stream_factory)
    stream, frames = None, []
    while True:
        try:
            cmd = conn.recv_bytes(_MAX_COMMAND).decode("ascii", "replace")
        except (EOFError, OSError):
            return  # the app is gone
        if cmd == "start":
            frames = []
            buf = frames
            try:
                stream = factory(
                    samplerate=SAMPLE_RATE,
                    channels=1,
                    dtype="float32",
                    callback=lambda indata, n, t, status, buf=buf: buf.append(
                        np.copy(indata)
                    ),
                )
                stream.start()
                _send(conn, "ok")
            except Exception as e:
                stream = None
                _send(conn, "error", f"{type(e).__name__}: {e}".encode())
        elif cmd == "stop":
            audio = _concat(list(frames)).tobytes()
            _send(conn, "audio", audio)  # before anything can hang
            frames = []
            if stream is not None:
                stream.stop()  # may deadlock in CoreAudio; the app then kills us
                stream.close()
                stream = None
            _send(conn, "stopped")
        elif cmd == "level":
            # The callback thread appends to frames; reading the last few
            # entries of a list while it grows is safe in CPython.
            recent = _concat(frames[-8:])[-_LEVEL_WINDOW:]
            _send(conn, "level", f"{loudness(recent):.3f}".encode())


class Recorder:
    """Same interface as before: start(), stop() -> audio. Not thread-safe;
    the app calls it from one worker thread."""

    def __init__(
        self,
        stream_factory: str = DEFAULT_STREAM,
        start_timeout: float = START_TIMEOUT_SEC,
        stop_timeout: float = STOP_TIMEOUT_SEC,
    ):
        self._factory = stream_factory
        self._start_timeout = start_timeout
        self._stop_timeout = stop_timeout
        self._proc = None
        self._conn = None
        self._recording = False
        # level() runs on the bubble's thread, start/stop on the app's
        # worker: one request on the socket at a time.
        self._lock = threading.Lock()
        self.last_stop_hung = False
        self.last_start_retried = False
        self._spawn()  # warm up now so the first recording starts instantly

    @property
    def helper_pid(self) -> int | None:
        return self._proc.pid if self._proc is not None else None

    def _spawn(self) -> None:
        ours, theirs = socket.socketpair()
        try:
            cmd, env = _helper_command(theirs.fileno(), self._factory)
            proc = subprocess.Popen(
                cmd, pass_fds=(theirs.fileno(),), env=env, stdin=subprocess.DEVNULL
            )
        except BaseException:
            ours.close()
            raise
        finally:
            theirs.close()
        self._proc, self._conn = proc, Connection(ours.detach())

    def _replace(self) -> None:
        self.close()
        self._spawn()

    def _reply(self, timeout: float, skip_levels: bool = True):
        if self._conn is None:
            return None
        try:
            while True:
                if not self._conn.poll(timeout):
                    return None
                reply = _decode(self._conn.recv_bytes())
                # a level answer that came back too late is out of date
                if not (skip_levels and reply[0] == "level"):
                    return reply
        except (EOFError, OSError):
            return None

    def _request(self, cmd: str, timeout: float, skip_levels: bool = True):
        """Reply to cmd, or None if the helper is hung or dead."""
        if self._conn is None:  # a restart failed; the next start retries it
            return None
        try:
            self._conn.send_bytes(cmd.encode())
        except (OSError, ValueError):
            return None
        return self._reply(timeout, skip_levels)

    def level(self) -> float:
        """Loudness of the last moment of the recording, 0 to 1. Never
        waits: 0 when not recording or while start/stop holds the socket."""
        if not self._recording or not self._lock.acquire(blocking=False):
            return 0.0
        try:
            if not self._recording:
                return 0.0
            reply = self._request("level", LEVEL_TIMEOUT_SEC, skip_levels=False)
            if reply and reply[0] == "level":
                try:
                    return float(reply[1])
                except ValueError:
                    return 0.0
            return 0.0
        finally:
            self._lock.release()

    def start(self) -> None:
        with self._lock:
            self._start()

    def _start(self) -> None:
        self.last_start_retried = False
        reply = None
        for _ in range(2):
            if self._proc is None or self._proc.poll() is not None:
                self._replace()
            reply = self._request("start", self._start_timeout)
            if reply and reply[0] == "ok":
                self._recording = True
                return
            # Hung, died, or failed to open the mic. PortAudio reads the device
            # list once per process, so after a headset is plugged or unplugged
            # only a fresh helper can see the current microphone.
            self.last_start_retried = True
            self._replace()
        if reply and reply[0] == "error":
            raise RuntimeError(reply[1])  # a fresh helper failed too: real mic error
        raise RuntimeError("the audio system is not responding; try again")

    def stop(self) -> np.ndarray:
        with self._lock:
            return self._stop()

    def _stop(self) -> np.ndarray:
        self.last_stop_hung = False
        if not self._recording:
            return _concat([])
        self._recording = False
        reply = self._request("stop", self._stop_timeout)
        audio = reply[1] if reply and reply[0] == "audio" else _concat([])
        ack = self._reply(self._stop_timeout) if reply else None
        if not (ack and ack[0] == "stopped"):
            self.last_stop_hung = True
            self._replace()
        return audio

    def close(self) -> None:
        if self._proc is not None:
            self._proc.kill()  # works even when deadlocked inside CoreAudio
            with contextlib.suppress(subprocess.TimeoutExpired):
                self._proc.wait(timeout=2)
        if self._conn is not None:
            self._conn.close()
        self._proc = self._conn = None


if __name__ == "__main__":
    helper_main(int(sys.argv[1]), sys.argv[2])
