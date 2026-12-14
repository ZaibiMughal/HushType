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
"""

import importlib
import multiprocessing

import numpy as np

SAMPLE_RATE = 16000
START_TIMEOUT_SEC = 3.0  # includes a freshly spawned helper's startup
STOP_TIMEOUT_SEC = 2.0  # a healthy stop takes milliseconds


def _concat(frames: list[np.ndarray]) -> np.ndarray:
    if not frames:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(frames)[:, 0].astype(np.float32)


def _load(path: str):
    module, _, name = path.partition(":")
    return getattr(importlib.import_module(module), name)


def _serve(conn, stream_factory: str) -> None:
    """Helper process loop: "start" opens the mic, "stop" returns the audio."""
    factory = _load(stream_factory)
    stream, frames = None, []
    while True:
        try:
            cmd = conn.recv()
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
                conn.send(("ok", None))
            except Exception as e:
                stream = None
                conn.send(("error", f"{type(e).__name__}: {e}"))
        elif cmd == "stop":
            conn.send(("audio", _concat(list(frames))))  # before anything can hang
            frames = []
            if stream is not None:
                stream.stop()  # may deadlock in CoreAudio; the app then kills us
                stream.close()
                stream = None
            conn.send(("stopped", None))


class Recorder:
    """Same interface as before: start(), stop() -> audio. Not thread-safe;
    the app calls it from one worker thread."""

    def __init__(
        self,
        stream_factory: str = "sounddevice:InputStream",
        start_timeout: float = START_TIMEOUT_SEC,
        stop_timeout: float = STOP_TIMEOUT_SEC,
    ):
        self._factory = stream_factory
        self._start_timeout = start_timeout
        self._stop_timeout = stop_timeout
        self._ctx = multiprocessing.get_context("spawn")
        self._proc = None
        self._conn = None
        self._recording = False
        self.last_stop_hung = False
        self.last_start_retried = False
        self._spawn()  # warm up now so the first recording starts instantly

    @property
    def helper_pid(self) -> int | None:
        return self._proc.pid if self._proc is not None else None

    def _spawn(self) -> None:
        parent, child = self._ctx.Pipe()
        proc = self._ctx.Process(
            target=_serve,
            args=(child, self._factory),
            name="hushtype-audio",
            daemon=True,
        )
        proc.start()
        child.close()
        self._proc, self._conn = proc, parent

    def _replace(self) -> None:
        self.close()
        self._spawn()

    def _reply(self, timeout: float):
        if self._conn is None:
            return None
        try:
            return self._conn.recv() if self._conn.poll(timeout) else None
        except (EOFError, OSError):
            return None

    def _request(self, cmd: str, timeout: float):
        """Reply to cmd, or None if the helper is hung or dead."""
        if self._conn is None:  # a restart failed; the next start retries it
            return None
        try:
            self._conn.send(cmd)
        except (OSError, ValueError):
            return None
        return self._reply(timeout)

    def start(self) -> None:
        self.last_start_retried = False
        reply = None
        for _ in range(2):
            if self._proc is None or not self._proc.is_alive():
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
            self._proc.join(timeout=2)
        if self._conn is not None:
            self._conn.close()
        self._proc = self._conn = None
