# Architecture

HushType is a menu bar app written in Python. `hushtype/app.py`
(`HushTypeApp`, built on `rumps`) is the orchestrator: startup, the hotkey,
recording, the job queue, the icon and the overlay. It is assembled from two
mixins in their own files: `pipeline.py` (`PipelineMixin`, from audio to
pasted text) and `menu.py` (`MenuMixin`, the menu bar and the actions the
window calls). `runtime.py` holds the shared log, notification and main
thread helpers. Almost every other module is small, pure and unit tested on
its own.

The Python package is `hushtype`. Data lives in
`~/Library/Application Support/HushType/` (versions before 1.1 used
`~/.flowlocal/`, which is moved there once on first launch).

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
- **Processing.** One job worker transcribes recordings in order. A new
  recording can start while an earlier one is still processing; each job
  carries its own `Target` (app, focus and on-screen context captured when
  its recording started), and progress text never covers a newer
  recording's overlay.
- **UI.** AppKit is not thread safe. Every icon, overlay and notification
  change hops to the main thread with `AppHelper.callAfter`; `runtime.on_main` does
  the same and waits for a result (used by the chooser dialog). `rumps.Timer`
  callbacks run on the main loop, so they start a thread before any network
  work.
- **Watchdogs.** Every 2 seconds the event tap is checked and re-armed (macOS
  disables taps on permission changes) and the physical key state is
  re-read, so a missed key release can never leave recording on. If a step
  runs too long, every thread's stack is written to the log.

## Dictation pipeline

`PipelineMixin._process_inner` (`pipeline.py`), in order:

1. **Guards** (`guards.py`): drop recordings that are too short or truly
   silent, boost quiet audio to a normal level, and drop typical Whisper
   hallucinations ("thank you") on low energy audio.
2. **Transcription** (`transcriber.py`): `mlx-whisper`, single pass
   decoding. The `initial_prompt` holds distinctive words read from the
   screen (`context.py`) followed by the user's dictionary, which goes last
   because Whisper keeps only the last ~220 prompt tokens. The prompt is
   written as one plain spoken sentence: a labelled list was sometimes echoed
   back instead of the speech, and if an echo or a one word loop still comes
   out, the audio is transcribed again without the prompt. Models:
   large-v3-turbo (accurate), whisper-small (fast mode, and translate,
   because turbo cannot translate).
3. **Fixes:** spoken self-corrections ("no wait") are applied by the local
   model only when a correction phrase was said, and only if the answer
   kept to the speaker's words (`edits.py`). Then rule based filler removal
   and the `corrections` map (`cleanup.py`), then `context.snap` gives near
   misses of screen and dictionary terms their exact spelling.
4. **Command Mode** (`edits.py`): if an editable selection existed when
   recording started and the transcript is an editing instruction, the
   selection is rewritten and pasted over itself.
5. **Routing**, first match wins:
   - "paste saved ..." (`snippets.py`): hybrid search over saved recordings
     (Ollama embeddings cached in `snippets/index.json`, plus keyword
     overlap). A clear winner is pasted; otherwise `chooser.py` shows the
     top 3.
   - "... save this" / "save as <name>": stored as a folder with
     `snippet.md` and `audio.wav`. Never pasted.
   - "note to self ..." (phrase matched by `notes.py`): polished, tagged by
     `classify.py`, kept in history.
     Never pasted.
   - "... format it for <platform>" (`formatter.py`): rewritten by the
     larger local model and copied to the clipboard. Never pasted.
   - Otherwise: an optional trailing "and send" is stripped
     (`commands.py`), optional AI polish applies a tone for the frontmost app
     (`frontapp.py`), and the text is pasted (`paster.py`: clipboard plus
     simulated ⌘V, old clipboard restored afterwards), then Enter if asked.
6. **Safety net:** history is written before pasting. If the focused field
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
~/Library/Application Support/HushType/
  config.json        settings (shallow merged over config.DEFAULTS)
  dictionary.txt     terms for Whisper, one per line
  history.jsonl      last 500 dictations
  recordings/        last 5 recordings (WAV), for "transcribe again"
  snippets/          saved recordings, one folder each, plus index.json
```

`config.DEFAULTS` is the single source of truth for options. A nested dict
saved by the user (such as `format_profiles`) replaces the default one
entirely.

## App bundle and permissions

`scripts/make_app.sh` builds its own Python interpreter into the bundle
behind a small C launcher, so macOS attributes Microphone, Input Monitoring
and Accessibility to HushType rather than to Python. The bundle is self
contained: it holds the Python framework and standard library, the libraries
from `.venv`, the Homebrew libraries they link to (relinked to load from the
bundle) and the `hushtype` package, all signed with the hardened runtime. The
interpreter, `HushType-python`, is built from `scripts/hushtype_python.c`: it
embeds Python in isolated mode, starts from a fixed environment (a system only
`PATH`), and runs only the app, or the audio helper (`--audio-helper <fd>`)
when the socket it is given was created by HushType itself (checked by audit
token, which a process that turns itself into HushType cannot fake). Any other
command is refused, so other programs cannot use it to run their code with
HushType's permissions. For the same reason nothing in the app may start
multiprocessing processes (tqdm gets a thread lock in `transcriber.py`), and
system programs are run by absolute path. Code edits take effect after
building again.

The bundle belongs to your user account. To stop programs running as you from
changing it, you can make it owned by the system after each build:
`sudo chown -R root:wheel /Applications/HushType.app`. The next build then
needs `sudo rm -rf /Applications/HushType.app` first. The launcher rotates the log at 5 MB.
`permissions.py` and `board.py` check permissions and show the permission
window. `autostart.py` writes the LaunchAgent for "Start at login". The entry
point `__main__.py` moves pre 1.1 data once, then starts `app.main`.

## The HushType window

`window.py` shows `resources/ui/index.html` in a WKWebView: Home (stats from
`stats.py` and recent history), Dictionary, Style, Settings and Getting
started. The page is local only (a strict Content Security Policy, and
navigation limited to the file), sets all data as text, and talks to the
app through one script message handler. `build_state` assembles everything
the page shows; each message is validated and applied through
`MenuMixin.set_option` (`menu.py`) or a small app method, then fresh state is sent
back.

## Style and learning

`style.py` maps the target app (name, bundle id, window title) to a
category and applies the chosen style by rules before pasting; the style
also sets the AI polish tone. `learn.py` watches a pasted field for up to 30
seconds and learns word-for-word swaps to names (similar spelling or the
same Soundex code), only when the user typed during the watch
(`hotkey.keystroke_count`). A learned misheard non-word becomes a
correction; a real word only adds the name to the dictionary. `vocab.py`
parses "add ... to the dictionary" voice commands.

## Screen context

`context.capture` reads, through Accessibility, the focused window's title,
the last 4000 characters of the focused field, and the selection when the
field is editable. Electron apps are asked to expose their text with
`AXManualAccessibility`. When the focused field is short (a chat box or a
browser), the visible page text is read from the window's `AXWebArea`
within 800 nodes and half a second. Words that are CamelCase, contain digits or
separators, or are not in the system word list (`/usr/share/dict/words`,
with simple plural and tense forms) become hints. The text is held only by
that dictation's `Target` and is never logged or stored.

## Tests

`pytest` runs the fast suite; `pytest -m slow` runs real Whisper inference.
Tests never use the network, Ollama, the microphone or the clipboard: they
inject fakes (monkeypatched `_post_json`,
`tests/fake_streams.py` for audio, and the fake app in
`tests/test_app_flow.py`).
