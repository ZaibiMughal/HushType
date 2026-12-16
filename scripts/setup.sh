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

# A framework build of Python 3.12+ (python.org or Homebrew) is required so the
# app bundle can embed it and get its own permission identity.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
  done
fi
[ -n "$PY" ] || fail "Python 3.12 or newer not found. Install it with: brew install python@3.13"
"$PY" - <<'EOF' || fail "Use Python 3.12+ from python.org or Homebrew (brew install python@3.13), or set PYTHON=/path/to/python3."
import sys, sysconfig
ok_version = sys.version_info >= (3, 12)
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
# model, what it is for, what happens without it
MODELS="qwen2.5:1.5b|AI polish and titles|AI polish will be skipped
qwen2.5:3b|formatting, self corrections and Command Mode|those features will step aside
nomic-embed-text|search saved recordings by meaning|search will match words only"
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama not installed. Dictation works fully without it."
  echo "For self corrections, Command Mode, polish and formatting: https://ollama.com, then run this script again."
else
  INSTALLED="$(ollama list 2>/dev/null | awk 'NR>1{print $1}')"
  MISSING=""
  while IFS='|' read -r model _ _; do
    echo "$INSTALLED" | grep -qx "$model\(:latest\)\?" || MISSING="$MISSING $model"
  done <<< "$MODELS"
  if [ -z "$MISSING" ]; then
    echo "Ollama models already installed."
  else
    echo "Ollama found. Missing models:$MISSING (up to 3.2 GB in total)."
    ANSWER="n"
    if [ -t 0 ]; then
      read -r -p "Download them now? You can also do it later by running this script again. [Y/n] " ANSWER
      ANSWER="${ANSWER:-y}"
    else
      echo "Not an interactive terminal: skipping the download."
    fi
    if [ "$ANSWER" = "y" ] || [ "$ANSWER" = "Y" ]; then
      while IFS='|' read -r model purpose without; do
        case " $MISSING " in *" $model "*) ;; *) continue ;; esac
        echo "Pulling $model ($purpose)"
        ollama pull "$model" || echo "Could not pull $model; $without."
      done <<< "$MODELS"
    fi
  fi
fi

say "Building HushType.app"
./scripts/make_app.sh

say "Done"
cat <<'EOF'
Open HushType from Applications. On first launch it downloads the Whisper
model (about 1.5 GB, one time) and asks for three permissions:
  Microphone, Input Monitoring, Accessibility
Then hold Right Option, speak, and release.

The app is self contained. To update later, run git pull and
./scripts/setup.sh again in this folder.
EOF
