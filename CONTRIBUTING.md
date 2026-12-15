# Contributing to HushType

Thanks for helping. Bug reports, accuracy reports for your language, and pull
requests are all welcome.

## Development setup

```bash
./scripts/setup.sh                     # creates .venv and builds the app
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest                                 # fast suite, about 10 seconds
pytest -m slow                         # real Whisper inference (downloads a model)
./run.sh                               # run from the terminal instead of the app
```

The app in /Applications carries its own signed copy of the code, so after a
change run `./scripts/make_app.sh` (about a minute), then quit HushType from
the menu bar and open it again. For quick tries, `./run.sh` runs your clone
directly, using the terminal's permissions. Logs are in
`~/Library/Logs/HushType.log`.

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) first; it explains the
threading rules that keep the app from freezing.

## Guidelines

- **Keep it local.** Nothing a user says may leave the Mac. The only network
  call is the one time model download; new ones need a very good reason.
- **Never log dictated text,** search queries or titles. Log sizes, timings
  and scores.
- **Tests do not touch the network, Ollama, the microphone or the
  clipboard.** Inject fakes the way the existing tests do (see
  `tests/test_app_flow.py`), and pass `tmp_path` to functions that take
  paths.
- **Real phrasings make the best tests.** If a voice command or cleanup rule
  misfires on something you actually said, add that exact sentence as a test
  case.
- **Small, focused changes.** One fix or feature per pull request, with a
  test. Match the style of the surrounding code.
- **No new dependencies** without discussing it in an issue first.

## Dependencies

`requirements.in` lists the direct runtime dependencies and
`requirements-dev.in` the development tools. The `.txt` files are generated
from them with every package, direct or not, pinned to an exact version and
a hash, so an install gets exactly the files that were tested. To change a
dependency, edit the `.in` file and regenerate both locks:

```bash
for f in requirements requirements-dev; do
  uvx --python 3.12 --from pip-tools pip-compile --quiet --generate-hashes \
    --allow-unsafe --strip-extras --no-emit-index-url $f.in -o $f.txt
done
```

Dependabot updates the locks the same way. CI checks them with `pip-audit`.

## Pull requests

1. Fork, create a branch, make your change with tests.
2. Run `pytest`, `ruff check .`, `ruff format --check .` and
   `pip-audit -r requirements-dev.txt --require-hashes --disable-pip` and make
   sure they pass (CI runs the same).
3. If you changed behaviour users can see, update README.md and add a line
   under Unreleased in CHANGELOG.md.
4. Open the pull request and describe what you changed and how you tested
   it (for audio changes: which mic, which language).

## Reporting language accuracy

Whisper's quality varies by language. Issues that say "language X, model Y,
this sentence came out as Z" help decide defaults and documentation. Please
do not attach recordings of other people.
