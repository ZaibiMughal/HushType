from hushtype.notes import extract_note

PHRASES = ["note to self", "take a note", "keep a note"]


def test_plain_dictation_is_not_a_note():
    assert extract_note("Send the invoice today", PHRASES) is None


def test_note_to_self_prefix_extracted():
    assert (
        extract_note("Note to self, call Ahmed tomorrow", PHRASES)
        == "Call Ahmed tomorrow"
    )


def test_colon_and_period_separators():
    assert extract_note("Note to self: buy flour", PHRASES) == "Buy flour"
    assert (
        extract_note("Take a note. Ovens arrive Monday", PHRASES)
        == "Ovens arrive Monday"
    )


def test_case_insensitive():
    assert extract_note("NOTE TO SELF pay rent", PHRASES) == "Pay rent"


def test_phrase_mid_sentence_not_a_note():
    assert extract_note("I made a note to self yesterday about this", PHRASES) is None


def test_phrase_only_returns_empty():
    assert extract_note("Note to self", PHRASES) == ""
