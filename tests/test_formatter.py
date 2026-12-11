import pytest

from hushtype import formatter, polish

PROFILES = {
    "whatsapp": {"aliases": ["whatsapp"], "prompt": "casual chat"},
    "gmail": {"aliases": ["gmail", "email"], "prompt": "email"},
    "linear": {"aliases": ["linear", "linear ticket", "ticket"], "prompt": "ticket"},
    "linkedin": {"aliases": ["linkedin", "linkedin post"], "prompt": "post"},
}


def test_no_command_returns_none():
    text, key = formatter.extract_format_target("Send the invoice today", PROFILES)
    assert key is None and text == "Send the invoice today"


def test_format_it_for_whatsapp():
    text, key = formatter.extract_format_target(
        "Hey I'll be late tomorrow, format it for WhatsApp", PROFILES
    )
    assert key == "whatsapp"
    assert text == "Hey I'll be late tomorrow"


def test_and_format_for_email_alias():
    text, key = formatter.extract_format_target(
        "Meeting moved to Friday and format for email.", PROFILES
    )
    assert key == "gmail"
    assert text == "Meeting moved to Friday"


def test_format_as_a_ticket_alias():
    text, key = formatter.extract_format_target(
        "Login page crashes on wrong password, format it as a ticket", PROFILES
    )
    assert key == "linear"
    assert text == "Login page crashes on wrong password"


def test_format_as_linkedin_post():
    _, key = formatter.extract_format_target(
        "We just shipped our dictation app. Format as a LinkedIn post", PROFILES
    )
    assert key == "linkedin"


def test_unknown_platform_is_not_a_command():
    text, key = formatter.extract_format_target(
        "Some thoughts, format it for myspace", PROFILES
    )
    assert key is None and "myspace" in text


def test_mid_sentence_mention_not_triggered():
    t = "You can format it for WhatsApp later if you want"
    _text, key = formatter.extract_format_target(t + " tomorrow", PROFILES)
    assert key is None


def test_form_it_as_a_ticket_in_linear():
    text, key = formatter.extract_format_target(
        "I want user authentication in Acme. Form it as a ticket in linear.", PROFILES
    )
    assert key == "linear"
    assert text.endswith("Acme.")


def test_make_it_a_ticket():
    _, key = formatter.extract_format_target(
        "Login is broken on staging, make it a ticket", PROFILES
    )
    assert key == "linear"


def test_turn_this_into_a_linkedin_post():
    _, key = formatter.extract_format_target(
        "We shipped our dictation app, turn this into a linkedin post", PROFILES
    )
    assert key == "linkedin"


def test_fill_this_form_in_notion_is_not_a_command():
    t = "Please fill this form in notion"
    text, key = formatter.extract_format_target(t, PROFILES)
    assert key is None and text == t


def test_format_text_uses_profile_prompt(monkeypatch):
    seen = {}

    def fake_post(url, payload, timeout):
        seen["prompt"] = payload["prompt"]
        return {"response": "FORMATTED"}

    monkeypatch.setattr(polish, "_post_json", fake_post)
    out = formatter.format_text("hello", "casual chat", "m", 8)
    assert out == "FORMATTED"
    assert "casual chat" in seen["prompt"] and "hello" in seen["prompt"]


def test_format_text_raises_on_failure(monkeypatch):
    def boom(url, payload, timeout):
        raise OSError("ollama down")

    monkeypatch.setattr(polish, "_post_json", boom)
    with pytest.raises(formatter.FormatError):
        formatter.format_text("hello", "p", "m", 8)


def test_format_text_raises_on_empty(monkeypatch):
    monkeypatch.setattr(polish, "_post_json", lambda u, p, t: {"response": "  "})
    with pytest.raises(formatter.FormatError):
        formatter.format_text("hello", "p", "m", 8)


LINEAR_ONLY = {"linear": {"aliases": ["linear", "ticket"], "prompt": "ticket"}}


def test_early_sticker_declaration_triggers():
    t = (
        "There is a system that we want to implement in our project, the Wager one. "
        "And this sticker is for the Wager development team. "
        "The feature is authentication."
    )
    text, key = formatter.extract_format_target(t, LINEAR_ONLY)
    assert key == "linear"
    assert text == t  # declaration kept: it names the team


def test_early_ticket_is_for_triggers():
    t = "This ticket is for the backend team. We need caching on the API."
    assert formatter.extract_format_target(t, LINEAR_ONLY)[1] == "linear"


def test_late_ticket_mention_does_not_trigger():
    t = (
        "Hey, just letting you know I finished the report and reviewed everything. " * 4
        + "By the way the ticket is for the concert."
    )
    assert formatter.extract_format_target(t, LINEAR_ONLY)[1] is None


def test_casual_ticket_word_alone_does_not_trigger():
    t = "I bought a ticket for the match tomorrow"
    assert formatter.extract_format_target(t, LINEAR_ONLY)[1] is None
