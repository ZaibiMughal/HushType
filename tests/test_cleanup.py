from hushtype.cleanup import clean


def test_removes_filler_words():
    assert clean("Um, I think, uh, we should ship it.") == "I think, we should ship it."


def test_removes_filler_without_commas():
    assert clean("It just um works uh fine.") == "It just works fine."


def test_removes_you_know_and_i_mean():
    assert (
        clean("It works, you know, really well, I mean, very well.")
        == "It works, really well, very well."
    )


def test_collapses_immediate_word_repeats():
    assert clean("The the report is is ready.") == "The report is ready."


def test_strips_leading_so_and_like():
    assert clean("So, we won the deal.") == "We won the deal."
    assert clean("Like, that was great.") == "That was great."


def test_keeps_so_and_like_mid_sentence():
    assert clean("I like this so much.") == "I like this so much."


def test_fixes_spacing_and_capitalization():
    assert (
        clean("hello world .  next sentence here") == "Hello world. Next sentence here"
    )


def test_urdu_passthrough_unchanged():
    urdu = "میں کل دفتر آؤں گا اور رپورٹ بھیجوں گا۔"
    assert clean(urdu) == urdu


def test_empty_and_whitespace():
    assert clean("") == ""
    assert clean("   ") == ""


def test_cascading_leading_fillers():
    assert (
        clean("So like tell the client we are ready.")
        == "Tell the client we are ready."
    )


def test_apply_corrections_whole_word_case_insensitive():
    from hushtype.cleanup import apply_corrections

    m = {"superbase": "Supabase", "eps": "APIs"}
    assert (
        apply_corrections("use the Superbase staging", m) == "use the Supabase staging"
    )
    assert apply_corrections("add all EPS data", m) == "add all APIs data"
    assert apply_corrections("keepsake steps", m) == "keepsake steps"  # no partial hits


def test_parse_corrections_accepts_common_separators():
    from hushtype.cleanup import parse_corrections

    text = (
        "vertical = virtual\nSuper Base -> Supabase\nhush type → HushType\n"
        "\nbroken line\n= nothing\n"
    )
    assert parse_corrections(text) == {
        "vertical": "virtual",
        "super base": "Supabase",
        "hush type": "HushType",
    }


def test_corrections_round_trip():
    from hushtype.cleanup import format_corrections, parse_corrections

    m = {"vertical": "virtual", "eps": "APIs"}
    assert parse_corrections(format_corrections(m)) == m
