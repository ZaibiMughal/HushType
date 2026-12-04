import json
from flowlocal import polish


def test_polish_returns_rewritten_text(monkeypatch):
    def fake_post(url, payload, timeout):
        assert "generate" in url
        assert payload["model"] == "qwen2.5:1.5b"
        assert "draft" in payload["prompt"]
        return {"response": "Clean text."}
    monkeypatch.setattr(polish, "_post_json", fake_post)
    assert polish.polish("umm draft this", "qwen2.5:1.5b", 6) == "Clean text."


def test_polish_falls_back_to_original_on_error(monkeypatch):
    def fake_post(url, payload, timeout):
        raise OSError("connection refused")
    monkeypatch.setattr(polish, "_post_json", fake_post)
    assert polish.polish("raw text", "qwen2.5:1.5b", 6) == "raw text"


def test_polish_falls_back_on_empty_response(monkeypatch):
    monkeypatch.setattr(polish, "_post_json", lambda u, p, t: {"response": "  "})
    assert polish.polish("raw text", "m", 6) == "raw text"


def test_polish_tone_included_in_prompt(monkeypatch):
    seen = {}
    def fake_post(url, payload, timeout):
        seen["prompt"] = payload["prompt"]
        return {"response": "ok"}
    monkeypatch.setattr(polish, "_post_json", fake_post)
    polish.polish("hello", "m", 6, tone="Use a relaxed, friendly, conversational tone.")
    assert "Tone: Use a relaxed" in seen["prompt"]
    assert "Dictated text: hello" in seen["prompt"]


def test_polish_no_tone_line_when_none(monkeypatch):
    seen = {}
    def fake_post(url, payload, timeout):
        seen["prompt"] = payload["prompt"]
        return {"response": "ok"}
    monkeypatch.setattr(polish, "_post_json", fake_post)
    polish.polish("hello", "m", 6)
    assert "Tone:" not in seen["prompt"]


def test_polish_strips_quote_wrapping(monkeypatch):
    monkeypatch.setattr(polish, "_post_json",
                        lambda u, p, t: {"response": '"Quoted output."'})
    assert polish.polish("raw", "m", 6) == "Quoted output."
