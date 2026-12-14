import numpy as np

from hushtype import guards


def test_prompt_none_when_file_missing(tmp_path):
    assert guards.build_initial_prompt(str(tmp_path / "nope.txt")) is None


def test_prompt_is_a_plain_sentence(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("Priya\nn8n\nAirtable\n\n")
    prompt = guards.build_initial_prompt(str(p))
    assert prompt == "Hello. I use Priya, n8n, Airtable. Okay, let's go."


def test_prompt_truncated_to_800_chars(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("\n".join(f"term{i:04d}" for i in range(500)))
    prompt = guards.build_initial_prompt(str(p))
    assert len(prompt) <= 800
    assert prompt.startswith("Hello. I use ")
    assert "term0499. Okay" in prompt  # the end of the dictionary survives


def test_prompt_puts_screen_hints_before_the_dictionary(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("Priya\nVercel\n")
    prompt = guards.build_initial_prompt(str(p), ("HushType", "Vercel"))
    assert prompt == "Hello. I use HushType, Priya, Vercel. Okay, let's go."
    assert (
        guards.build_initial_prompt(str(tmp_path / "none.txt"), ("HushType",))
        == "Hello. I use HushType. Okay, let's go."
    )


def test_long_hints_are_dropped_before_the_dictionary(tmp_path):
    p = tmp_path / "dict.txt"
    p.write_text("Priya\n")
    hints = tuple(f"hint{i:04d}" for i in range(200))
    prompt = guards.build_initial_prompt(str(p), hints)
    assert len(prompt) <= 800
    assert "hint0000" not in prompt
    assert prompt.endswith("hint0199, Priya. Okay, let's go.")


def test_prompt_echo_and_loops_are_detected():
    assert guards.is_prompt_echo("Hello. I use Vercel, Supabase.")
    assert guards.is_prompt_echo(
        "Glossary, Vercel, Vercel, Vercel, Vercel, Vercel, Vercel"
    )
    assert guards.is_prompt_echo("Context. Context. Context. Context.")
    assert not guards.is_prompt_echo("Deploy it to Vercel, then Vercel again.")
    assert not guards.is_prompt_echo("Hello, I used Supabase for this.")
    assert not guards.is_prompt_echo("")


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
    assert guards.rms(guards.boost(_noise(0.0005))) < 0.02  # at most 30x
    loud = _noise(0.1)
    assert guards.boost(loud) is loud
    assert guards.boost(np.zeros(10, dtype=np.float32)).max() == 0.0
