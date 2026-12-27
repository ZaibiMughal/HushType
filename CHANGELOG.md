# Changelog

All notable changes to HushType are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Home can list your dictations from the last 24 hours, 7, 14 or 30 days,
  grouped by day. Pick the span next to the list or in Settings.
- History is kept only for that span (7 days for new installs; it used to
  be the last 500 dictations). After updating nothing is deleted by age:
  HushType keeps your last 500 dictations as before and Home lists 30 days,
  until you pick a span in Settings. Picking one, or a shorter one later,
  says how many older dictations it would delete and asks first.
- **Clear history** in Settings deletes every dictation after asking. Your
  dictionary, settings and saved recordings stay.
- **Copy a recent dictation** in the menu bar: your last 5 dictations, newest
  first. Click one to copy all of it again. When a newer dictation is copied
  over one still on your clipboard, the bubble says the one before is in the
  menu bar, so a long dictation is never hard to get back. It replaces Copy
  last dictation.

### Changed

- A clearer status bubble. While you record it shows a pulsing red dot,
  "Recording", and bars that follow your real microphone level, so a wrong
  or muted microphone is visible at once. While HushType works it shows a
  spinner with the current step (Transcribing, Fixing, Polishing). With
  Reduce Motion on, the dot does not pulse and the bars do not glide.

## [1.2.0] - 2026-12-17

### Added

- A new logo: the Hexspire hexagon with a voice waveform. It is the app
  icon, and appears in the HushType window, on the project page and in the
  README. The menu bar keeps the microphone, which reads better at its
  small size.
- A Disk space section in the README and on the project page: what HushType
  stores, where, how big it is, why, and what you can remove.
- A project page at https://zaibimughal.github.io/HushType/ (GitHub Pages,
  served from `docs/`).

### Changed

- The app is now self contained: it carries its own copy of Python and every
  library, signed with the hardened runtime, and no longer runs code from the
  cloned folder or from Homebrew. Other programs that can write to those
  folders can no longer run code with the microphone, Input Monitoring and
  Accessibility permissions you gave HushType. The app is about 1.3 GB, and
  updating means running `./scripts/setup.sh` again after `git pull`.
- Every dependency, including the ones pulled in indirectly, is now pinned
  to an exact version and hash (`requirements.txt` is generated from
  `requirements.in`), and CI checks them for known vulnerabilities. This
  updates certifi, which dropped compromised certificate authorities used to
  check the model download, and urllib3, filelock and pip.
- Python 3.12 or newer is required. numpy 2.5 needs it, so installs with
  3.11 already failed; setup now says so clearly.

### Security

- The app's Python interpreter only runs HushType. Before, any program could
  start it with its own code and use HushType's microphone, Input Monitoring
  and Accessibility permissions. Its audio helper only starts for HushType
  itself, it ignores inherited environment variables and uses a fixed list
  of system folders to find programs.
- The app only loads libraries from inside itself: search paths pointing to
  Homebrew are removed, Python's library lookup and the audio library no
  longer search Homebrew, `~/lib` or `/usr/local/lib`, and the build stops if
  any binary would still load from outside the bundle.
- CI pins its GitHub Actions to exact commits, does not keep the checkout
  token on disk, runs Ruff's security rules on all code and checks the shell
  scripts with shellcheck.

### Fixed

- "Add Hexspire to a dictionary" and "to your dictionary" now add the word,
  like "to the dictionary" always did, instead of typing the sentence.
- On a new install, HushType now appears in System Settings, Input
  Monitoring by itself, with the macOS prompt, so there is no need to add it
  with the + button. The request now comes from the app itself rather than
  from its Python process.
- Dictating no longer wipes an image or file you had copied: everything on
  the clipboard is put back after pasting, not only text. It is also not put
  back over something you copied while the paste was happening, and pasted
  dictations are marked so clipboard history apps skip them.
- The backup notification path (used when macOS notifications are not
  available, for example when run from the terminal) no longer builds an
  AppleScript from the message text, so a quote in a saved recording's title
  can neither break it nor run a script.
- Settings sent by the HushType window are checked: only known hotkeys,
  languages Whisper knows, and on or off for switches are accepted.
- The Whisper models are downloaded at the exact version HushType was tested
  with, so a change to a model upstream never reaches you unreviewed. Once a
  model is downloaded, HushType no longer checks Hugging Face for updates
  each time it starts.
- Whisper sometimes typed its own hint list instead of what you said
  ("Glossary, Vercel, Vercel, Vercel..."), losing the start of the dictation
  and adding seconds of delay. The hints are now written as a plain sentence,
  which stopped the echo in testing, and if an echo or a word loop still
  appears, the recording is transcribed again without the hints.

## [1.1.0] - 2026-12-14

### Added

- Names spelled from the screen: the window title, the text around the
  cursor and the visible page in browsers become hints for Whisper, and near
  misses are snapped to the exact spelling, also by sound ("Versaul" becomes
  "Vercel"). Runs on the Mac without a language model; nothing is stored.
- Self corrections: "Tuesday, no wait, Wednesday" keeps only "Wednesday".
- Command Mode: select text and say what to do with it ("make this
  shorter"); the result is pasted over the selection.
- Learn from your edits: fix a name right after it is pasted and it is
  remembered.
- Add a word by voice: "add Vercel to the dictionary, spelled V E R C E L",
  or spell it first and say "add it to the dictionary". The misheard form
  becomes a correction.
- "Fix a word in the last dictation…" in the menu.
- The HushType window: Home (words, speaking speed, time saved, recent
  dictations), Dictionary, Style, Settings and a Getting started guide on
  first launch.
- Writing style per kind of app: formal, casual or very casual.
- Recording while the last recording is still being transcribed; dictations
  are pasted in order, each where it was recorded.
- A changelog, and a README with a comparison with other open source
  dictation apps and an honest limits section.

### Changed

- The Python package is now `hushtype`, and data lives in
  `~/Library/Application Support/HushType/`. Data in `~/.flowlocal/` is moved
  there once, on first launch, without overwriting anything.
- `app.py` is split into the orchestrator, `pipeline.py`, `menu.py` and
  `runtime.py`.
- Ruff lint and format checks run in CI next to the tests.
- pyobjc 13.1, numpy 2.5.5, pytest 9.2.0, and newer GitHub Actions.
- `setup.sh` skips Ollama models that are already installed and asks
  before downloading the others, so a first install stays short.

### Removed

- Cloud sync and the web dashboard. HushType is fully offline: the only
  network use is the one time model download and the optional local Ollama.

### Fixed

- The one time data move no longer skips when an empty HushType folder
  already exists.

## [1.0.0] - 2026-12-04

First public release.

### Added

- Hold a key, speak, release: text is transcribed on the Mac with Whisper
  large-v3-turbo on MLX and pasted at the cursor.
- About 100 languages with auto detect or a fixed language, fast mode, and
  translate to English.
- Hands free recording (double tap), "and send" to press Enter, filler word
  removal, a corrections list and a dictionary.
- Optional local AI through Ollama: polish, "format it for" WhatsApp, Gmail,
  Notion, Linear or LinkedIn, and notes to self.
- Saved recordings: "save this", then "paste saved …" finds one by meaning.
- Never loses words: if focus moved or pasting failed, the text goes to the
  clipboard and history; the last 5 recordings can be transcribed again.

[Unreleased]: https://github.com/ZaibiMughal/HushType/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/ZaibiMughal/HushType/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ZaibiMughal/HushType/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ZaibiMughal/HushType/releases/tag/v1.0.0
