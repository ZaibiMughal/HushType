"""Saved recordings: end a dictation with "save this" (or "save as <name>") to
keep it instead of pasting it, then later say "paste saved <description>" to
find it by meaning and paste it.

Each recording is a folder under
~/Library/Application Support/HushType/snippets/ holding snippet.md
(a small header with title, date and keywords, then the text) and audio.wav.
The files are the source of truth; index.json only caches search vectors and
rebuilds itself when snippets are added, edited or deleted.
"""

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from hushtype import polish as _p  # reuse the Ollama HTTP helper
from hushtype.recordings import write_wav

EMBED_URL = "http://localhost:11434/api/embed"
MAX_NAME_WORDS = 6
_TRAIL = " .!?,;:،۔"

# Scores are 0..1. Paste without asking only when the best match is good and
# clearly ahead of the next one; otherwise show the chooser.
CONFIDENT_SCORE = 0.45
CONFIDENT_MARGIN = 0.12
SHOW_SCORE = 0.1

_STOPWORDS = set(
    (
        "a an and are about as at be but by for from had has have i in is it "
        "its me my of on or our so that the their them there these they this "
        "those to was we were what when which who with you your thing things "
        "stuff one ones something saved recording message note"
    ).split()
)


@dataclass(frozen=True)
class Snippet:
    folder: Path
    title: str
    keywords: list[str]
    created: str
    text: str


# -- recognising the spoken commands ------------------------------------------


def _boundary_before(low: str, idx: int) -> bool:
    """True if position idx starts a new sentence or clause."""
    before = low[:idx].rstrip()
    return before.endswith((".", "!", "?", ",", ";", ":", "۔", "،"))


def extract_save(
    text: str, save_phrases: list[str], save_as_phrases: list[str]
) -> tuple[str, str | None] | None:
    """Return (body, name or None) if the dictation ends with a save command.

    The command must start a new sentence or clause ("... 500 a month. Save as
    pricing reply."), so ordinary sentences like "we should save as much as we
    can" are never captured.
    """
    stripped = text.strip().rstrip(_TRAIL)
    low = stripped.lower()
    for phrase in save_as_phrases:
        p = phrase.lower().strip()
        idx = low.rfind(p + " ")
        if idx > 0 and _boundary_before(low, idx):
            name = stripped[idx + len(p) :].strip(_TRAIL)
            body = text.strip()[:idx].rstrip(" ,;:،")
            if name and len(name.split()) <= MAX_NAME_WORDS and body:
                return body, name
    for phrase in save_phrases:
        p = phrase.lower().strip()
        idx = len(low) - len(p)
        if idx > 0 and low.endswith(p) and _boundary_before(low, idx):
            body = text.strip()[:idx].rstrip(" ,;:،")
            if body:
                return body, None
    return None


# -- storage ---------------------------------------------------------------------


def _slug(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:50].rstrip("-") or "recording"


def save(
    root: Path,
    text: str,
    audio: np.ndarray,
    title: str,
    keywords: list[str],
    now: datetime | None = None,
) -> Snippet:
    now = (now or datetime.now()).replace(microsecond=0)
    base = f"{now:%Y-%m-%d_%H%M%S}-{_slug(title)}"
    folder, n = root / base, 2
    while folder.exists():
        folder, n = root / f"{base}-{n}", n + 1
    folder.mkdir(parents=True)
    header = (
        f"---\ntitle: {title}\ncreated: {now.isoformat()}\n"
        f"keywords: {', '.join(keywords)}\n---\n\n"
    )
    (folder / "snippet.md").write_text(header + text.strip() + "\n")
    write_wav(folder / "audio.wav", audio)
    return Snippet(folder, title, list(keywords), now.isoformat(), text.strip())


def _parse(folder: Path) -> Snippet | None:
    path = folder / "snippet.md"
    if not path.is_file():
        return None
    raw = path.read_text()
    meta, body = {}, raw
    m = re.match(r"---\n(.*?)\n---\n?", raw, re.S)
    if m:
        for line in m.group(1).splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
        body = raw[m.end() :]
    keywords = [k.strip() for k in meta.get("keywords", "").split(",") if k.strip()]
    return Snippet(
        folder,
        meta.get("title") or folder.name,
        keywords,
        meta.get("created", ""),
        body.strip(),
    )


def load_all(root: Path) -> list[Snippet]:
    """All saved recordings, newest first (folder names start with the date)."""
    if not root.is_dir():
        return []
    found = (_parse(f) for f in sorted(root.iterdir(), reverse=True) if f.is_dir())
    return [s for s in found if s is not None]


# -- titles from the local model ---------------------------------------------------

_DESCRIBE_PROMPT = (
    "Give this saved voice recording a short, plain title (3 to 6 words) that "
    "says what it is about, and 3 to 6 lowercase keywords: the topics, people, "
    "products and places it mentions. Use only what is in the recording; never "
    "add tools, offers or details it does not mention. Keep its language. "
    'Reply with ONLY JSON: {{"title": "...", "keywords": ["...", "..."]}}'
    "\n\nRecording: {text}\n\nJSON:"
)


