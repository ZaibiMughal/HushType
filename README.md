# HushType

[![tests](https://github.com/ZaibiMughal/HushType/actions/workflows/tests.yml/badge.svg)](https://github.com/ZaibiMughal/HushType/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Free, private voice dictation for macOS. Hold a key, speak, release: clean
text appears wherever your cursor is. Speech recognition runs entirely on your
Mac with OpenAI's Whisper model, so there is no account, no subscription, no
word limit, and nothing you say leaves your computer.

![HushType demo: hold Right Option, speak, and the text appears where you type](docs/demo.gif)

## Features

- **Dictate anywhere.** Hold Right Option, speak, release. Works in any app
  that accepts typing: Slack, Mail, WhatsApp, your code editor, the browser.
- **About 100 languages.** Auto detects what you speak, or pick one from the
  menu. Mixed language speech works too.
- **Hands free.** Double tap the hotkey to keep recording without holding it.
- **Keep talking.** Start the next recording while the last one is still
  being transcribed; they are pasted in order.
- **Names spelled right.** HushType reads the names on your screen (the
  window title, the text around your cursor, and the visible page in
  browsers and web apps), so a project name you can see is a project name
  it spells correctly.
- **Learns your words.** Teach a word by voice ("add Vercel to the
  dictionary"), from the menu, or just by fixing a name right after it is
  pasted: HushType notices and remembers it.
- **Your style per app.** Formal in email, casual in chats, very casual if
  you like, set once on the Style page. Works without any AI model.
- **A real home.** The HushType window shows your words this week, speaking
  speed and time saved, your recent dictations, your dictionary and every
  setting. First launch opens a short Getting started guide.
- **Self-corrections.** "Let's meet Tuesday, no wait, Wednesday" becomes
  "Let's meet Wednesday".
- **Command Mode.** Select text, hold the hotkey and say "make this shorter",
  "turn this into bullet points" or "translate this to Urdu".
- **Voice submit.** End with "and send" to paste and press Enter.
- **Translate to English.** Speak any language, get English text.
- **Clean output.** Filler words ("um", "uh") removed, your custom spellings
  applied. Optional AI polish rewrites speech into clear prose.
- **Format for a platform.** "...format it for Gmail" turns a ramble into an
  email, a LinkedIn post, a Linear ticket and more.
- **Saved recordings.** "...save this" keeps a dictation; later, "paste saved
  the pricing reply" finds it by meaning and pastes it.
- **Never loses your words.** If pasting fails or you switched windows, the
  text goes to the clipboard and history instead. The last 5 recordings can
  be transcribed again from the menu.

## Privacy

- Speech is transcribed on your Mac. Audio is never uploaded.
- The optional AI features use [Ollama](https://ollama.com), which also runs
  locally.
- Network is used only to download models (once) and for the optional cloud
  sync, which is off unless you set it up yourself.
- To spell names right, HushType reads the focused window's title and the
  text near your cursor when you start a recording. That text stays in
  memory for that one dictation and is never saved, logged or sent anywhere.
  Turn it off in **Settings**, "Spell names from the screen".
- "Learn from my edits" reads the field you dictated into for up to 30
  seconds after pasting, only to spot a name you corrected. It counts key
  presses (never which keys) so it only learns changes you typed. Stats keep
  daily word counts only, never text.
- Everything HushType stores is in `~/.flowlocal/` (settings, history, the
  last 5 recordings, saved recordings). The log at
  `~/Library/Logs/HushType.log` records timings and sizes, never your
  words.

## Requirements

| | |
|---|---|
| Mac | Apple Silicon (M1 or newer). Intel Macs are not supported. |
| macOS | 14 Sonoma or newer |
| Python | 3.11 or newer from [python.org](https://www.python.org/downloads/macos/) or Homebrew (`brew install python@3.13`) |
| Disk | About 1.6 GB for the Whisper model, plus about 3.4 GB if you add the optional Ollama models |
| Ollama | Optional. Needed only for AI polish, platform formatting, note tagging and search by meaning |

## Install

```bash
git clone https://github.com/ZaibiMughal/HushType.git
cd HushType
./scripts/setup.sh
```

The script checks your Mac, installs dependencies into `.venv`, pulls the
Ollama models if Ollama is installed, and builds
`/Applications/HushType.app`. Keep the cloned folder where it is: the app
runs the code inside it, so `git pull` and a relaunch is all an update needs.

**First launch.** Open HushType from Applications. A microphone icon
appears in the menu bar. The first launch downloads the Whisper model (about
1.6 GB) and asks for three permissions in System Settings, Privacy & Security:

1. **Microphone**, to hear you.
2. **Input Monitoring**, to notice the hotkey.
3. **Accessibility**, to paste the text at your cursor.

Use **Permissions…** in the menu any time to see which are missing. When the
menu bar icon stops showing the busy state, hold Right Option and speak.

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
  recent dictations, **Dictionary** your words and corrections, **Style**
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
- **Copy last dictation** and **Transcribe last recording again:** recovery
  when something went wrong.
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
ollama pull qwen2.5:3b        # platform formatting (higher fidelity)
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
  keywords and is kept in `~/.flowlocal/snippets/` as a folder with
  `snippet.md` (editable text) and `audio.wav`. End with "save as <name>" to
  name it yourself. The command has to start its own sentence, so "we should
  save as much as we can" is never captured.
- **Find:** start with "paste saved" and describe it in any words. A clear
  match is pasted. If several are close, a chooser shows the top 3 (press 1,
  2 or 3, or Esc), so the wrong one is never pasted.
- Edit or delete the folders freely; the search index rebuilds itself.

## Settings

The **Settings** page of the HushType window covers the common options and
applies changes at once. Everything else is in `~/.flowlocal/config.json`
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
| `show_overlay`, `sound_cues` | `true` | The on screen pill and start/stop sounds |
| `context_awareness` | `true` | Read names from the screen to spell them right |
| `self_corrections` | `true` | Apply "no wait", "I mean" corrections (Ollama) |
| `command_mode` | `true` | Edit selected text by voice (Ollama) |

## Optional: cloud sync and web dashboard

For people who want their dictations and notes on a web dashboard. **Advanced
and single user:** you host it on your own free Supabase project.

1. Create a Supabase project and run [`supabase/schema.sql`](supabase/schema.sql)
   in its SQL editor.
2. Turn on **Cloud sync** in the menu. HushType creates
   `~/.flowlocal/secrets.json` (readable only by you); paste your project URL
   and **service_role** key, then relaunch.
3. In Supabase Auth, create your login user and add it to the `owners`
   table (the command is at the end of `schema.sql`). Only listed owners can
   see data in the dashboard. Also turn off new sign ups.
4. Deploy `dashboard/` (Next.js) to Vercel or run it locally with
   `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` set. Put its
   address in `dashboard_url` for the menu shortcut.

The service_role key bypasses all database security. Keep it on your Mac
only: never in the dashboard, never in a repo, never shared. Sync is offline
first: rows wait in `~/.flowlocal/outbox.jsonl` until the network is back.

## Troubleshooting

- **Nothing happens when I hold the key.** Open **Permissions…** in the menu.
  Input Monitoring and Accessibility must both be on for HushType. After
  rebuilding the app, macOS may need them granted again: remove HushType
  from the list and add it back.
- **"No sound from the microphone".** Check System Settings, Sound, Input:
  the right device is selected and the level moves when you speak.
- **Text appears in the clipboard instead of being pasted.** You switched
  windows or fields while it was transcribing, so HushType did not guess
  where to paste. Press ⌘V.
- **Wrong language or script.** Pick your language in the **Language** menu.
- **The first dictation is slow.** The model loads on launch; wait for the
  "Ready" notification.
- **Anything else.** Look at `~/Library/Logs/HushType.log` and open an
  issue with the relevant lines.

## Uninstall

```bash
rm -rf /Applications/HushType.app ~/.flowlocal
rm -f ~/Library/LaunchAgents/com.hushtype.app.plist
rm -rf ~/.cache/huggingface/hub/models--mlx-community--whisper-*
```

Then remove HushType from System Settings, Privacy & Security.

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
