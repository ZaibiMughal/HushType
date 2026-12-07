# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A local macOS (Apple Silicon) dictation app, a free Wispr Flow alternative. Hold Right-Option, speak (any of Whisper's ~100 languages, auto detected or picked in the Language menu), release: the transcript is cleaned and pasted at the cursor. Transcription runs on-device with `mlx-whisper`; optional rewriting uses a local Ollama server. There is also a Next.js dashboard in `dashboard/` backed by Supabase.

Naming: the Python package is `flowlocal` and config lives in `~/.flowlocal/`, but the user-facing app name is **HushType** (bundle `/Applications/HushType.app`, default bundle id `com.hushtype.app`, overridable with `BUNDLE_ID`, log prefix `[hushtype]`). The repo is public (MIT): never put personal names, client names, keys or local paths in code, tests or docs. Human-facing docs: `README.md`, `CONTRIBUTING.md`, `docs/ARCHITECTURE.md`.

## Commands

Python app (Python 3.13 venv at `.venv`):

```
./scripts/setup.sh                      # first time: checks Mac, creates .venv, builds the app
source .venv/bin/activate
pip install -r requirements-dev.txt     # pytest
pytest                                   # fast suite (pytest.ini excludes slow by default)
pytest -m slow                           # real Whisper inference (tests/test_transcriber.py, downloads model)
pytest tests/test_formatter.py::test_format_it_for_whatsapp   # single test
./run.sh                                 # run from terminal (python -m flowlocal)
./scripts/make_app.sh                    # build and sign /Applications/HushType.app (BUNDLE_ID=... to override)
python scripts/make_icons.py             # regenerate icons
python scripts/benchmark.py              # transcription latency benchmark
```

Runtime logs from the bundled app go to `~/Library/Logs/HushType.log`.

Dashboard (`dashboard/`): `npm run dev`, `npm run build`, `npm run lint`. It uses Next.js 16 / React 19, which has breaking changes versus older Next.js (for example, auth gating lives in `proxy.ts`, not `middleware.ts`). Read the guides in `dashboard/node_modules/next/dist/docs/` before writing dashboard code, per `dashboard/AGENTS.md`.

## Architecture

`flowlocal/app.py` (`FlowLocalApp`, a `rumps` menu-bar app) is the orchestrator; most other modules are small, pure, and unit tested in isolation.

**Threading model.** The hotkey is a listen-only Quartz `CGEventTap` on the main run loop (`hotkey.py`; pynput was abandoned because it crashes inside an app bundle). The press/release/double-tap state machine is pure logic in `tapstate.py`. Recordings are queued to one job worker (`_job_loop`), so a new recording can start while the previous one is processed; each job carries a `Target` (app, focus, on-screen context captured at record start). Pipeline progress uses `_status`, which never covers a newer recording's overlay; all UI changes (icon, overlay) must hop to the main thread via `AppHelper.callAfter`. `rumps.Timer` callbacks fire on the main loop, so they must spawn a thread before doing network work. A 10s watchdog re-arms the event tap, since macOS kills taps on permission changes.

**Dictation pipeline** (`FlowLocalApp._process`), in order:
1. `guards`: drop too-short or silent audio, and drop known Whisper hallucinations ("thank you", etc.) on low-energy audio.
2. `transcriber`: `mlx_whisper` with single-pass decoding and an `initial_prompt` of screen hints (`context.py`: distinctive words from the focused window title and field, via Accessibility, never stored or logged) followed by the dictionary glossary (last, because Whisper keeps only the last ~220 prompt tokens). Model choice: accurate (`large-v3-turbo`), fast mode, or translate mode (`whisper-small`, because turbo cannot translate).
3. `vocab.extract_add_word` first: "add Vercel to the dictionary, spelled V E R C E L" is an action (adds the word, and the misheard form as a correction), never pasted. Then `edits.fix_self_corrections` ("no wait", only when a correction phrase was spoken; the LLM answer is used only if it adds no words), `cleanup.clean` (rule-based filler removal), `cleanup.apply_corrections` (`corrections` map), then `context.snap` (near misses of screen and dictionary terms get their exact spelling). If an editable selection existed at record start and `edits.is_edit_instruction`, Command Mode rewrites the selection and pastes over it instead of routing.
4. Routing, first match wins:
   - `snippets` recall ("paste saved <description>"): hybrid search (Ollama `nomic-embed-text` vectors cached in `snippets/index.json`, plus keyword overlap) over saved recordings. A confident match is pasted; otherwise `chooser.ask` (NSAlert on the main thread via `_on_main`) lists the top 3.
   - `snippets.extract_save` ("... Save this." / "... Save as <name>."): titled by `classify_model`, stored as a folder with `snippet.md` + `audio.wav` under `~/.flowlocal/snippets/`. Never pasted.
   - `notes.extract_note` ("note to self ..."): polish, tag with `classify`, enqueue to Supabase. Never pasted.
   - `formatter.extract_format_target` ("... format it for WhatsApp", or an early "this ticket is for ..." declaration that implies Linear): rewritten by the larger `format_model` and copied to the clipboard only. Never pasted.
   - Otherwise `commands.extract_command` strips a trailing submit phrase, the app is mapped to a category (`style.category_for` + `app_categories`), optional `polish` uses that category's tone, `style.apply` reshapes the text (formal, casual, very casual per `styles`), then `paster.paste_text` (clipboard + simulated Cmd+V, old clipboard restored after a delay) and optionally Enter.
