"""Two-way dictionary sync between the local dictionary.txt and Supabase.

Model: push local edits (diffed against the last-pulled snapshot), then pull
the remote as the source of truth and rewrite both the local file and the
snapshot. Dashboard deletions win on the next pull; local adds/removes are
pushed first so they survive it.
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path


def _read_terms(path: Path) -> list[str]:
    path = Path(path)
    if not path.exists():
        return []
    return [t.strip() for t in path.read_text().splitlines() if t.strip()]


def diff_terms(local: list[str], snapshot: list[str]) -> tuple[list[str], list[str]]:
    """(added_locally, removed_locally) since the last pull."""
    lset, sset = set(local), set(snapshot)
    return sorted(lset - sset), sorted(sset - lset)


def _req(method: str, url: str, key: str, body=None, prefer: str = "return=minimal",
         timeout: float = 10) -> bytes:
    req = urllib.request.Request(
        url, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Content-Type": "application/json",
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Prefer": prefer,
        })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def sync_dictionary(supabase_url: str, key: str, dict_path: Path,
                    snapshot_path: Path, req=_req) -> tuple[int, int]:
    """Push local diffs, pull remote truth. Returns (pushed, pulled_terms)."""
    base = f"{supabase_url}/rest/v1/dictionary"
    local = _read_terms(dict_path)
    snapshot = _read_terms(snapshot_path)
    added, removed = diff_terms(local, snapshot)

    pushed = 0
    for term in added:
        req("POST", f"{base}?on_conflict=term", key,
            body={"term": term, "source": "mac"},
            prefer="resolution=merge-duplicates,return=minimal")
        pushed += 1
    for term in removed:
        req("DELETE", f"{base}?term=eq.{urllib.parse.quote(term)}", key)
        pushed += 1

    raw = req("GET", f"{base}?select=term&order=term.asc", key)
    remote = [r["term"] for r in json.loads(raw)]
    content = "\n".join(remote) + ("\n" if remote else "")
    Path(dict_path).parent.mkdir(parents=True, exist_ok=True)
    Path(dict_path).write_text(content)
    Path(snapshot_path).write_text(content)
    return pushed, len(remote)
