"""Push-to-talk state machine with double-tap hands-free latch.

Pure logic, no pynput: feed press()/release()/cancel() with timestamps,
receive action strings to execute.

Behavior:
- Hold (>= TAP_MAX_SEC) then release: normal push-to-talk -> "stop_process".
- Quick tap: recording is discarded; two taps within DOUBLE_TAP_SEC latch
  hands-free recording that keeps running after release.
- While latched: next press stops -> release yields "stop_process".
- cancel() (Esc) anywhere while recording -> "stop_discard".
"""

TAP_MAX_SEC = 0.25
DOUBLE_TAP_SEC = 0.4

IDLE, HOLDING, LATCHED, LATCH_ENDING = "idle", "holding", "latched", "latch_ending"


class TapState:
    def __init__(self):
        self.state = IDLE
        self._press_t = 0.0
        self._last_tap_t = -10.0

    def press(self, t: float) -> str | None:
        if self.state == IDLE:
            self.state = HOLDING
            self._press_t = t
            return "start"
        if self.state == LATCHED:
            self.state = LATCH_ENDING
            return None
        return None

    def release(self, t: float) -> str | None:
        if self.state == HOLDING:
            held = t - self._press_t
            if held >= TAP_MAX_SEC:
                self.state = IDLE
                return "stop_process"
            # quick tap
            if t - self._last_tap_t <= DOUBLE_TAP_SEC:
                self._last_tap_t = -10.0
                self.state = LATCHED
                return None  # keep recording, hands-free
            self._last_tap_t = t
            self.state = IDLE
            return "stop_discard"
        if self.state == LATCH_ENDING:
            self.state = IDLE
            return "stop_process"
        return None

    def cancel(self) -> str | None:
        if self.state in (HOLDING, LATCHED, LATCH_ENDING):
            self.state = IDLE
            return "stop_discard"
        return None
