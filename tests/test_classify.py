from hushtype import classify, polish


def test_valid_response_parsed(monkeypatch):
    monkeypatch.setattr(
        polish,
        "_post_json",
        lambda u, p, t: {"response": '{"emotion": "excited", "category": "idea"}'},
    )
    assert classify.classify("great idea!", "m", 6) == {
        "emotion": "excited",
        "category": "idea",
    }


def test_invalid_values_fall_back(monkeypatch):
    monkeypatch.setattr(
        polish,
        "_post_json",
        lambda u, p, t: {"response": '{"emotion": "angry", "category": "shopping"}'},
    )
    assert classify.classify("x", "m", 6) == {"emotion": "neutral", "category": "other"}


def test_follow_up_hyphen_normalized(monkeypatch):
    monkeypatch.setattr(
        polish,
        "_post_json",
        lambda u, p, t: {"response": '{"emotion": "calm", "category": "follow-up"}'},
    )
    assert classify.classify("x", "m", 6)["category"] == "follow_up"


def test_network_failure_falls_back(monkeypatch):
    def boom(u, p, t):
        raise OSError("no ollama")

    monkeypatch.setattr(polish, "_post_json", boom)
    assert classify.classify("x", "m", 6) == {"emotion": "neutral", "category": "other"}


def test_garbage_json_falls_back(monkeypatch):
    monkeypatch.setattr(polish, "_post_json", lambda u, p, t: {"response": "sure! {"})
    assert classify.classify("x", "m", 6) == {"emotion": "neutral", "category": "other"}
