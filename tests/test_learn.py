import threading

from hushtype import learn

PASTED = "Deploy it on Versaul and ping Pria."


def test_learns_a_name_fixed_after_pasting():
    value = "Hi team. Deploy it on Vercel and ping Priya."
    assert learn.learned_pairs(PASTED, "Hi team. ", "", value) == [
        ("Versaul", "Vercel"),
        ("Pria", "Priya"),
    ]


def test_ignores_rewording_with_ordinary_words():
    value = "Deploy it today and ping Pria."
    assert learn.learned_pairs(PASTED, "", "", value) == []
    assert learn.learned_pairs("That was great.", "", "", "That was good.") == []


def test_ignores_a_field_that_moved_on():
    assert learn.learned_pairs(PASTED, "Hi team. ", "", "Something else") == []


def test_text_after_the_dictation_is_ignored():
    value = "Deploy it on Vercel and ping Pria. Also more text here."
    assert learn.learned_pairs(PASTED, "", "", value) == [("Versaul", "Vercel")]


def test_watch_learns_from_the_last_version_before_sending(monkeypatch):
    monkeypatch.setattr(learn, "POLL_SEC", 0.01)
    monkeypatch.setattr(learn.time, "sleep", lambda s: None)
    versions = iter(
        [
            PASTED,
            "Deploy it on Vercel and ping Pria.",
            "Deploy it on Vercel and ping Priya.",
            "",
        ]
    )
    learned, done = [], threading.Event()

    def on_learn(wrong, right):
        learned.append((wrong, right))
        if len(learned) == 2:
            done.set()

    typed = iter(range(0, 100, 3))
    learn.EditWatch(
        object(),
        PASTED,
        on_learn,
        read_value=lambda el: next(versions, ""),
        keystrokes=lambda: next(typed),
    )
    assert done.wait(2)
    assert learned == [("Versaul", "Vercel"), ("Pria", "Priya")]


def test_watch_does_nothing_when_the_field_cannot_be_read(monkeypatch):
    monkeypatch.setattr(learn.time, "sleep", lambda s: None)
    learned = []
    w = learn.EditWatch(
        object(), PASTED, lambda *p: learned.append(p), read_value=lambda el: None
    )
    w._stop.wait(0.05)
    assert learned == []


def test_changes_you_did_not_type_are_never_learned(monkeypatch):
    monkeypatch.setattr(learn, "POLL_SEC", 0.01)
    monkeypatch.setattr(learn.time, "sleep", lambda s: None)
    versions = iter([PASTED, "Deploy it on Vercel and ping Priya.", ""])
    learned = []
    w = learn.EditWatch(
        object(),
        PASTED,
        lambda *p: learned.append(p),
        read_value=lambda el: next(versions, ""),
        keystrokes=lambda: 7,
    )  # no typing during the watch
    w._stop.wait(0.2)
    assert learned == []


def test_links_addresses_and_numbers_are_never_learned():
    pasted = "Send it to versaul and pria today."
    for value in [
        "Send it to vercel.app and pria today.",
        "Send it to versaul and pria@x today.",
        "Send it to v3rsaul and pria today.",
    ]:
        assert learn.learned_pairs(pasted, "", "", value) == []


def test_at_most_three_words_per_dictation():
    pasted = "Ask Pria Versaul Kubrix Zentrax Olima now."
    value = "Ask Priya Vercel Kubrex Zentrix Ollama now."
    assert len(learn.learned_pairs(pasted, "", "", value)) == 3
