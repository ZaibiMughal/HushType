"""Context awareness: spell names the way the screen spells them.

When recording starts, the focused window's title and the text of the focused
field (for example a terminal, a document or a chat box) are read through
Accessibility, and distinctive words are picked out: project names such as
HushType or flowlocal, CamelCase and snake_case identifiers, words with
digits, and names that are not ordinary English words.

Those terms are used twice:
1. as hints in Whisper's prompt, so it is more likely to hear them, and
2. after transcription, to fix near misses ("hush type" -> "HushType",
   "superbase" -> "Supabase").

The screen text stays in memory for one dictation only. It is never logged,
saved or sent anywhere. Reading it must not happen on the main thread.
"""

import difflib
import itertools
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_AX_TIMEOUT_SEC = 0.5
_AX_SUCCESS = 0
TAIL_CHARS = 4000  # the most recent text is the most relevant
MAX_TERMS = 25  # Whisper keeps only ~220 prompt tokens
_WORDS_FILE = Path("/usr/share/dict/words")

_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[_-][A-Za-z0-9]+)*")
_WORD = re.compile(r"[A-Za-z0-9']+")
# what may sit between two spoken words that belong to one term
_JOIN = re.compile(r"^[ \t-]*$")


@lru_cache(maxsize=1)
def _common_words() -> frozenset[str]:
    """Ordinary English words, from the word list every Mac ships with."""
    try:
        return frozenset(
            w.strip().lower() for w in _WORDS_FILE.read_text().splitlines()
        )
    except OSError:
        return frozenset()


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


_SUFFIXES = ("s", "es", "ed", "d", "ing", "er", "ers", "ly", "ies", "ied")


# everyday words newer than the system word list
_MODERN = frozenset(
    (
        "email emails inbox clipboard hotkey hotkeys website websites webpage "
        "homepage online offline app apps login logout signup username "
        "password passwords dashboard dashboards chatbot smartphone laptop "
        "upload uploads download downloads wifi emoji emojis blog blogs "
        "podcast podcasts timestamp checkbox dropdown toolbar sidebar popup "
        "screenshot screenshots desktop internet startup startups workflow "
        "workflows feedback onboarding livestream selfie"
    ).split()
)


def is_common(word: str) -> bool:
    """True for an English word, including plurals and other simple forms,
    which the word list leaves out."""
    common, w = _common_words(), word.lower()
    if w in common or w in _MODERN:
        return True
    for suffix in _SUFFIXES:
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            stem = w[: -len(suffix)]
            if (
                stem in common
                or stem + "e" in common
                or (suffix.startswith("i") and stem + "y" in common)
                or (len(stem) > 3 and stem[-1] == stem[-2] and stem[:-1] in common)
            ):
                return True
    return False


def _distinctive(token: str) -> bool:
    if len(_key(token)) < 4:
        return False
    if any(c.isdigit() for c in token):
        return any(c.isalpha() for c in token)
    if "_" in token or "-" in token:
        return not all(is_common(p) for p in re.split(r"[_-]", token) if p)
    if any(c.isupper() for c in token[1:]) and not token.isupper():
        return True  # CamelCase: HushType, GitHub, iPhone
    if token.isupper():
        return False  # acronyms (API, PR) are usually heard right
    return not is_common(token)


def extract_terms(text: str, limit: int = MAX_TERMS) -> list[str]:
    """Distinctive words in text, most recent first, without duplicates."""
    seen, terms = set(), []
    for token in reversed(_TOKEN.findall(text)):
        k = token.lower()
        if k in seen or not _distinctive(token):
            continue
        seen.add(k)
        terms.append(token)
        if len(terms) >= limit:
            break
    return terms


_SOUNDEX = {
    c: d
    for d, letters in enumerate(["aeiouyhw", "bfpv", "cgjkqsxz", "dt", "l", "mn", "r"])
    for c in letters
}


