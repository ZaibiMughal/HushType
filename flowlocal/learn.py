"""Learn from your edits: after a dictation is pasted, the field is checked
about once a second for up to 30 seconds. If you replace a pasted word with
a name or term that looks or sounds like it ("Versaul" -> "Vercel"), that
fix is learned: added to the dictionary and to the corrections.

Only swaps to a word that is not ordinary English are learned, so rewording
your own sentence ("great" -> "good") teaches nothing. The field text is
read in memory only and dropped when the watch ends.
"""
import difflib
import re
import threading
import time

from flowlocal.context import is_common, soundex

WATCH_SEC = 30
POLL_SEC = 1.0
_WORD = re.compile(r"[\w'.\-]+", re.UNICODE)


def _similar(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.5 \
        or (len(a) >= 3 and soundex(a) == soundex(b))


def _strip(word: str) -> str:
    return word.strip(".,;:!?\"'()")


def learned_pairs(pasted: str, prefix: str, suffix: str, value: str) -> list[tuple[str, str]]:
    """(wrong, right) word fixes made to the pasted text, given the field
    text before and after it at paste time and the field's value now."""
    if not value.startswith(prefix):
        return []
    region = value[len(prefix):]
    if suffix and region.endswith(suffix):
        region = region[:len(region) - len(suffix)]
    old = [_strip(w) for w in _WORD.findall(pasted)]
    new = [_strip(w) for w in _WORD.findall(region)][:len(old) + 5]
    pairs = []
    matcher = difflib.SequenceMatcher(None, [w.lower() for w in old],
                                      [w.lower() for w in new], autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op != "replace" or i2 - i1 != 1 or j2 - j1 != 1:
            continue
        wrong, right = old[i1], new[j1]
        if not wrong or not right or wrong.lower() == right.lower():
            continue
        if is_common(right) or len(right) < 3 or not _similar(wrong, right):
            continue
        pairs.append((wrong, right))
    return pairs


class EditWatch:
    """Watches one pasted dictation in its field on a background thread and
    calls on_learn(wrong, right) for each fix found when the watch ends."""

    def __init__(self, element, pasted: str, on_learn, read_value=None):
        self._element, self._pasted, self._on_learn = element, pasted, on_learn
        self._read = read_value or _read_value
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        """Finish early (a new recording started): learn from what was seen."""
        self._stop.set()

    def _run(self):
        time.sleep(0.5)  # let the paste land
        value = self._read(self._element)
        if value is None:
            return
        at = value.rfind(self._pasted)
        if at < 0:
            return
        prefix, suffix = value[:at], value[at + len(self._pasted):]
        last = value
        deadline = time.monotonic() + WATCH_SEC
        while not self._stop.wait(POLL_SEC) and time.monotonic() < deadline:
            now = self._read(self._element)
            if now is None or not now.startswith(prefix) or not now:
                break  # sent, cleared or moved on: keep the last version seen
            last = now
        for wrong, right in learned_pairs(self._pasted, prefix, suffix, last):
            self._on_learn(wrong, right)


def _read_value(element):
    try:
        import ApplicationServices as AX
        AX.AXUIElementSetMessagingTimeout(element, 0.5)
        err, value = AX.AXUIElementCopyAttributeValue(element, "AXValue", None)
        return value if err == 0 and isinstance(value, str) else None
    except Exception:
        return None