5. `history` appends to `~/.flowlocal/history.jsonl`, `stats.record` adds counts (never text) to `stats.json`, `sync.enqueue` queues the row for the cloud, and `learn.EditWatch` watches the pasted field to learn names the user corrects (only with keystrokes during the watch).

**LLM roles** (all via Ollama at `localhost:11434`, shared `_post_json` in `polish.py`): `polish_model` and `classify_model` use `qwen2.5:1.5b` because they sit in the paste path; `format_model` uses `qwen2.5:3b` because formatting is off the paste path and needs fidelity. `polish` silently falls back to the input text on failure; `format_text` raises `FormatError` and the app copies the raw text instead. Prompt quality work (anti-fluff rules, no invented numbers, ticket templates) lives in `formatter._PROMPT` and the `format_profiles` prompts in `config.py`.

**Window.** `window.py` hosts the local page `resources/ui/index.html` (Home, Dictionary, Style, Settings, Getting started) in a WKWebView; page messages are validated in `MainWindow.handle` and applied through `FlowLocalApp.set_option` (which keeps menu checkmarks in step) or small app methods. Never set page data with innerHTML, and never load remote content.

**Config.** `config.DEFAULTS` is the single source of truth; `~/.flowlocal/config.json` is shallow-merged over it (a user-saved nested dict like `format_profiles` fully replaces the default one). Menu toggles write back via `save_config`.

**Cloud sync** (optional; enabled when `~/.flowlocal/secrets.json` holds a Supabase URL and service_role key):
- `sync.py`: offline-first JSONL outbox (`~/.flowlocal/outbox.jsonl`) flushed every 30s by `SyncWorker` to PostgREST. Network or 5xx errors stop the flush and preserve order; 4xx rows go to `outbox.dead.jsonl` so one bad row cannot wedge the queue. Tables: `dictations`, `notes`.
- `dictsync.py`: two-way sync of `dictionary.txt` with the `dictionary` table every 5 minutes. Local diffs against `dictionary.snapshot` are pushed first, then the remote is pulled as truth.

**macOS permissions / app bundle.** `scripts/make_app.sh` embeds the real framework Python binary (not the venv stub) behind a small C launcher, so TCC attributes Microphone, Input Monitoring, and Accessibility to HushType rather than `python3.13`. The bundle points `PYTHONPATH` at the repo's `.venv` site-packages and `chdir`s into the repo, so code edits take effect on relaunch without rebuilding. `permissions.py` and `board.py` handle checking and the permission UI.

## Testing conventions

Tests avoid real network and Ollama by injecting fakes: `sync.flush(..., post=...)`, `dictsync.sync_dictionary(..., req=...)`, and monkeypatching `polish._post_json` (and `edits._post_json`, which the app flow tests fake by default so no test reaches Ollama). Path-taking functions accept explicit paths so tests use `tmp_path` instead of `~/.flowlocal`. Formatter and cleanup changes are usually driven by real dictation phrasings, so add the exact phrasing as a test case.

## Design docs

`docs/superpowers/specs/2026-07-24-flowlocal-design.md` and `docs/superpowers/plans/2026-07-24-flowlocal.md` hold the original v1 design and plan (the app has since grown: notes, sync, dashboard, formatting).