def _fallback_title(text: str) -> str:
    words = re.sub(r"[^\w\s'-]", "", text).split()
    return " ".join(words[:8]) or "Recording"


def describe(text: str, model: str, timeout_sec: float) -> tuple[str, list[str]]:
    """(title, keywords) from the local model; first words of the text if
    Ollama is unavailable."""
    try:
        result = _p._post_json(
            _p.OLLAMA_URL,
            {
                "model": model,
                "prompt": _DESCRIBE_PROMPT.format(text=text[:3000]),
                "stream": False,
                "keep_alive": "30m",
                "format": "json",
                "options": {"temperature": 0.0},
            },
            timeout_sec,
        )
        parsed = json.loads(result.get("response", "") or "{}")
        title = " ".join(str(parsed.get("title", "")).split())[:80]
        keywords = [
            str(k).strip().lower() for k in parsed.get("keywords", []) if str(k).strip()
        ][:8]
        if title:
            return title[:1].upper() + title[1:], keywords
    except Exception:  # noqa: S110 (no model or a bad reply: use the fallback)
        pass
    return _fallback_title(text), []


# -- search ----------------------------------------------------------------------


def embed(texts: list[str], model: str, timeout_sec: float) -> list[list[float]]:
    """Vectors from a local Ollama embedding model. Raises if unavailable."""
    result = _p._post_json(
        EMBED_URL, {"model": model, "input": texts, "keep_alive": "30m"}, timeout_sec
    )
    return result["embeddings"]


def _document(s: Snippet) -> str:
    # nomic-embed-text expects these task prefixes
    return f"search_document: {s.title}. {', '.join(s.keywords)}. {s.text[:2000]}"


def query_text(query: str) -> str:
    return f"search_query: {query}"


def ensure_vectors(
    root: Path,
    items: list[Snippet],
    embed_fn: Callable[[list[str]], list[list[float]]],
    model: str,
) -> dict[str, list[float]]:
    """Search vectors for every snippet, embedding only new or edited ones."""
    index_path = root / "index.json"
    try:
        index = json.loads(index_path.read_text())
    except (OSError, ValueError):
        index = {}
    fresh, todo = {}, []
    for s in items:
        doc = _document(s)
        digest = hashlib.sha1(
            f"{model}\n{doc}".encode(), usedforsecurity=False
        ).hexdigest()
        cached = index.get(s.folder.name)
        if cached and cached.get("hash") == digest:
            fresh[s.folder.name] = cached
        else:
            todo.append((s.folder.name, digest, doc))
    if todo:
        for (name, digest, _), vec in zip(
            todo, embed_fn([d for _, _, d in todo]), strict=True
        ):
            fresh[name] = {"hash": digest, "vec": vec}
    if fresh != index:
        index_path.write_text(json.dumps(fresh))
    return {name: entry["vec"] for name, entry in fresh.items()}


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"\w+", text.lower()):
        if len(w) > 2 and w not in _STOPWORDS:
            out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


def _keyword_score(query_words: set[str], s: Snippet) -> float:
    if not query_words:
        return 0.0
    strong = _words(s.title + " " + " ".join(s.keywords))
    weak = _words(s.text)

    def hit(words, q):
        # prefixes catch "price"/"pricing", "plan"/"plans"
        return any(w.startswith(q[:4]) and q.startswith(w[:4]) for w in words)

    total = sum(
        1.0 if hit(strong, q) else 0.5 if hit(weak, q) else 0.0 for q in query_words
    )
    return total / len(query_words)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def rank(
    query: str,
    items: list[Snippet],
    vectors: dict[str, list[float]] | None = None,
    query_vec: list[float] | None = None,
) -> list[tuple[float, Snippet]]:
    """Best matches first. Combines meaning (if vectors are given) with words
    the speaker remembers, such as names, so either one can find a snippet."""
    query_words = _words(query)
    ranked = []
    for s in items:
        score = _keyword_score(query_words, s)
        vec = (vectors or {}).get(s.folder.name)
        if vec is not None and query_vec is not None:
            # unrelated texts still score about 0.4 cosine with this model
            semantic = min(max((_cosine(query_vec, vec) - 0.4) / 0.35, 0.0), 1.0)
            score = 0.65 * semantic + 0.35 * score
        ranked.append((score, s))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return ranked


def choose(ranked: list[tuple[float, Snippet]]) -> Snippet | None:
    """The match to paste without asking, or None when it is not clear."""
    if not ranked or ranked[0][0] < CONFIDENT_SCORE:
        return None
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < CONFIDENT_MARGIN:
        return None
    return ranked[0][1]


def preview(text: str, limit: int = 90) -> str:
    """First words of a snippet, cut at a word boundary."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def candidates(ranked: list[tuple[float, Snippet]], limit: int = 3) -> list[Snippet]:
    return [s for score, s in ranked[:limit] if score >= SHOW_SCORE]
