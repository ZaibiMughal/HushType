import json
from datetime import datetime

import numpy as np
import pytest

from hushtype import snippets

SAVE = ["save this", "save it"]
SAVE_AS = ["save as"]


# -- recognising the spoken commands ------------------------------------------


@pytest.mark.parametrize(
    "text, body, name",
    [
        (
            "The basic plan is 500 dollars a month. Save as pricing reply.",
            "The basic plan is 500 dollars a month.",
            "pricing reply",
        ),
        (
            "The basic plan is 500 dollars a month, save as Pricing Reply",
            "The basic plan is 500 dollars a month",
            "Pricing Reply",
        ),
        (
            "The basic plan is 500 dollars a month. Save this.",
            "The basic plan is 500 dollars a month.",
            None,
        ),
        ("Call Sara on Monday. Save it.", "Call Sara on Monday.", None),
    ],
)
def test_extract_save(text, body, name):
    assert snippets.extract_save(text, SAVE, SAVE_AS) == (body, name)


@pytest.mark.parametrize(
    "text",
    [
        "We should save as much as we can.",  # no sentence break before it
        "Can you save this for me?",  # a normal request
        "Please remember to save this.",
        # too long for a name
        "The plan is ready. Save as the final version of the proposal we sent.",
        "Save this.",  # nothing to save
    ],
)
def test_ordinary_sentences_are_not_saved(text):
    assert snippets.extract_save(text, SAVE, SAVE_AS) is None


# -- storage -------------------------------------------------------------------


def _save(
    root,
    text="The basic plan is 500 dollars.",
    title="Basic plan pricing",
    keywords=("pricing", "plans"),
    when=datetime(2026, 11, 17, 21, 5, 0),
):
    return snippets.save(
        root, text, np.zeros(1600, dtype=np.float32), title, list(keywords), now=when
    )


def test_save_writes_text_and_audio_and_loads_back(tmp_path):
    s = _save(tmp_path)
    assert (s.folder / "snippet.md").exists() and (s.folder / "audio.wav").exists()
    assert s.folder.name.startswith("2026-11-17_210500-basic-plan-pricing")
    [loaded] = snippets.load_all(tmp_path)
    assert loaded.title == "Basic plan pricing"
    assert loaded.keywords == ["pricing", "plans"]
    assert loaded.text == "The basic plan is 500 dollars."
    assert loaded.created == "2026-11-17T21:05:00"


def test_same_title_twice_gets_its_own_folder(tmp_path):
    a = _save(tmp_path)
    b = _save(tmp_path)
    assert a.folder != b.folder
    assert len(snippets.load_all(tmp_path)) == 2


def test_load_all_is_newest_first_and_survives_hand_edits(tmp_path):
    _save(tmp_path, title="Old one", when=datetime(2026, 1, 1, 9, 0, 0))
    new = _save(tmp_path, title="New one", when=datetime(2026, 11, 1, 9, 0, 0))
    (tmp_path / "junk").mkdir()  # no snippet.md: ignored
    (new.folder / "snippet.md").write_text("Edited by hand, no header.")
    titles = [s.title for s in snippets.load_all(tmp_path)]
    assert titles == [new.folder.name, "Old one"]  # falls back to folder name


def test_load_all_on_missing_folder(tmp_path):
    assert snippets.load_all(tmp_path / "nope") == []


# -- titles from the local model -------------------------------------------------


def test_describe_uses_model_output(monkeypatch):
    monkeypatch.setattr(
        snippets._p,
        "_post_json",
        lambda *a, **k: {
            "response": json.dumps(
                {
                    "title": "Basic plan pricing reply",
                    "keywords": ["Pricing", "plans", "client"],
                }
            )
        },
    )
    assert snippets.describe("x", "m", 1) == (
        "Basic plan pricing reply",
        ["pricing", "plans", "client"],
    )


def test_describe_falls_back_without_ollama(monkeypatch):
    def down(*a, **k):
        raise OSError("connection refused")

    monkeypatch.setattr(snippets._p, "_post_json", down)
    title, keywords = snippets.describe(
        "The basic plan is 500 dollars a month for small teams.", "m", 1
    )
    assert title == "The basic plan is 500 dollars a month"
    assert keywords == []


# -- search ----------------------------------------------------------------------


def _items(tmp_path):
    _save(
        tmp_path,
        "The basic plan costs 500 dollars a month, the pro plan 900.",
        "Basic plan pricing reply",
        ["pricing", "plans", "cost"],
        when=datetime(2026, 11, 1, 9, 0, 0),
    )
    _save(
        tmp_path,
        "Sara, the Acme building account still needs activation.",
        "Acme activation follow up",
        ["acme", "sara", "client"],
        when=datetime(2026, 11, 2, 9, 0, 0),
    )
    _save(
        tmp_path,
        "Buy milk, eggs and bread on the way home.",
        "Grocery list",
        ["groceries", "shopping"],
        when=datetime(2026, 11, 3, 9, 0, 0),
    )
    return snippets.load_all(tmp_path)


def test_keyword_search_finds_by_any_remembered_word(tmp_path):
    items = _items(tmp_path)
    ranked = snippets.rank("the thing about prices for plans", items)
    assert ranked[0][1].title == "Basic plan pricing reply"
    assert snippets.choose(ranked).title == "Basic plan pricing reply"


def test_unclear_query_does_not_pick_automatically(tmp_path):
    items = _items(tmp_path)
    assert snippets.choose(snippets.rank("that message", items)) is None


def test_semantic_scores_decide_when_words_do_not_overlap(tmp_path):
    items = _items(tmp_path)
    # pretend embeddings: the query means the same as the grocery note
    vectors = {s.folder.name: [1.0, 0.0] for s in items}
    vectors[items[0].folder.name] = [0.0, 1.0]  # newest = grocery list
    ranked = snippets.rank("food to pick up", items, vectors, [0.0, 1.0])
    assert snippets.choose(ranked).title == "Grocery list"


def test_vectors_are_cached_and_refreshed_after_edits(tmp_path):
    items = _items(tmp_path)
    calls = []

    def embed(texts):
        calls.append(len(texts))
        return [[float(len(t)), 1.0] for t in texts]

    first = snippets.ensure_vectors(tmp_path, items, embed, "model-a")
    assert calls == [3] and set(first) == {s.folder.name for s in items}
    snippets.ensure_vectors(tmp_path, items, embed, "model-a")
    assert calls == [3]  # cached on disk
    (items[0].folder / "snippet.md").write_text("changed")
    snippets.ensure_vectors(tmp_path, snippets.load_all(tmp_path), embed, "model-a")
    assert calls == [3, 1]  # only the edited one
    snippets.ensure_vectors(tmp_path, snippets.load_all(tmp_path), embed, "model-b")
    assert calls == [3, 1, 3]  # new model: all again


def test_preview_cuts_at_a_word():
    assert snippets.preview("short text") == "short text"
    long = "word " * 40
    out = snippets.preview(long, 20)
    assert out.endswith("…") and len(out) <= 21 and "wor…" not in out
