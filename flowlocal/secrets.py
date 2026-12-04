"""Supabase credentials for sync, kept outside the repo in ~/.flowlocal."""
import json
import os
from pathlib import Path

from flowlocal.config import CONFIG_DIR

SECRETS_PATH = CONFIG_DIR / "secrets.json"

_TEMPLATE = {
    "supabase_url": "https://YOUR-PROJECT.supabase.co",
    "service_key": "PASTE-SERVICE-ROLE-KEY-HERE",
}


def load_secrets() -> dict | None:
    """Returns {'supabase_url', 'service_key'} or None if absent/unfilled."""
    if not SECRETS_PATH.exists():
        return None
    try:
        data = json.loads(SECRETS_PATH.read_text())
    except (json.JSONDecodeError, OSError):
        return None
    url, key = data.get("supabase_url", ""), data.get("service_key", "")
    if not url or not key or "YOUR-PROJECT" in url or key.startswith("PASTE-"):
        return None
    return {"supabase_url": url.rstrip("/"), "service_key": key}


def write_template() -> Path:
    SECRETS_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not SECRETS_PATH.exists():
        SECRETS_PATH.write_text(json.dumps(_TEMPLATE, indent=2))
        os.chmod(SECRETS_PATH, 0o600)
    return SECRETS_PATH
