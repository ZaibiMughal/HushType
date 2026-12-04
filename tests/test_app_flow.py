"""The dictation pipeline end to end, from audio to paste, with the
microphone, Whisper, Ollama and the clipboard replaced by fakes."""
import copy
import json
from datetime import datetime

import numpy as np
import pytest

from flowlocal import app as appmod
from flowlocal import config, paster, snippets

SPEECH = (np.random.default_rng(0).standard_normal(16000) * 0.1).astype(np.float32)
QUIET = (np.random.default_rng(0).standard_normal(16000) * 0.002).astype(np.float32)
SILENCE = np.zeros(16000, dtype=np.float32)


class Item:
    def __init__(self, state):
        self.state = state


class FakeTranscriber:
    def __init__(self):
        self.text, self.calls = "", 0

    def transcribe(self, audio):
        self.calls += 1
        if isinstance(self.text, Exception):
            raise self.text
        return self.text


class Run:
    """The app with every side effect recorded instead of performed."""

    def __init__(self, monkeypatch, tmp_path):
        self.pasted, self.copied, self.notices, self.notified = [], [], [], []
        self.enters = 0
        self.moved = False
        self.history = tmp_path / "history.jsonl"
        self.snippets = tmp_path / "snippets"
        monkeypatch.setattr(appmod, "HISTORY_PATH", self.history)
        monkeypatch.setattr(appmod, "SNIPPETS_DIR", self.snippets)
        monkeypatch.setattr(appmod, "paste_text", lambda t, d: self.pasted.append(t))
        monkeypatch.setattr(appmod, "set_clipboard", self.copied.append)
        monkeypatch.setattr(paster, "set_clipboard", self.copied.append)
        monkeypatch.setattr(appmod, "press_enter", self._enter)
        monkeypatch.setattr(appmod, "_notify", self.notified.append)
        monkeypatch.setattr(appmod, "_log", lambda m: None)
        monkeypatch.setattr(appmod.focus, "snapshot", lambda: None)
        monkeypatch.setattr(appmod.focus, "changed", lambda a, b: self.moved)
        monkeypatch.setattr(appmod.time, "sleep", lambda s: None)
        monkeypatch.setattr(appmod.snippets, "describe",
                            lambda text, model, timeout: ("Pricing reply", ["pricing"]))
        monkeypatch.setattr(appmod, "classify", lambda *a: {
            "emotion": "calm", "category": "task"})
        monkeypatch.setattr(appmod, "format_text",
                            lambda text, prompt, model, timeout: f"FORMATTED {text}")

        a = appmod.FlowLocalApp.__new__(appmod.FlowLocalApp)
        a.cfg = copy.deepcopy(config.DEFAULTS)
        a.cleanup_item, a.polish_item, a.sync_item = Item(True), Item(False), Item(False)
        a.creds = None
        a.transcriber = FakeTranscriber()
        a._target_focus, a._target_app, a._busy = None, "TextEdit", True
        a._overlay_show = lambda text: None
        a._overlay_hide = lambda: None
        a._overlay_notice = self.notices.append
        a._set_icon = lambda path: None
        a._index_snippets = lambda: None  # no Ollama: keyword search only
        self.app = a

    def _enter(self):
        self.enters += 1

    def say(self, text, audio=SPEECH):
        self.app.transcriber.text = text
        self.app._process_inner(audio)

    def history_texts(self):
        if not self.history.exists():
            return []
        return [json.loads(line)["text"]
                for line in self.history.read_text().splitlines()]


@pytest.fixture
def run(monkeypatch, tmp_path):
    return Run(monkeypatch, tmp_path)


def test_plain_dictation_is_cleaned_pasted_and_kept(run):
    run.say("So um I will send the report tomorrow.")
    assert run.pasted == ["I will send the report tomorrow."]
    assert run.history_texts() == ["I will send the report tomorrow."]
    assert run.app._busy is False


def test_submit_phrase_pastes_then_presses_enter(run):
    run.say("Looks good to me, and submit.")
    assert run.pasted == ["Looks good to me."]
    assert run.enters == 1


def test_focus_change_copies_instead_of_pasting(run):
    run.moved = True
    run.say("Hello there, and submit.")
    assert run.pasted == [] and run.enters == 0
    assert run.copied == ["Hello there."]
    assert run.notices == [appmod.COPIED_NOTICE]
    assert run.history_texts() == ["Hello there."]   # never lost


def test_silence_is_dropped_without_transcribing(run):
    run.say("anything", audio=SILENCE)
    assert run.app.transcriber.calls == 0
    assert run.pasted == []
    assert run.notified  # the user is told the mic gave no sound


def test_quiet_speech_is_still_transcribed(run):
    run.say("Quiet but real words.", audio=QUIET)
    assert run.pasted == ["Quiet but real words."]


def test_whisper_hallucination_on_quiet_audio_is_dropped(run):
    run.say("Thank you.", audio=QUIET)
    assert run.pasted == [] and run.history_texts() == []


def test_transcription_error_is_reported_not_pasted(run):
    run.app.transcriber.text = RuntimeError("model crashed")
    run.app._process_inner(SPEECH)
    assert run.pasted == []
    assert any("model crashed" in n for n in run.notified)
    assert run.app._busy is False


def test_save_this_keeps_the_text_and_audio_instead_of_pasting(run):
    run.say("The basic plan is 500 dollars a month. Save this.")
    assert run.pasted == []
    [item] = snippets.load_all(run.snippets)
    assert item.text == "The basic plan is 500 dollars a month."
    assert (item.folder / "audio.wav").exists()
    assert run.notices == ["Saved: Pricing reply"]


def test_paste_saved_finds_and_pastes_a_saved_recording(run):
    snippets.save(run.snippets, "The basic plan is 500 dollars a month.",
                  SPEECH, "Pricing reply", ["pricing", "plans"],
                  now=datetime(2026, 1, 1, 9, 0, 0))
    run.say("Paste saved the pricing reply.")
    assert run.pasted == ["The basic plan is 500 dollars a month."]
    assert run.notices == ["Pasted: Pricing reply"]


def test_note_to_self_is_kept_not_pasted(run):
    run.say("Note to self, buy milk on the way home.")
    assert run.pasted == []
    assert run.history_texts() == ["[NOTE] Buy milk on the way home."]


def test_format_for_whatsapp_copies_the_rewrite(run):
    run.say("Running ten minutes late. Format it for WhatsApp.")
    assert run.pasted == []
    assert run.copied and run.copied[0].startswith("FORMATTED Running ten minutes late")
    assert run.history_texts()[0].startswith("[whatsapp] FORMATTED")
