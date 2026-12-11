"""Fake sd.InputStream stand-ins, imported by name inside the audio helper
process (which inherits sys.path, so this file is importable there)."""

import threading

import numpy as np


class OkStream:
    """Delivers two buffers (0.1 then 0.2) as soon as it starts."""

    def __init__(self, callback, **kwargs):
        self._callback = callback

    def start(self):
        for value in (0.1, 0.2):
            self._callback(np.full((160, 1), value, dtype=np.float32), 160, None, None)

    def stop(self):
        pass

    def close(self):
        pass


class HangOnStop(OkStream):
    """Like the real CoreAudio deadlock: stop() never returns."""

    def stop(self):
        threading.Event().wait()


class HangOnStart(OkStream):
    def start(self):
        threading.Event().wait()


class FailsInFirstHelper(OkStream):
    """Like an unplugged mic: the first helper's device list is stale, so
    opening fails there; a freshly spawned helper succeeds. Uses a marker
    file (path in FAKE_MARKER) to know whether it already failed once."""

    def __init__(self, callback, **kwargs):
        import os

        marker = os.environ["FAKE_MARKER"]
        if not os.path.exists(marker):
            open(marker, "w").close()
            raise OSError("Internal PortAudio error [PaErrorCode -9986]")
        super().__init__(callback, **kwargs)


class AlwaysFails(OkStream):
    def __init__(self, callback, **kwargs):
        raise OSError("no input device")
