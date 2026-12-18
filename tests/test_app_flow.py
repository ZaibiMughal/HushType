"""The dictation pipeline end to end, from audio to paste, with the
microphone, Whisper, Ollama and the clipboard replaced by fakes."""

import copy
import json
from datetime import datetime

import numpy as np
import pytest

from hushtype import app as appmod
from hushtype import config, context, paster, pipeline, snippets

SPEECH = (np.random.default_rng(0).standard_normal(16000) * 0.1).astype(np.float32)
QUIET = (np.random.default_rng(0).standard_normal(16000) * 0.002).astype(np.float32)
SILENCE = np.zeros(16000, dtype=np.float32)


class Item:
    def __init__(self, state):
        self.state = state


class FakeTranscriber:
    def __init__(self):
        self.text, self.calls = "", 0

    def transcribe(self, audio, hints=()):
        self.calls += 1
        self.hints = hints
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
        monkeypatch.setattr(pipeline, "HISTORY_PATH", self.history)
        monkeypatch.setattr(pipeline, "SNIPPETS_DIR", self.snippets)
        monkeypatch.setattr(pipeline, "STATS_PATH", tmp_path / "stats.json")
        monkeypatch.setattr(pipeline, "paste_text", lambda t, d: self.pasted.append(t))
        monkeypatch.setattr(pipeline, "set_clipboard", self.copied.append)
        monkeypatch.setattr(paster, "set_clipboard", self.copied.append)
        monkeypatch.setattr(pipeline, "press_enter", self._enter)
        monkeypatch.setattr(pipeline, "notify", self.notified.append)
        monkeypatch.setattr(pipeline, "log", lambda m: None)
        monkeypatch.setattr(appmod, "log", lambda m: None)
        monkeypatch.setattr(pipeline.focus, "snapshot", lambda: None)
        monkeypatch.setattr(pipeline.focus, "changed", lambda a, b: self.moved)
        monkeypatch.setattr(pipeline.time, "sleep", lambda s: None)
        monkeypatch.setattr(
            pipeline.snippets,
            "describe",
            lambda text, model, timeout: ("Pricing reply", ["pricing"]),
        )
        monkeypatch.setattr(
            pipeline, "classify", lambda *a: {"emotion": "calm", "category": "task"}
        )
        monkeypatch.setattr(
            pipeline,
            "format_text",
            lambda text, prompt, model, timeout: f"FORMATTED {text}",
        )
        self.llm = OSError("Ollama not running")  # what the local model answers
        monkeypatch.setattr(pipeline.edits, "_post_json", self._llm)

        a = appmod.HushTypeApp.__new__(appmod.HushTypeApp)
        a.cfg = copy.deepcopy(config.DEFAULTS)
        a.cleanup_item, a.polish_item = Item(True), Item(False)
        a.transcriber = FakeTranscriber()
        a._target_focus, a._target_app, a._busy = None, "TextEdit", True
        a._overlay_show = lambda text, busy=False: None
        a._overlay_recording = lambda: None
        a._overlay_hide = lambda: None
        a._overlay_notice = self.notices.append
        a._set_icon = lambda path: None
        a._index_snippets = lambda: None  # no Ollama: keyword search only
        self.app = a

    def _llm(self, url, payload, timeout):
        if isinstance(self.llm, Exception):
            raise self.llm
        return {"response": self.llm}

    def _enter(self):
        self.enters += 1

    def say(self, text, audio=SPEECH):
        self.app.transcriber.text = text
        self.app._process_inner(audio)

    def history_texts(self):
        if not self.history.exists():
            return []
        return [
            json.loads(line)["text"] for line in self.history.read_text().splitlines()
        ]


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
    assert run.notices == [pipeline.COPIED_NOTICE]
    assert run.history_texts() == ["Hello there."]  # never lost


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
    snippets.save(
        run.snippets,
        "The basic plan is 500 dollars a month.",
        SPEECH,
        "Pricing reply",
        ["pricing", "plans"],
        now=datetime(2026, 1, 1, 9, 0, 0),
    )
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


def test_screen_names_are_hints_and_fix_the_spelling(run):
    run.app._screen = context.Screen(terms=("HushType", "flowlocal"))
    run.say("Push the hush type fix to flow local.")
    assert run.app.transcriber.hints == ("HushType", "flowlocal")
    assert run.pasted == ["Push the HushType fix to flowlocal."]


def test_spoken_self_correction_is_applied(run):
    run.llm = "Let's meet on Wednesday at 3."
    run.say("Let's meet on Tuesday, no wait, Wednesday at 3.")
    assert run.pasted == ["Let's meet on Wednesday at 3."]


def test_self_correction_left_alone_without_ollama(run):
    run.say("Let's meet on Tuesday, no wait, Wednesday.")
    assert run.pasted == ["Let's meet on Tuesday, no wait, Wednesday."]


def test_command_mode_rewrites_the_selection(run):
    run.app._screen = context.Screen(selection="We are going to be late today.")
    run.llm = "Running late, sorry!"
    run.say("Make this shorter and casual.")
    assert run.pasted == ["Running late, sorry!"]
    assert run.history_texts() == ["[edit] Running late, sorry!"]


def test_command_mode_never_pastes_the_instruction_without_ollama(run):
    run.app._screen = context.Screen(selection="Some text.")
    run.say("Make this shorter.")
    assert run.pasted == []
    assert run.notices == ["Command Mode needs Ollama running"]


def test_selected_text_with_plain_dictation_is_typed_over(run):
    run.app._screen = context.Screen(selection="placeholder")
    run.say("I will send the report tomorrow.")
    assert run.pasted == ["I will send the report tomorrow."]


