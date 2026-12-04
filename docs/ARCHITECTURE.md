# Architecture

HushType is a menu bar app written in Python. `flowlocal/app.py`
(`FlowLocalApp`, built on `rumps`) orchestrates everything; almost every
other module is small, pure and unit tested on its own.

The Python package is called `flowlocal` and settings live in
`~/.flowlocal/` for historical reasons; the product name is HushType.

## Threading model

This is the part that is easy to get wrong.

- **Hotkey.** A listen only Quartz `CGEventTap` on the main run loop
  (`hotkey.py`). Press, release and double tap logic is pure code in
  `tapstate.py`. The tap callback must never block, so it only puts an action
  on a queue. (pynput was dropped because it crashes inside an app bundle.)
- **Action worker.** One background thread runs hotkey actions in order:
  start recording, stop, transcribe the last recording again.
- **Microphone.** Runs in a helper process (`recorder.py`). CoreAudio can
  deadlock on device changes, and PortAudio reads the device list only once
  per process, so a hung or failing helper is killed and respawned.
- **Processing.** Each dictation is processed on its own thread.
- **UI.** AppKit is not thread safe. Every icon, overlay and notification
  change hops to the main thread with `AppHelper.callAfter`; `_on_main` does
  the same and waits for a result (used by the chooser dialog). `rumps.Timer`
  callbacks run on the main loop, so they start a thread before any network
  work.
- **Watchdogs.** Every 2 seconds the event tap is checked and re-armed (macOS
  disables taps on permission changes) and the physical key state is
  re-read, so a missed key release can never leave recording on. If a step
  runs too long, every thread's stack is written to the log.

## Dictation pipeline

`FlowLocalApp._process_inner`, in order:

1. **Guards** (`guards.py`): drop recordings that are too short or truly
   silent, boost quiet audio to a normal level, and drop typical Whisper
   hallucinations ("thank you") on low energy audio.
2. **Transcription** (`transcriber.py`): `mlx-whisper`, single pass
   decoding, with the user's dictionary passed as `initial_prompt`. Models:
   large-v3-turbo (accurate), whisper-small (fast mode, and translate,
   because turbo cannot translate).
3. **Cleanup** (`cleanup.py`): rule based filler removal, then the user's
   `corrections` map.
4. **Routing**, first match wins:
   - "paste saved ..." (`snippets.py`): hybrid search over saved recordings
     (Ollama embeddings cached in `snippets/index.json`, plus keyword
     overlap). A clear winner is pasted; otherwise `chooser.py` shows the
     top 3.
   - "... save this" / "save as <name>": stored as a folder with
     `snippet.md` and `audio.wav`. Never pasted.
   - "note to self ...": polished, tagged by `classify.py`, kept in history
     or synced. Never pasted.
   - "... format it for <platform>" (`formatter.py`): rewritten by the
     larger local model and copied to the clipboard. Never pasted.
   - Otherwise: an optional trailing "and send" is stripped
     (`commands.py`), optional AI polish applies a tone for the frontmost app
     (`frontapp.py`), and the text is pasted (`paster.py`: clipboard plus
     simulated ⌘V, old clipboard restored afterwards), then Enter if asked.
5. **Safety net:** history is written before pasting. If the focused field
   changed during transcription (`focus.py`) or anything fails, the text is
   put on the clipboard instead of being pasted somewhere unexpected.

## Local models

All LLM calls go to Ollama at `localhost:11434` through one helper
(`polish._post_json`). The small `qwen2.5:1.5b` handles work in the paste
path (polish, tags, titles) because it is fast; `qwen2.5:3b` handles
platform formatting, which is off the paste path and needs fidelity. Every
LLM feature degrades gracefully when Ollama is not running.

## Storage

```
~/.flowlocal/
  config.json        settings (shallow merged over config.DEFAULTS)
  dictionary.txt     terms for Whisper, one per line
  history.jsonl      last 500 dictations
  recordings/        last 5 recordings (WAV), for "transcribe again"
  snippets/          saved recordings, one folder each, plus index.json
  secrets.json       only if cloud sync is set up
  outbox.jsonl       rows waiting to sync
```

`config.DEFAULTS` is the single source of truth for options. A nested dict
saved by the user (such as `format_profiles`) replaces the default one
entirely.

## Optional cloud sync

`sync.py` keeps an offline first JSONL outbox, flushed every 30 seconds to
Supabase's REST API. Network and 5xx errors stop the flush and keep order;
4xx rows move to a dead letter file so one bad row cannot block the queue.
`dictsync.py` syncs the dictionary both ways every 5 minutes. The schema is
in `supabase/schema.sql`; the dashboard is a Next.js app in `dashboard/`.

## App bundle and permissions

`scripts/make_app.sh` copies the real framework Python binary into the
bundle behind a small C launcher, so macOS attributes Microphone, Input
Monitoring and Accessibility to HushType rather than to Python. The
bundle points `PYTHONPATH` at the repo's `.venv` and runs the repo's code, so
edits take effect on relaunch. The launcher rotates the log at 5 MB.
`permissions.py` and `board.py` check permissions and show the permission
window.

## Tests

`pytest` runs the fast suite; `pytest -m slow` runs real Whisper inference.
Tests never use the network, Ollama, the microphone or the clipboard: they
inject fakes (`sync.flush(..., post=...)`, monkeypatched `_post_json`,
`tests/fake_streams.py` for audio, and the fake app in
`tests/test_app_flow.py`).
