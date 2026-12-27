import contextlib
import json
import shutil
from pathlib import Path

CONFIG_DIR = Path.home() / "Library" / "Application Support" / "HushType"
HISTORY_PATH = CONFIG_DIR / "history.jsonl"
RECORDINGS_DIR = CONFIG_DIR / "recordings"  # the last few, for "transcribe again"
SNIPPETS_DIR = CONFIG_DIR / "snippets"  # recordings saved with "save this"
STATS_PATH = CONFIG_DIR / "stats.json"
# Where versions before 1.1 kept everything; moved once by migrate_legacy_dir.
LEGACY_DIR = Path.home() / ".flowlocal"

DEFAULTS = {
    "hotkey": "alt_r",
    "model": "mlx-community/whisper-large-v3-turbo",
    "language": "auto",
    "cleanup": True,
    "dictionary_path": str(CONFIG_DIR / "dictionary.txt"),
    "min_duration_sec": 0.4,
    "clipboard_restore_delay_sec": 0.6,
    "sound_cues": True,
    "fast_mode": False,
    "fast_model": "mlx-community/whisper-small-mlx",
    "polish": False,
    "polish_model": "qwen2.5:1.5b",  # inline polish: fast, in the paste path
    "classify_model": "qwen2.5:1.5b",  # note tagging: fast is fine
    "format_model": "qwen2.5:3b",  # platform formatting: faithful, off-path
    "polish_timeout_sec": 6,
    "show_overlay": True,
    "recent_days": 7,  # how many days of dictations Home lists (1, 7, 14 or 30)
    # read names from the screen so Whisper spells them right (stays local)
    "context_awareness": True,
    # "Tuesday, no wait, Wednesday" -> "Wednesday" (uses Ollama when present)
    "self_corrections": True,
    # select text, then say what to do with it ("make this shorter")
    "command_mode": True,
    "submit_phrases": ["and submit", "and send", "and press enter"],
    # large-v3-turbo cannot translate (distilled without the translate task),
    # so translate mode runs on whisper-small.
    "translate": False,
    "translate_model": "mlx-community/whisper-small-mlx",
    "notes_phrases": ["note to self", "take a note", "keep a note"],
    # saved recordings: end a dictation with one of these to keep it instead
    # of pasting it, then start one with a recall phrase to find and paste it
    "save_phrases": ["save this", "save it"],
    "save_as_phrases": ["save as"],
    "recall_phrases": ["paste saved", "paste my saved"],
    "embed_model": "nomic-embed-text",  # local search by meaning, via Ollama
    "embed_timeout_sec": 20,
    # words Whisper keeps mishearing, fixed in every dictation (whole words,
    # any case), e.g. {"superbase": "Supabase"}
    "corrections": {},
    "signature_name": "",  # used by the email format profile
    "format_timeout_sec": 12,
    "format_profiles": {
        "whatsapp": {
            "aliases": ["whatsapp"],
            "prompt": "A casual WhatsApp message: warm, natural, short lines "
            "with line breaks between thoughts. At most one emoji, "
            "only if it fits. No greetings unless the text has one.",
        },
        "gmail": {
            "aliases": ["gmail", "email", "mail"],
            "prompt": "A professional email. First line: 'Subject: <concise "
            "subject>'. Then a greeting, short clear paragraphs, and "
            "sign off with 'Best regards,\\n{name}'. Courteous, no fluff.",
        },
        "notion": {
            "aliases": ["notion", "notion page", "notion doc"],
            "prompt": "A clean Notion page in markdown: a # title, brief "
            "intro line, then organized sections or bullet points. "
            "Structured and scannable.",
        },
        "linear": {
            "aliases": ["linear", "linear ticket", "ticket", "an issue"],
            "prompt": "A detailed, well-structured Linear issue in markdown, "
            "written like a strong product manager. Structure: "
            "FIRST line '# <crisp title naming the feature/bug>'. "
            "'## Description': 1-2 sentences of context, then a "
            "'### Requirements' bullet list with one '- ' bullet "
            "per distinct requirement mentioned, each expanded "
            "into clear professional wording. "
            "'## Technical Notes': bullets for any stack/backend/"
            "dependency constraints mentioned (omit the section if "
            "none). "
            "'## Acceptance Criteria': '- [ ]' checklist of "
            "concrete, testable checks covering every requirement, "
            "including standard checks the domain implies — but "
            "never invent specific numbers, counts, or quantities "
            "that were not spoken (write 'with major social "
            "platforms', NOT 'with at least three platforms'). "
            "Remarks about how to work ('be "
            "professional', 'do it properly') set the tone only — "
            "do not state them anywhere in the output. Write the "
            "ticket's content itself — never write about creating "
            "a ticket. Output nothing after the last criterion.",
        },
        "linkedin": {
            "aliases": ["linkedin", "linkedin post"],
            "prompt": "A LinkedIn post: strong first line as the hook, short "
            "punchy paragraphs (1-2 sentences each), professional but "
            "human voice, end with a light question or takeaway. At "
            "most 3 hashtags, only if natural.",
        },
    },
    "classify_timeout_sec": 6,
    # writing style per kind of app (see style.py): formal, casual or
    # very_casual. Apps are matched by name, bundle id or window title.
    "styles": {
        "personal": "casual",
        "work": "casual",
        "email": "formal",
        "code": "formal",
        "other": "formal",
    },
    "app_categories": {
        "email": ["mail", "gmail", "outlook", "superhuman", "spark"],
        "personal": [
            "whatsapp",
            "telegram",
            "messages",
            "signal",
            "messenger",
            "instagram",
        ],
        "work": ["slack", "teams", "discord", "google chat", "zoom"],
        "code": [
            "code",
            "cursor",
            "xcode",
            "iterm",
            "terminal",
            "warp",
            "ghostty",
            "zed",
        ],
    },
    # learn names you fix by hand after a dictation is pasted
    "learn_from_edits": True,
    "onboarded": False,
}


