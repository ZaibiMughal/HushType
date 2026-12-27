<p align="center"><img src="docs/logo.svg" width="96" alt="HushType logo"></p>

# HushType

[![tests](https://github.com/ZaibiMughal/HushType/actions/workflows/tests.yml/badge.svg)](https://github.com/ZaibiMughal/HushType/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/ZaibiMughal/HushType)](https://github.com/ZaibiMughal/HushType/releases/latest)
[![macOS 14+ on Apple Silicon](https://img.shields.io/badge/macOS-14%2B%20Apple%20Silicon-black?logo=apple)](#honest-limits)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](#install)
[![Speech on device](https://img.shields.io/badge/speech-on%20device-2ea44f)](#privacy)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Dictation for the Mac that spells the names on your screen, understands
"no wait", and learns the words you correct.** Hold a key, speak, let go:
clean text appears at your cursor. Everything runs on your Mac.

It is for people who write all day on a Mac (code, chat, email, tickets) and
want dictation that is free, private and gets their names right.

> Apple Silicon (M1 or newer) and macOS 14 Sonoma or newer only. You build
> it from source with one script; there is no download yet.

![HushType demo: hold Right Option, speak, and the text appears where you type](docs/demo.gif)

**Install** (details in [Install](#install)):

```bash
git clone https://github.com/ZaibiMughal/HushType.git
cd HushType
./scripts/setup.sh
```

[Project page](https://zaibimughal.github.io/HushType/) ·
[Latest release](https://github.com/ZaibiMughal/HushType/releases/latest) ·
[Changelog](CHANGELOG.md)

## What it's like to use

Hold **Right Option**, speak, and let go: your words appear where the
cursor is. Everything else is just words you add to what you say. Here is
each feature in a real moment.

**Names on your screen.** You are replying in a Slack thread about
Supabase. You say "the super base migration is done", and HushType types
"the Supabase migration is done", because it read the name from the window
in front of you. Nothing to say or set up; it happens on every dictation.

**Correcting yourself.** You are setting up a meeting and change your mind
mid sentence: "Let's meet Tuesday, no wait, Wednesday at 3". Only "Let's
meet Wednesday at 3" is typed. "Sorry, I mean", "actually make that" and
"scratch that" work too. (Needs Ollama.)

**Teaching it a word.** Your client's product is called Vercel and Whisper
keeps writing "Versal". Say once, on its own: "Add Vercel to the
dictionary, spelled V E R C E L". Nothing is typed; the word is saved and
spelled right from then on. Spelling first works as well: "When I say
versal, it is V E R C E L, not V E R S A L. Please add it to the
dictionary."

**Fixing a word after the fact.** A name came out wrong in the dictation
you just sent. Click the menu bar icon, choose **Fix a word in the last
dictation…**, type the word as it appeared, then what you meant. HushType
fixes it in every dictation from now on and puts the corrected text on your
clipboard. If you simply retype the name in place right after it is pasted,
it learns that too.

**Sending a message.** You are in a chat and want it gone in one go. End
with "and send": "Running five minutes late, start without me, and send".
The text is pasted, then Enter is pressed. "And submit" and "and press
enter" work too.

**Writing an email or a WhatsApp message.** You talk through what you want
to say, loosely, then end with "format it for Gmail" (or WhatsApp, Notion,
Linear, LinkedIn). HushType rewrites it for that place, with a greeting and
sign off for email, and copies it to your clipboard so you can check it
and press ⌘V. (Needs Ollama.)

**Editing text you already have.** You wrote a long paragraph and it needs
to be shorter. Select it, hold the key and say "make this shorter". The
selection is rewritten in place; ⌘Z undoes it. "Translate this to Urdu",
"fix the grammar" and "turn this into a bullet list" work the same way.
(Needs Ollama.)

**Saving something for later.** You are reading something and want to
talk about it later, but you are in the middle of other work. Hold the
key, say what you think, and end with "save this" (or "save as pricing
reply" to name it yourself). Nothing is typed; it is kept with a short
title. Next day, say "paste saved" and describe it in your own words, such
as "paste saved the reply about pricing", and it is pasted. If a few saved
items are close, you pick from the top three.

**A note to self.** An idea comes up while you are coding. Start with
"note to self" and say it. It is kept in your history (open it from the
menu) for as long as your dictations are kept, and never pasted into the
window you are in.

**Long dictation, hands free.** You want to think out loud for a few
minutes without holding a key. Double tap Right Option, talk as long as
you like, then tap it once more to finish. Press Esc at any time to throw
the recording away.

**Speaking another language, writing English.** You think faster in Urdu
but the message has to be in English. Turn on **Translate to English** in
the menu, speak Urdu, and English is pasted. (The first time, a smaller
0.5 GB model is downloaded for this.)

The reference tables in [Use](#use) list every command and menu item.

## How it works

- **Names.** When you start speaking, HushType reads the window title, the
  text around your cursor and the visible page in a browser, hands the
  distinctive words to Whisper as hints, then snaps near misses to the exact
  spelling. This is plain code on your Mac: no language model and no network.
- **Corrections.** The local model is asked only when you used a correction
  phrase, and its answer is thrown away if it adds a single word you did not
  say.
- **Safe pasting.** If you switch windows while it transcribes, HushType keeps
  the text on the clipboard and in history instead of guessing where to paste.
  You can start the next recording while the last one is still being
  transcribed.

It also does the basics: about 100 languages, filler word removal, a writing
style per kind of app (formal in email, casual in chats), and a window with
your stats, history, dictionary and settings.

![The HushType window, Settings page](docs/settings.png)

## How it compares

Other good open source dictation apps exist. This is what each project's own
README said in December 2026; check them for the current state.

| | HushType | [Handy](https://github.com/cjpais/Handy) | [FreeFlow](https://github.com/zachlatta/freeflow) | [OpenWhispr](https://github.com/OpenWhispr/openwhispr) | [VoiceInk](https://github.com/Beingpax/VoiceInk) |
|---|---|---|---|---|---|
| Platforms | macOS (Apple Silicon) | macOS, Windows, Linux | macOS | macOS, Windows, Linux | macOS 15+ |
| Speech recognition | On device | On device | Cloud API (Groq) by default, local server optional | On device or cloud, your choice | On device |
| Spelling from screen context | On device, no language model | | Through the configured language model | | "Context aware" AI |
| Edit selected text by voice | Local model (Ollama) | | Edit Mode | Assistant hotkey | |
| Download | Build from source | Yes | Yes | Yes | Paid license, free trial |
| Licence | MIT | MIT | MIT | MIT | GPL v3 |

A blank cell means the README did not mention it. Pick Handy for Windows or
Linux, OpenWhispr for meeting notes, and HushType if you want the fixes
above with nothing leaving your Mac, in a small Python codebase you can
read in an afternoon.

## Honest limits

- **Apple Silicon and macOS 14+ only.** MLX, which runs Whisper on the Mac's
  GPU, needs both.
- **Install from source.** You need git and Python 3.12+. The setup script
  builds a self contained app on your Mac (see [Install](#install)).
- **About 4.5 GB free disk:** the app, its setup folder and the speech model
  (see [Disk space](#disk-space)).
- **The smart rewrites need Ollama.** Self corrections, Command Mode, AI
  polish and formatting use small local models (Qwen 2.5). Without Ollama
  dictation works fully and those features step aside. Read Command Mode
  results before sending text someone else wrote (see [Command Mode](#command-mode)).
- **Voice commands are English** by default. You can add phrases in your
  language in the settings file (see [Languages](#languages)).

## Privacy

- Speech is transcribed on your Mac. Audio is never uploaded.
- The optional AI features use [Ollama](https://ollama.com), which also runs
  locally.
- The network is used only to download the speech model, once. HushType has
  no account, no cloud and no telemetry.
- To spell names right, HushType reads the focused window's title and the
  text near your cursor when you start a recording. That text stays in
  memory for that one dictation and is never saved, logged or sent anywhere.
  Turn it off in **Settings**, "Spell names from the screen".
- "Learn from my edits" reads the field you dictated into for up to 30
  seconds after pasting, only to spot a name you corrected. It counts key
  presses (never which keys) so it only learns changes you typed. Stats keep
  daily word counts only, never text.
- Your dictations are kept only as long as Home lists them: the last 24
  hours, 7, 14 or 30 days (7 by default, in **Settings**, "Dictations on
  Home"). Older ones are deleted, and a shorter span asks before it deletes
  anything. If you updated from 1.2.0 or earlier, HushType keeps your last
  500 dictations as before until you pick a span. **Clear history** in
  Settings deletes all of them at once.
- Everything HushType stores is in `~/Library/Application Support/HushType/`
  (settings, your dictation history, the last 5 recordings, saved
  recordings). The log at
  `~/Library/Logs/HushType.log` records timings and sizes, never your words.

## Install

You need an Apple Silicon Mac on macOS 14 or newer, git, and Python 3.12 or
newer from [python.org](https://www.python.org/downloads/macos/) or Homebrew
(`brew install python@3.13`). Then run the three commands at the
[top of this page](#hushtype).

The script checks your Mac, installs dependencies into `.venv`, offers to
download the Ollama models if Ollama is installed, and builds
`/Applications/HushType.app` on your Mac (so macOS shows no download
warning). From clone to first dictation takes about 5 minutes on a typical
connection, most of it downloading; the optional Ollama models add a few
more. The app is self contained: it carries its own copy of Python and the
code, signed so nothing outside it can change what runs with your
permissions. To update, run `git pull` and `./scripts/setup.sh` again in the
cloned folder.

**First launch.** Open HushType from Applications. A microphone icon
appears in the menu bar and a short Getting started guide opens. The first
launch downloads the Whisper model (about 1.5 GB) and asks for three
permissions in System Settings, Privacy & Security:

1. **Microphone**, to hear you.
2. **Input Monitoring**, to notice the hotkey.
3. **Accessibility**, to paste the text at your cursor and read names on
   screen.

Use **Permissions…** in the menu any time to see which are missing. When the
menu bar icon stops showing the busy state, hold Right Option and speak.

### Disk space

Measured on an M series Mac with HushType 1.2. You need about 4.5 GB free.

| What | Where | Size | Why | Can you remove it? |
|---|---|---|---|---|
| The app | `/Applications/HushType.app` | 1.3 GB | It carries its own Python and every library (MLX, numpy and the rest), signed with the hardened runtime, so no other program can change the code that runs with your microphone, Input Monitoring and Accessibility permissions. | Only to uninstall. |
| The setup folder | `.venv` in the cloned folder | 1.4 GB | The Python environment `setup.sh` builds the app from. It is reused when you update. | Yes, the app does not use it. `setup.sh` creates it again on your next update, which downloads the libraries again. |
| The speech model | `~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-turbo` | 1.5 GB | Whisper large v3 turbo for Apple's MLX, downloaded once on first launch. After that everything runs offline. | No, HushType needs it. If deleted, it is downloaded again on the next launch. |
| The small speech model | `~/.cache/huggingface/hub/models--mlx-community--whisper-small-mlx` | 0.5 GB | Used by Fast mode and Translate to English, downloaded the first time you turn one of them on. | Yes, if you use neither mode. |
| Ollama models (optional) | Ollama's folder, `~/.ollama/models` | 3.2 GB in total: `qwen2.5:1.5b` 1.0 GB, `qwen2.5:3b` 1.9 GB, `nomic-embed-text` 0.3 GB | "No wait" corrections, Command Mode, AI polish, formatting and search by meaning. | Yes. Dictation works fully without them. |

## Use

| Do this | Result |
|---|---|
| Hold **Right Option**, speak, release | Text is pasted at your cursor |
| **Double tap** Right Option | Hands free recording; tap once more to finish |
| **Esc** while recording | Cancel |
| End with **"and send"**, "and submit" or "and press enter" | Pastes, then presses Enter |
| Start with **"note to self"** | Keeps a note instead of pasting |
| End with **"format it for WhatsApp"** (or Gmail, Notion, Linear, LinkedIn) | Rewritten for that platform and copied to the clipboard |
| End with **"save this"** or **"save as pricing reply"** | Saved for later instead of pasted |
| Start with **"paste saved"** and describe it | Finds a saved recording and pastes it |
| **Select text**, then say "make this shorter" (or rewrite, translate, summarize, turn this into ...) | Command Mode: the selection is rewritten in place |
| Say **"no wait"**, "sorry, I mean", "actually make that" or "scratch that" | Only the corrected version is kept |
| Say **"add Vercel to the dictionary, spelled V E R C E L"** | Adds the word to your dictionary instead of typing anything. Spelling is optional; if Whisper heard the word wrong, that mistake is fixed from then on. Spelling first works too: "when I say versal, it is V E R C E L. Add it to the dictionary." |

A small pill at the top of the screen shows Recording and Transcribing, and
the menu bar icon mirrors it.

### Menu

- **Open HushType:** the HushType window. **Home** shows your stats and
  your dictations by day (last 24 hours, 7, 14 or 30 days), **Dictionary** your words and corrections, **Style**
  how text reads in each kind of app, **Settings** every common option.
- **Settings…** opens the same window on Settings, and **Getting started**
  shows the first-run guide again.
- **Fast mode (smaller model):** much quicker, best for English. Turn it off
  for other languages and for names.
- **Translate to English:** speak any language, English is pasted.
- **AI polish (Ollama):** rewrites the transcript into clear prose, in a tone
  that fits the app you are typing in.
- **Cleanup filler words:** instant rule based removal of "um", "uh" and
  repeated words.
- **Language:** auto detect, or force one language (see below).
- **Hotkey:** Right Option, Left Option, Right Command, Right Control or Fn.
  If you pick Fn, set System Settings, Keyboard, "Press 🌐 key to" to
  "Do Nothing" so macOS does not open its own emoji picker or dictation.
- **Edit dictionary:** names and terms Whisper should spell your way, one per
  line, or say "add <word> to the dictionary" and spell it. Near misses and
  sound-alikes are fixed too ("super base" becomes "Supabase", "Versaul"
  becomes "Vercel").
- **Copy a recent dictation:** your last 5 dictations, newest first, with
  the date, time and start of each. Click one to put all of it back on your
  clipboard, for example when a newer copied dictation replaced one you had
  not pasted yet. The menu shows the start of your dictations, so keep that
  in mind when you share your screen.
- **Transcribe last recording again:** recovery when something went wrong.
- **Fix a word in the last dictation…:** type the word that came out wrong
  and what you meant. HushType fixes it in every dictation from then on (and
  puts the fixed text on your clipboard), so it learns your accent and your
  words over time.
- **Open history** and **Open saved recordings.**
- **Edit settings file:** every option, see [Settings](#settings).
- **Start at login.**

## Languages

HushType uses Whisper large-v3-turbo, which was trained on about 100
languages. Quality depends on how much training audio a language had:

| Quality | Languages (examples) |
|---|---|
| Excellent | English, Spanish, French, German, Italian, Portuguese, Dutch, Japanese, Chinese, Korean, Russian, Turkish, Polish |
| Good | Urdu, Hindi, Arabic, Persian, Indonesian, Vietnamese, Ukrainian, Greek, Hebrew, Thai |
| Usable | Bengali, Punjabi, Tamil, Telugu, Marathi, Swahili and many more |

**Auto detect or pick one?** Auto detect is convenient but decides per
dictation, and similar sounding languages can be confused. Urdu and Hindi are
the classic case: they sound almost the same, so auto detect may write Urdu
speech in Hindi (Devanagari) script or the reverse. If you speak one language
most of the time, pick it under **Language**; that also fixes the script.
Languages that are not in the menu are under **Language, Other language…**
(type a code such as `it`, `ko`, `fa`).

**Mixed speech** (for example English with Urdu) works best on auto detect
with Fast mode off. Romanised writing (Urdu or Hindi in Latin letters) is not
something Whisper can be told to produce.

**Better accuracy for a hard language:** the full large model is slower but
more accurate than turbo for lower resource languages. Set
`"model": "mlx-community/whisper-large-v3-mlx"` in the settings file.

**Voice commands in your language.** Command phrases are plain lists in the
settings file, so you can add your own next to the English ones, written the
way Whisper writes them (in your language's script):

```json
"submit_phrases": ["and send", "y enviar"],
"notes_phrases": ["note to self", "nota para mí"],
"save_phrases": ["save this", "guarda esto"],
"recall_phrases": ["paste saved", "pega lo guardado"]
```

The AI features (polish, formatting, titles) run on small Qwen models, which
handle major languages well and smaller languages less reliably. They keep
your text in the language and script you spoke.

## Optional AI features (Ollama)

Install [Ollama](https://ollama.com), then run `./scripts/setup.sh` again or
pull the models yourself:

```bash
ollama pull qwen2.5:1.5b      # polish, note tags, saved recording titles (fast)
ollama pull qwen2.5:3b        # formatting, "no wait" corrections, Command Mode
ollama pull nomic-embed-text  # search saved recordings by meaning
```

Without Ollama, dictation works fully. Polish is skipped, formatting copies
the raw text, self-corrections are left as spoken, Command Mode tells you it
needs Ollama (it never pastes your instruction over the selection), and saved
recording search matches words instead of meaning.

### Command Mode

Select some text in any app where you can type, hold the hotkey and say what
to do with it: "make this more formal", "shorten it", "fix the grammar",
"translate this to Urdu", "turn this into a bullet list". The local model
rewrites the selection and pastes the result over it.

To keep normal dictation safe, Command Mode only triggers when text is
selected and you start with an editing verb. Verbs such as rewrite, shorten,
summarize and translate always count; general ones such as make, turn, fix
and change count only when you point at the text ("make **this** shorter").
"Make sure you bring the files" is typed as usual. Turn it off in
**Settings**.

The result replaces only your selection and is never sent or submitted for
you; press ⌘Z to undo it. Small local models can be steered by text inside
the selection, so read the result before sending when you edit text that
someone else wrote.

### Saved recordings

- **Save:** end a dictation with "save this". It gets a short title and
  keywords and is kept in `~/Library/Application Support/HushType/snippets/` as a folder with
  `snippet.md` (editable text) and `audio.wav`. End with "save as <name>" to
  name it yourself. The command has to start its own sentence, so "we should
  save as much as we can" is never captured.
- **Find:** start with "paste saved" and describe it in any words. A clear
  match is pasted. If several are close, a chooser shows the top 3 (press 1,
  2 or 3, or Esc), so the wrong one is never pasted.
- Edit or delete the folders freely; the search index rebuilds itself.

## Settings

The **Settings** page of the HushType window covers the common options and
applies changes at once. Everything else is in `~/Library/Application Support/HushType/config.json`
(Settings, Advanced, **Open**); restart HushType after editing it by hand.
Useful keys:

| Key | Default | What it does |
|---|---|---|
| `language` | `"auto"` | Whisper language code, or `auto` |
| `hotkey` | `"alt_r"` | `alt_r`, `alt_l`, `cmd_r`, `ctrl_r` or `fn` |
| `model` | `whisper-large-v3-turbo` | Main Whisper model (any MLX Whisper repo) |
| `fast_model` | `whisper-small-mlx` | Used by Fast mode and Translate |
| `corrections` | `{}` | Words Whisper keeps mishearing, e.g. `{"superbase": "Supabase"}`. Easier to edit in Settings, "Your words" |
| `submit_phrases`, `notes_phrases`, `save_phrases`, `save_as_phrases`, `recall_phrases` | English phrases | Voice commands |
| `signature_name` | `""` | Your name for the email sign off |
| `format_profiles` | WhatsApp, Gmail, Notion, Linear, LinkedIn | Prompts and aliases for "format it for ..." |
| `styles` | chats casual, everything else formal | `formal`, `casual` or `very_casual` per category (Style page) |
| `app_categories` | mail, chat, work and code apps | Which apps (name, bundle id or window title) count as `email`, `personal`, `work` or `code` |
| `learn_from_edits` | `true` | Learn names you fix right after a dictation is pasted |
| `polish_model`, `format_model`, `classify_model`, `embed_model` | Qwen 2.5 1.5b / 3b, nomic-embed-text | Ollama models |
| `show_overlay`, `sound_cues` | `true` | The status bubble (live microphone level while recording) and start/stop sounds |
| `context_awareness` | `true` | Read names from the screen to spell them right |
| `self_corrections` | `true` | Apply "no wait", "I mean" corrections (Ollama) |
| `command_mode` | `true` | Edit selected text by voice (Ollama) |

## Troubleshooting

- **Nothing happens when I hold the key.** Open **Permissions…** in the menu.
  Input Monitoring and Accessibility must both be on for HushType. After
  rebuilding the app, macOS may need them granted again: remove HushType
  from the list and add it back.
- **"No sound from the microphone".** Check System Settings, Sound, Input:
  the right device is selected and the level moves when you speak.
- **Text appears in the clipboard instead of being pasted.** You switched
  windows or fields while it was transcribing, so HushType did not guess
  where to paste. Press ⌘V. If a newer dictation was copied over it, the
  bubble says "The one before is in the menu bar": pick it under **Copy a
  recent dictation**.
- **Wrong language or script.** Pick your language in the **Language** menu.
- **The first dictation is slow.** The model loads on launch; wait for the
  "Ready" notification.
- **Anything else.** Look at `~/Library/Logs/HushType.log` and open an
  issue with the relevant lines.

## Uninstall

```bash
rm -rf /Applications/HushType.app ~/Library/Application\ Support/HushType
rm -f ~/Library/LaunchAgents/com.hushtype.app.plist
rm -rf ~/.cache/huggingface/hub/models--mlx-community--whisper-*
```

Then remove HushType from System Settings, Privacy & Security, and delete
the folder you cloned (it holds the 1.4 GB setup folder).

## Contributing

Bug reports, language feedback and pull requests are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md) and the
[architecture overview](docs/ARCHITECTURE.md).

## Acknowledgements

Built on [Whisper](https://github.com/openai/whisper) by OpenAI,
[MLX](https://github.com/ml-explore/mlx) and
[mlx-whisper](https://github.com/ml-explore/mlx-examples) by Apple,
[Ollama](https://ollama.com), and [rumps](https://github.com/jaredks/rumps).

## License

[MIT](LICENSE)

## About the author

Built by Zohaib Umar, Lead Full Stack and AI Engineer and former CTO.
[GitHub](https://github.com/ZaibiMughal) ·
[LinkedIn](https://www.linkedin.com/in/zohaib-umar-a242259b) ·
[Hexspire](https://hexspire.io), my studio for custom AI and app work.

If HushType helps you, star the repo, report problems in
[Issues](https://github.com/ZaibiMughal/HushType/issues), or get in touch
through Hexspire for custom work.
