#!/bin/bash
# One-command install from source:
#   git clone <repo> && cd HushType && ./scripts/setup.sh
# Checks the Mac, creates .venv, installs dependencies, optionally pulls the
# Ollama models, and builds /Applications/HushType.app.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

say "Checking this Mac"
[ "$(uname -s)" = "Darwin" ] || fail "HushType runs on macOS only."
[ "$(uname -m)" = "arm64" ] || fail "HushType needs an Apple Silicon Mac (M1 or newer). Intel Macs are not supported."
OS="$(sw_vers -productVersion)"
MAJOR="${OS%%.*}"
# MLX publishes builds for macOS 14 and newer only
[ "$MAJOR" -ge 14 ] || fail "macOS 14 Sonoma or newer is needed (this Mac has $OS)."
echo "macOS $OS on Apple Silicon: ok"

# A framework build of Python 3.11+ (python.org or Homebrew) is required so the
# app bundle can embed it and get its own permission identity.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.11 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
  done
fi
[ -n "$PY" ] || fail "Python 3.11 or newer not found. Install it with: brew install python@3.13"
"$PY" - <<'EOF' || fail "Use Python 3.11+ from python.org or Homebrew (brew install python@3.13), or set PYTHON=/path/to/python3."
import sys, sysconfig
ok_version = sys.version_info >= (3, 11)
framework = bool(sysconfig.get_config_var("PYTHONFRAMEWORK"))
print(f"Python {sys.version.split()[0]} ({'framework build' if framework else 'not a framework build'})")
sys.exit(0 if ok_version and framework else 1)
EOF

say "Creating .venv and installing dependencies"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
echo "Dependencies installed"

say "Optional: local AI features (Ollama)"
if command -v ollama >/dev/null 2>&1; then
  echo "Ollama found. Pulling the small models used for polish, titles and search (about 3.4 GB)."
  ollama pull qwen2.5:1.5b || echo "Could not pull qwen2.5:1.5b; AI polish will be skipped."
  ollama pull qwen2.5:3b || echo "Could not pull qwen2.5:3b; platform formatting will copy raw text."
  ollama pull nomic-embed-text || echo "Could not pull nomic-embed-text; saved recordings search will match words only."
else
  echo "Ollama not installed. Dictation works without it."
  echo "For AI polish, formatting and search by meaning: https://ollama.com, then run this script again."
fi

say "Building HushType.app"
./scripts/make_app.sh

say "Done"
cat <<'EOF'
Open HushType from Applications. On first launch it downloads the Whisper
model (about 1.6 GB, one time) and asks for three permissions:
  Microphone, Input Monitoring, Accessibility
Then hold Right Option, speak, and release.

Keep this folder where it is: the app runs the code in it.
EOF