def _config_path() -> Path:
    return CONFIG_DIR / "config.json"


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    path = _config_path()
    if path.exists():
        # a corrupt config falls back to defaults
        with contextlib.suppress(json.JSONDecodeError, OSError):
            saved = json.loads(path.read_text())
            if isinstance(saved, dict):
                # saved before the span setting, when history had no age
                # limit: keep that (None) until the person picks a span, so
                # an update never deletes dictations without asking
                saved.setdefault("recent_days", None)
                cfg.update(saved)
    cfg["dictionary_path"] = str(Path(cfg["dictionary_path"]).expanduser())
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _config_path().write_text(json.dumps(cfg, indent=2))


def migrate_legacy_dir(new: Path = CONFIG_DIR, old: Path = LEGACY_DIR) -> bool:
    """Move the pre-1.1 data folder to its new home, once.

    Never overwrites: if the new folder already holds anything, or there is
    nothing to move, it does nothing. An empty new folder is not data, so it
    does not block the move. Saved paths in config.json that pointed into the
    old folder are rewritten to the new one. Returns True if it moved anything.
    """
    if not old.is_dir():
        return False
    if new.is_dir() and not any(new.iterdir()):
        new.rmdir()
    if new.exists():
        return False
    new.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old), str(new))
    cfg_path = new / "config.json"
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text())
        except (json.JSONDecodeError, OSError):
            return True  # a corrupt config is left as it was; defaults apply
        prefixes = (str(old), "~/" + old.name)
        for key, value in cfg.items():
            if isinstance(value, str):
                for prefix in prefixes:
                    if value == prefix or value.startswith(prefix + "/"):
                        cfg[key] = str(new) + value[len(prefix) :]
                        break
        cfg_path.write_text(json.dumps(cfg, indent=2))
    return True
