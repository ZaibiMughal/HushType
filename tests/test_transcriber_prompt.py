"""Prompt handling in Transcriber, with mlx_whisper faked (no model)."""

import numpy as np

from hushtype import transcriber


def _fake(outputs, calls):
    def run(audio, **kw):
        calls.append(kw["initial_prompt"])
        return {"text": outputs[len(calls) - 1]}

    return run


def _transcriber(tmp_path):
    d = tmp_path / "dict.txt"
    d.write_text("Vercel\n")
    return transcriber.Transcriber("model", "en", str(d))


def test_echoed_prompt_runs_again_without_it(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        transcriber.mlx_whisper,
        "transcribe",
        _fake(
            [" Glossary, Vercel, Vercel, Vercel, Vercel", " Deploy to Vercel."], calls
        ),
    )
    t = _transcriber(tmp_path)
    assert (
        t.transcribe(np.zeros(16000, np.float32), ("Supabase",)) == "Deploy to Vercel."
    )
    assert calls == ["Hello. I use Supabase, Vercel. Okay, let's go.", None]
    assert t.retried


def test_normal_transcript_runs_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        transcriber.mlx_whisper, "transcribe", _fake([" Deploy to Vercel."], calls)
    )
    t = _transcriber(tmp_path)
    assert t.transcribe(np.zeros(16000, np.float32)) == "Deploy to Vercel."
    assert len(calls) == 1
    assert not t.retried
