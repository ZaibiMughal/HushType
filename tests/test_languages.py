from flowlocal import hotkey
from flowlocal.transcriber import (MENU_LANGUAGES, Transcriber, is_supported,
                                   language_name)


def test_menu_languages_are_real_whisper_codes():
    assert all(is_supported(code) for code, _ in MENU_LANGUAGES)
    assert {"auto", "en", "ur", "hi"} <= {code for code, _ in MENU_LANGUAGES}


def test_language_names_and_unknown_codes():
    assert language_name("auto") == "Auto detect"
    assert language_name("ur") == "Urdu"
    assert language_name("ko") == "Korean"
    assert not is_supported("xx")


def test_set_language_switches_between_auto_and_forced():
    t = Transcriber("some/model", "auto", "/nonexistent")
    assert t._language is None
    t.set_language("hi")
    assert t._language == "hi"
    t.set_language("auto")
    assert t._language is None


def test_every_hotkey_has_a_menu_label():
    assert set(hotkey.LABELS) == set(hotkey._MODIFIERS)
