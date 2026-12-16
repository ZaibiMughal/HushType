import pytest

from hushtype import vocab


@pytest.mark.parametrize(
    "text, expected",
    [
        # real Whisper output: "Add Vercel" fused into "Adversal"
        (
            "Adversal to the dictionary, it is spelled V-E-R-C-E-L.",
            ("Vercel", "versal"),
        ),
        (
            "Add to dictionary superbase, spelled S-U-P-A-B-A-S-E.",
            ("Supabase", "superbase"),
        ),
        ("Add olima to the dictionary spelled O-L-L-A-M-A.", ("Ollama", "olima")),
        (
            "Please add Supabase in the dictionary, spelled S U P A B A S E.",
            ("Supabase", None),
        ),
        ("Add Vercel to the dictionary, spelled VERCEL.", ("Vercel", None)),
        ("Add V-E-R-C-E-L to the dictionary.", ("Vercel", None)),
        ("Add Vercel to the dictionary.", ("Vercel", None)),
        ("Add HushType to my dictionary.", ("HushType", None)),
        ("Add the word Priya to my dictionary.", ("Priya", None)),
        # the spelling first, then "add it": real dictation
        (
            "Whenever I say Versal, it is V E R C E L, not V E R S A L. "
            "Please add it in the dictionary.",
            ("Vercel", "Versal"),
        ),
        (
            "Supabase is spelled S-U-P-A-B-A-S-E. Add it to the dictionary.",
            ("Supabase", None),
        ),
        (
            "When I say olima I mean O-L-L-A-M-A. Add that to my dictionary.",
            ("Ollama", "olima"),
        ),
        (
            "It's V E R C E L, not versal. Can you add this to the dictionary?",
            ("Vercel", "versal"),
        ),
        # real dictation: "a dictionary", "spelled as"
        (
            "Add Hexspire to a dictionary, spelled as H-E-X-S-P-I-R-E.",
            ("Hexspire", None),
        ),
        ("Add Hexspire to your dictionary.", ("Hexspire", None)),
        ("H-E-X-S-P-I-R-E. Please add it to a dictionary.", ("Hexspire", None)),
    ],
)
def test_add_word_commands(text, expected):
    assert vocab.extract_add_word(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "I will add this to the dictionary later because it matters a lot.",
        "Add milk and eggs to the list.",
        "Add to the dictionary.",
        "Address the problem in the dictionary module.",
        "Add a new section to the dictionary page about verbs and nouns.",
        "The dictionary is great.",
        "We should add it to the dictionary.",
        "I spoke to Priya about the release. Please add it to the dictionary.",
    ],
)
def test_ordinary_dictation_is_not_a_command(text):
    assert vocab.extract_add_word(text) is None


def test_add_word_skips_duplicates_in_any_case(tmp_path):
    path = tmp_path / "dictionary.txt"
    path.write_text("Supabase\n\n")
    assert vocab.add_word(path, "Vercel")
    assert not vocab.add_word(path, "vercel")
    assert path.read_text() == "Supabase\nVercel\n"


def test_add_word_creates_the_file(tmp_path):
    path = tmp_path / "sub" / "dictionary.txt"
    assert vocab.add_word(path, "Vercel")
    assert path.read_text() == "Vercel\n"
