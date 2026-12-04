from flowlocal.commands import extract_command

PHRASES = ["and submit", "and send", "and press enter"]


def test_plain_text_no_command():
    assert extract_command("See you tomorrow.", PHRASES) == ("See you tomorrow.", None)


def test_and_submit_stripped_and_enter_returned():
    text, action = extract_command("On my way and submit", PHRASES)
    assert text == "On my way"
    assert action == "enter"


def test_trailing_punctuation_preserved():
    text, action = extract_command("On my way, and submit.", PHRASES)
    assert text == "On my way."
    assert action == "enter"


def test_case_insensitive():
    assert extract_command("Ok And Submit", PHRASES)[1] == "enter"


def test_and_send_variant():
    text, action = extract_command("Let's meet at 5 and send", PHRASES)
    assert text == "Let's meet at 5"
    assert action == "enter"


def test_submit_mid_sentence_not_triggered():
    t = "I will submit the report tomorrow"
    assert extract_command(t, PHRASES) == (t, None)


def test_bare_submit_not_triggered():
    t = "Submit"
    assert extract_command(t, PHRASES) == (t, None)


def test_command_only_utterance_gives_empty_text():
    text, action = extract_command("And submit.", PHRASES)
    assert text == ""
    assert action == "enter"


def test_urdu_text_untouched():
    t = "میں کل آؤں گا"
    assert extract_command(t, PHRASES) == (t, None)
