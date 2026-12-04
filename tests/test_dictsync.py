import json

from flowlocal import dictsync


def test_diff_terms():
    added, removed = dictsync.diff_terms(["a", "b", "c"], ["b", "c", "d"])
    assert added == ["a"] and removed == ["d"]


class FakeReq:
    def __init__(self, remote_terms):
        self.calls = []
        self.remote = remote_terms

    def __call__(self, method, url, key, body=None, prefer=None, timeout=10):
        self.calls.append((method, url, body))
        if method == "GET":
            return json.dumps([{"term": t} for t in self.remote]).encode()
        return b""


def test_first_sync_pushes_all_local_and_pulls_remote(tmp_path):
    d, s = tmp_path / "dict.txt", tmp_path / "snap.txt"
    d.write_text("Priya\nn8n\n")
    fake = FakeReq(remote_terms=["Crumble", "Priya", "n8n"])
    pushed, pulled = dictsync.sync_dictionary("http://x", "k", d, s, req=fake)
    assert pushed == 2 and pulled == 3
    posts = [c for c in fake.calls if c[0] == "POST"]
    assert {c[2]["term"] for c in posts} == {"Priya", "n8n"}
    assert d.read_text() == "Crumble\nPriya\nn8n\n"
    assert s.read_text() == d.read_text()


def test_local_removal_deletes_remote(tmp_path):
    d, s = tmp_path / "dict.txt", tmp_path / "snap.txt"
    d.write_text("keep\n")
    s.write_text("keep\ngone\n")
    fake = FakeReq(remote_terms=["keep"])
    dictsync.sync_dictionary("http://x", "k", d, s, req=fake)
    deletes = [c for c in fake.calls if c[0] == "DELETE"]
    assert len(deletes) == 1 and "term=eq.gone" in deletes[0][1]


def test_dashboard_addition_lands_locally(tmp_path):
    d, s = tmp_path / "dict.txt", tmp_path / "snap.txt"
    d.write_text("old\n")
    s.write_text("old\n")
    fake = FakeReq(remote_terms=["from-dashboard", "old"])
    pushed, pulled = dictsync.sync_dictionary("http://x", "k", d, s, req=fake)
    assert pushed == 0
    assert "from-dashboard" in d.read_text()


def test_term_with_spaces_url_encoded(tmp_path):
    d, s = tmp_path / "dict.txt", tmp_path / "snap.txt"
    d.write_text("")
    s.write_text("The Burger Co\n")
    fake = FakeReq(remote_terms=[])
    dictsync.sync_dictionary("http://x", "k", d, s, req=fake)
    deletes = [c for c in fake.calls if c[0] == "DELETE"]
    assert "term=eq.The%20Burger%20Co" in deletes[0][1]