def soundex(word: str) -> str:
    """American Soundex: words that sound alike share a code (Vercel,
    Versaul and Versal are all V624)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return ""
    code, last = w[0].upper(), _SOUNDEX.get(w[0])
    for c in w[1:]:
        d = _SOUNDEX.get(c)
        if d and d != last:
            code += str(d)
        if c not in "hw":
            last = d
    return (code + "000")[:4]


def snap(text: str, terms: list[str]) -> str:
    """Replace near misses of known terms with the term's exact spelling.

    Conservative on purpose: a run of one to three spoken words is replaced
    only when it spells the term exactly once spaces, hyphens and case are
    ignored ("flow local" -> "flowlocal"), or when it is a single word that
    is not ordinary English and is nearly identical ("superbase" ->
    "Supabase") or sounds the same ("Versaul" -> "Vercel"). Ordinary words
    are never changed into something else.
    """
    targets = {}
    for term in terms:
        k = _key(term)
        if len(k) >= 4:
            targets.setdefault(k, term)
    if not targets or not text:
        return text
    words = list(_WORD.finditer(text))
    out, i, last = [], 0, 0
    while i < len(words):
        match = None
        for n in (3, 2, 1):
            run = words[i : i + n]
            if len(run) < n or any(
                not _JOIN.match(text[a.end() : b.start()])
                for a, b in itertools.pairwise(run)
            ):
                continue
            spoken = text[run[0].start() : run[-1].end()]
            k = _key(spoken)
            term = targets.get(k)
            if term is None and n == 1 and len(k) >= 5 and not is_common(spoken):
                close = difflib.get_close_matches(k, targets, n=1, cutoff=0.8)
                if close and abs(len(close[0]) - len(k)) <= 2:
                    term = targets[close[0]]
                else:  # sounds the same and is spelled similarly
                    code = soundex(k)
                    alike = [
                        t
                        for t in targets
                        if soundex(t) == code
                        and abs(len(t) - len(k)) <= 2
                        and difflib.SequenceMatcher(None, k, t).ratio() >= 0.6
                    ]
                    if len(alike) == 1:
                        term = targets[alike[0]]
            if (
                term is not None
                and n == 1
                and term.lower() == spoken.lower()
                and is_common(spoken)
            ):
                term = None  # an ordinary word: keep the speaker's casing
            if term is not None:
                match = (run, term)
                break
        if match:
            run, term = match
            out.append(text[last : run[0].start()])
            out.append(term)
            last = run[-1].end()
            i += len(run)
        else:
            i += 1
    out.append(text[last:])
    return "".join(out)


def _attr(element, name: str):
    import ApplicationServices as AX

    err, value = AX.AXUIElementCopyAttributeValue(element, name, None)
    return value if err == _AX_SUCCESS else None


@dataclass(frozen=True)
class Screen:
    terms: tuple[str, ...] = ()  # distinctive words near the cursor
    selection: str = ""  # selected text, only in an editable field


_PAGE_NODES = 800  # web pages: how many accessibility nodes to visit
_PAGE_BUDGET_SEC = 0.5  # and for how long, at most


def _page_text(window) -> str:
    """Visible text of a web page or web app (browsers, Electron apps), read
    from its accessibility tree within a small node and time budget."""
    import time

    deadline = time.monotonic() + _PAGE_BUDGET_SEC
    stack, seen, parts, area = [window], 0, [], None
    while stack and seen < _PAGE_NODES and time.monotonic() < deadline:
        node = stack.pop()
        seen += 1
        role = _attr(node, "AXRole")
        if area is None and role != "AXWebArea":
            stack.extend(reversed(_attr(node, "AXChildren") or []))
            continue
        if role == "AXWebArea" and area is None:
            area, stack, seen = node, [], 0  # only walk inside the page
        if role in ("AXStaticText", "AXHeading", "AXLink"):
            text = _attr(node, "AXValue") or _attr(node, "AXTitle")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
        stack.extend(reversed(_attr(node, "AXChildren") or []))
    return "\n".join(parts)[-TAIL_CHARS:]


def _read() -> tuple[str, str, str]:
    """(window title, focused field text, editable selection) of the
    frontmost app. Empty strings for anything unavailable."""
    import ApplicationServices as AX
    from AppKit import NSWorkspace

    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return "", "", ""
    ax_app = AX.AXUIElementCreateApplication(app.processIdentifier())
    AX.AXUIElementSetMessagingTimeout(ax_app, _AX_TIMEOUT_SEC)
    # Electron apps (Slack, Discord, VS Code) only expose their text to
    # Accessibility once asked; other apps ignore this attribute.
    AX.AXUIElementSetAttributeValue(ax_app, "AXManualAccessibility", True)
    title = ""
    window = _attr(ax_app, "AXFocusedWindow")
    if window is not None:
        AX.AXUIElementSetMessagingTimeout(window, _AX_TIMEOUT_SEC)
        title = str(_attr(window, "AXTitle") or "")
    field = selection = ""
    element = _attr(ax_app, "AXFocusedUIElement")
    if element is not None:
        AX.AXUIElementSetMessagingTimeout(element, _AX_TIMEOUT_SEC)
        value = _attr(element, "AXValue")
        if isinstance(value, str):
            field = value[-TAIL_CHARS:]
    if len(field) < 200 and window is not None:
        # a short chat box or search field: the page around it names things
        field = (_page_text(window) + "\n" + field)[-TAIL_CHARS:]
        # a selection counts only where it can be typed over (not in a
        # terminal's scrollback, for example)
        err, settable = AX.AXUIElementIsAttributeSettable(
            element, "AXSelectedText", None
        )
        if err == _AX_SUCCESS and settable:
            picked = _attr(element, "AXSelectedText")
            if isinstance(picked, str):
                selection = picked
    return title, field, selection


def capture(want_terms: bool = True) -> Screen:
    """What is on screen around the cursor, for one dictation."""
    try:
        title, field, selection = _read()
    except Exception:
        return Screen()
    # the title goes last so its words rank first: a window or tab title
    # names the project most reliably
    terms = tuple(extract_terms(field + "\n" + title)) if want_terms else ()
    return Screen(terms=terms, selection=selection)