def test_command_mode_can_be_turned_off(run):
    run.app.cfg["command_mode"] = False
    run.app._screen = context.Screen(selection="Some text.")
    run.say("Make this shorter.")
    assert run.pasted == ["Make this shorter."]


class FakeRecorder:
    last_start_retried = last_stop_hung = False

    def start(self):
        pass

    def stop(self):
        return SPEECH

    def level(self):
        return 0.0


def test_can_record_again_while_the_last_recording_is_transcribing(run, monkeypatch):
    monkeypatch.setattr(pipeline, "frontmost_app", lambda: "TextEdit")
    monkeypatch.setattr(
        pipeline.context,
        "capture",
        lambda want_terms: context.Screen(terms=("HushType",)),
    )
    monkeypatch.setattr(appmod.recordings, "save", lambda audio, folder: None)
    queued = []
    a = run.app
    a._model_ready, a._recording, a._busy = True, False, True  # still busy
    a.enabled_item, a.recorder = Item(True), FakeRecorder()
    a.cfg["sound_cues"] = False
    a._jobs = type("Q", (), {"put": lambda self, job: queued.append(job)})()
    a._start_recording()
    assert a._recording  # not blocked by the transcription in progress
    a._stop_recording(process=True)
    [(_audio, target)] = queued  # queued behind the current one, in order
    assert target.app == "TextEdit"
    assert target.screen().terms == ("HushType",)


def test_learning_a_correction_fixes_it_from_now_on(run, monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "save_config", lambda cfg: None)
    run.app.cfg["dictionary_path"] = str(tmp_path / "dictionary.txt")
    run.say("Let's have a vertical meeting tomorrow.")
    fixed = run.app.learn_correction(" vertical ", "virtual")
    assert fixed == "Let's have a virtual meeting tomorrow."
    assert run.app.cfg["corrections"]["vertical"] == "virtual"
    assert not (tmp_path / "dictionary.txt").exists()  # ordinary word
    run.say("Join the vertical call.")
    assert run.pasted[-1] == "Join the virtual call."


def test_learning_a_name_also_adds_it_to_the_dictionary(run, monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "save_config", lambda cfg: None)
    path = tmp_path / "dictionary.txt"
    path.write_text("Supabase\n")
    run.app.cfg["dictionary_path"] = str(path)
    run.app.learn_correction("hush tie", "HushType")
    run.app.learn_correction("hash type", "HushType")
    assert path.read_text() == "Supabase\nHushType\n"


def test_add_to_dictionary_by_voice_is_an_action(run, monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "save_config", lambda cfg: None)
    path = tmp_path / "dictionary.txt"
    run.app.cfg["dictionary_path"] = str(path)
    run.say("Adversal to the dictionary, it is spelled V-E-R-C-E-L.")
    assert run.pasted == [] and run.history_texts() == []
    assert path.read_text() == "Vercel\n"
    assert run.app.cfg["corrections"]["versal"] == "Vercel"
    assert run.notices == ['Added "Vercel" to your dictionary']
    run.say("Deploy it on versal today.")
    assert run.pasted == ["Deploy it on Vercel today."]


def test_sound_alike_of_a_dictionary_word_is_fixed(run, tmp_path):
    path = tmp_path / "dictionary.txt"
    path.write_text("Vercel\nOllama\n")
    run.app.cfg["dictionary_path"] = str(path)
    run.say("Check the Olima logs on Versaul.")
    assert run.pasted == ["Check the Ollama logs on Vercel."]


def test_pasted_dictation_is_watched_for_edits(run, monkeypatch, tmp_path):
    watched = []
    monkeypatch.setattr(
        pipeline.learn,
        "EditWatch",
        lambda element, pasted, on_learn, keystrokes: (
            watched.append((element, pasted, on_learn))
            or type("W", (), {"stop": lambda self: None})()
        ),
    )
    monkeypatch.setattr(pipeline, "save_config", lambda cfg: None)
    run.app._target_focus = pipeline.focus.Focus(pid=1, element="FIELD")
    run.app.cfg["dictionary_path"] = str(tmp_path / "dictionary.txt")
    run.say("Deploy it on Versaul.")
    [(element, pasted, on_learn)] = watched
    assert element == "FIELD" and pasted == "Deploy it on Versaul."
    on_learn("Versaul", "Vercel")  # what the watch reports after your edit
    assert run.app.cfg["corrections"]["versaul"] == "Vercel"
    assert (tmp_path / "dictionary.txt").read_text() == "Vercel\n"
    run.say("Ship it on Versaul.")
    assert run.pasted[-1] == "Ship it on Vercel."


def test_a_real_word_learned_from_an_edit_is_never_rewritten(
    run, monkeypatch, tmp_path
):
    monkeypatch.setattr(pipeline, "save_config", lambda cfg: None)
    run.app.cfg["dictionary_path"] = str(tmp_path / "dictionary.txt")
    run.app._learned_from_edit("versal", "Vercel")  # "versal" is an English word
    assert "versal" not in run.app.cfg["corrections"]
    assert (tmp_path / "dictionary.txt").read_text() == "Vercel\n"


def test_edits_are_not_watched_when_turned_off(run, monkeypatch):
    monkeypatch.setattr(
        pipeline.learn,
        "EditWatch",
        lambda *a: (_ for _ in ()).throw(AssertionError("watched")),
    )
    run.app.cfg["learn_from_edits"] = False
    run.app._target_focus = pipeline.focus.Focus(pid=1, element="FIELD")
    run.say("Hello there.")
    assert run.pasted == ["Hello there."]
