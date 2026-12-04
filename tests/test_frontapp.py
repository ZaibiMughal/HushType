from flowlocal.frontapp import TONE_PROMPTS, tone_for

APP_TONES = {"whatsapp": "casual", "mail": "professional", "code": "technical"}


def test_whatsapp_matches_casual():
    tone = tone_for("‎whatsapp net.whatsapp.whatsapp", APP_TONES)
    assert tone == TONE_PROMPTS["casual"]


def test_bundle_id_match_professional():
    assert tone_for("mail com.apple.mail", APP_TONES) == TONE_PROMPTS["professional"]


def test_vscode_matches_technical():
    assert tone_for("visual studio code com.microsoft.vscode", APP_TONES) == \
        TONE_PROMPTS["technical"]


def test_unknown_app_returns_none():
    assert tone_for("figma com.figma.desktop", APP_TONES) is None


def test_case_insensitive_keys():
    assert tone_for("whatsapp", {"WhatsApp": "casual"}) == TONE_PROMPTS["casual"]


def test_unknown_tone_name_returns_none():
    assert tone_for("whatsapp", {"whatsapp": "sarcastic"}) is None
