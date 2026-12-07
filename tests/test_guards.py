import numpy as np
from flowlocal import guards


def test_prompt_none_when_file_missing(tmp_path):
    assert guards.build_initial_prompt(str(tmp_path / "nope.txt")) is None


def test_prompt_joins_terms(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("Priya\nn8n\nAirtable\n\n")
    prompt = guards.build_initial_prompt(str(p))
    assert prompt == "Glossary: Priya, n8n, Airtable."


def test_prompt_truncated_to_800_chars(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("\n".join(f"term{i:04d}" for i in range(500)))
    prompt = guards.build_initial_prompt(str(p))
    assert len(prompt) <= 800
    assert prompt.endswith("term0499.")  # the end of the dictionary survives


def test_prompt_puts_screen_hints_before_the_dictionary(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("Priya\n")
    prompt = guards.build_initial_prompt(str(p), ("HushType", "flowlocal"))
    assert prompt == "Context: HushType, flowlocal. Glossary: Priya."
    assert guards.build_initial_prompt(str(tmp_path / "none.txt"),
                                       ("HushType",)) == "Context: HushType."


def test_silence_detection():
    assert guards.is_silent(np.zeros(16000, dtype=np.float32))
    loud = (np.random.default_rng(0).standard_normal(16000) * 0.1).astype(np.float32)
    assert not guards.is_silent(loud)


def test_hallucination_on_quiet_audio():
    quiet = (np.random.default_rng(0).standard_normal(16000) * 0.005).astype(np.float32)
    assert guards.is_hallucination("Thank you for watching!", quiet)
    assert not guards.is_hallucination("Send the invoice to Ahmed.", quiet)


def test_no_hallucination_flag_on_loud_audio():
    loud = (np.random.default_rng(0).standard_normal(16000) * 0.1).astype(np.float32)
    assert not guards.is_hallucination("Thank you for watching!", loud)


def _noise(level):
    return (np.random.default_rng(0).standard_normal(16000) * level).astype(np.float32)


def test_quiet_headset_speech_is_not_silence():
    # a headset mic at input volume 32 measured about this level
    assert not guards.is_silent(_noise(0.002))


def test_boost_raises_quiet_audio_to_speaking_level():
    boosted = guards.boost(_noise(0.002))
    assert abs(guards.rms(boosted) - 0.05) < 0.005
    assert boosted.dtype == np.float32


def test_boost_caps_gain_and_leaves_loud_audio_alone():
    assert guards.rms(guards.boost(_noise(0.0005))) < 0.02   # at most 30x
    loud = _noise(0.1)
    assert guards.boost(loud) is loud
    assert guards.boost(np.zeros(10, dtype=np.float32)).max() == 0.0
