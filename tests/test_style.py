from hushtype import config, style
from hushtype.context import is_common

CATS = config.DEFAULTS["app_categories"]


def test_categories_from_app_and_window_title():
    assert style.category_for("whatsapp net.whatsapp.whatsapp", "", CATS) == "personal"
    assert style.category_for("mail com.apple.mail", "", CATS) == "email"
    assert (
        style.category_for("google chrome com.google.chrome", "Inbox (3) - Gmail", CATS)
        == "email"
    )
    assert style.category_for("slack com.tinyspeck.slackmacgap", "", CATS) == "work"
    assert style.category_for("cursor com.todesktop.cursor", "", CATS) == "code"
    assert style.category_for("figma com.figma.desktop", "Design", CATS) == "other"


def test_formal_keeps_the_text():
    assert style.apply("Sure. See you at 5.", "formal") == "Sure. See you at 5."


def test_casual_drops_only_the_final_period():
    assert style.apply("Sure. See you at 5.", "casual") == "Sure. See you at 5"
    assert style.apply("Are you coming?", "casual") == "Are you coming?"
    assert style.apply("Wait...", "casual") == "Wait..."


def test_very_casual_lowercases_sentence_starts_but_not_names():
    assert (
        style.apply(
            "Sure. See you at 5. Priya is coming too.", "very_casual", is_common
        )
        == "sure. see you at 5. Priya is coming too"
    )
    assert style.apply("I'm in. Thanks!", "very_casual", is_common) == "I'm in. thanks!"


def test_polish_tone():
    assert style.polish_tone("code", "casual") == "technical"
    assert style.polish_tone("email", "formal") == "professional"
    assert style.polish_tone("personal", "very_casual") == "casual"
