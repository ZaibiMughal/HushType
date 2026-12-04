import json
import urllib.error

from flowlocal import sync


def _err(code):
    return urllib.error.HTTPError("u", code, "msg", {}, None)


def test_enqueue_appends_jsonl(tmp_path):
    p = tmp_path / "outbox.jsonl"
    sync.enqueue("notes", {"text": "hi"}, p)
    sync.enqueue("dictations", {"text": "yo"}, p)
    lines = [json.loads(l) for l in p.read_text().splitlines()]
    assert lines[0] == {"table": "notes", "row": {"text": "hi"}}
    assert lines[1]["table"] == "dictations"


def test_flush_sends_in_order_and_empties(tmp_path):
    p = tmp_path / "outbox.jsonl"
    sync.enqueue("notes", {"n": 1}, p)
    sync.enqueue("notes", {"n": 2}, p)
    seen = []
    sent = sync.flush("http://x", "k", p, post=lambda u, k, r: seen.append(r["n"]))
    assert sent == 2 and seen == [1, 2]
    assert p.read_text() == ""


def test_flush_network_error_keeps_order(tmp_path):
    p = tmp_path / "outbox.jsonl"
    for n in range(3):
        sync.enqueue("notes", {"n": n}, p)
    calls = []
    def post(u, k, row):
        calls.append(row["n"])
        if row["n"] == 1:
            raise OSError("network down")
    sent = sync.flush("http://x", "k", p, post=post)
    assert sent == 1
    kept = [json.loads(l)["row"]["n"] for l in p.read_text().splitlines()]
    assert kept == [1, 2]  # failed row and everything after preserved in order
    assert calls == [0, 1]  # stopped after the failure


def test_flush_4xx_goes_to_deadletter_and_continues(tmp_path):
    p, dead = tmp_path / "outbox.jsonl", tmp_path / "dead.jsonl"
    for n in range(3):
        sync.enqueue("notes", {"n": n}, p)
    def post(u, k, row):
        if row["n"] == 1:
            raise _err(422)
    sent = sync.flush("http://x", "k", p, post=post, deadletter_path=dead)
    assert sent == 2
    assert p.read_text() == ""
    assert json.loads(dead.read_text().strip())["row"]["n"] == 1


def test_flush_corrupt_line_dropped(tmp_path):
    p = tmp_path / "outbox.jsonl"
    p.write_text('not json\n{"table": "notes", "row": {"n": 9}}\n')
    seen = []
    sent = sync.flush("http://x", "k", p, post=lambda u, k, r: seen.append(r["n"]))
    assert sent == 1 and seen == [9]


def test_flush_missing_outbox_is_noop(tmp_path):
    assert sync.flush("http://x", "k", tmp_path / "nope.jsonl") == 0
