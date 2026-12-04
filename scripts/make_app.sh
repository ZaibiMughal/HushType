#!/bin/bash
# Build /Applications/HushType.app around an EMBEDDED Python interpreter so
# macOS privacy checks (TCC) see exactly one identity: HushType. A small C
# launcher execs the in-bundle interpreter; because that executable lives
# inside the bundle and is signed with our identifier, Microphone, Input
# Monitoring and Accessibility permissions all resolve to "HushType",
# never "python3.13".
#
# The bundle runs the code in this repo (it points PYTHONPATH at .venv and
# chdirs here), so code edits take effect on relaunch without rebuilding.
#
# Override the bundle id with BUNDLE_ID=... if you need to; changing it means
# granting the permissions again.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="${APP:-/Applications/HushType.app}"
BUNDLE_ID="${BUNDLE_ID:-com.hushtype.app}"
VERSION="$(cat "$ROOT/VERSION")"

if [ ! -x "$ROOT/.venv/bin/python" ]; then
  echo "No .venv found. Run ./scripts/setup.sh first." >&2
  exit 1
fi

# Embed the REAL interpreter binary (Resources/Python.app/.../Python), NOT the
# bin/python3.x stub: the stub re-execs the framework's Python.app binary,
# which makes the process identity org.python.python and breaks permission
# attribution.
PYSTUB="$(readlink -f "$ROOT/.venv/bin/python")"
PYREAL="$(dirname "$PYSTUB")/../Resources/Python.app/Contents/MacOS/Python"
if [ ! -x "$PYREAL" ]; then
  echo "This Python is not a framework build ($PYSTUB)." >&2
  echo "Use Python from python.org or Homebrew, then run ./scripts/setup.sh again." >&2
  exit 1
fi
SITEPKG="$("$ROOT/.venv/bin/python" -c 'import site; print(site.getsitepackages()[0])')"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cp "$PYREAL" "$APP/Contents/MacOS/HushType-python"

BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
cat > "$BUILD/launcher.c" <<EOF
#include <stdlib.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <mach-o/dyld.h>
#include <libgen.h>
#include <string.h>
#include <stdio.h>
#include <fcntl.h>
#include <errno.h>
#define LOG_LIMIT (5 * 1024 * 1024)
extern char **environ;
int main(void) {
    char logp[4096], oldp[4200];
    snprintf(logp, sizeof(logp), "%s/Library/Logs/HushType.log",
             getenv("HOME") ? getenv("HOME") : "/tmp");
    /* keep the log small: past 5 MB it becomes HushType.log.1 */
    struct stat st;
    if (stat(logp, &st) == 0 && st.st_size > LOG_LIMIT) {
        snprintf(oldp, sizeof(oldp), "%s.1", logp);
        rename(logp, oldp);
    }
    int fd = open(logp, O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); }
    fprintf(stderr, "--- launcher start ---\n");
    char self[4096]; uint32_t size = sizeof(self);
    if (_NSGetExecutablePath(self, &size) != 0) return 1;
    char dir[4096];
    strncpy(dir, dirname(self), sizeof(dir) - 1);
    dir[sizeof(dir) - 1] = 0;
    char py[4600];
    snprintf(py, sizeof(py), "%s/HushType-python", dir);
    setenv("PYTHONPATH", "$SITEPKG", 1);
    if (chdir("$ROOT") != 0) {
        fprintf(stderr, "repo folder missing: $ROOT\n");
        return 1;
    }
    char *args[] = {py, "-m", "flowlocal", 0};
    pid_t pid; int status;
    if (posix_spawn(&pid, py, 0, 0, args, environ) != 0) {
        fprintf(stderr, "spawn failed: %s (%d)\n", strerror(errno), errno);
        return 1;
    }
    waitpid(pid, &status, 0);
    if (WIFSIGNALED(status))
        fprintf(stderr, "python killed by signal %d\n", WTERMSIG(status));
    else
        fprintf(stderr, "python exited with code %d\n", WEXITSTATUS(status));
    return 0;
}
EOF
cc -O2 -o "$APP/Contents/MacOS/HushType" "$BUILD/launcher.c"

cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>HushType</string>
  <key>CFBundleDisplayName</key><string>HushType</string>
  <key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>HushType</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>HushType transcribes your speech locally on this Mac.</string>
</dict></plist>
EOF

cp "$ROOT/flowlocal/resources/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"

# Prefer a real Apple Development identity; fall back to ad-hoc signing.
SIGN="$(security find-identity -v -p codesigning | awk -F'"' '/Apple Development/{print $2; exit}')"
[ -z "$SIGN" ] && SIGN="-"
echo "Signing with: $SIGN"
codesign --force --sign "$SIGN" --identifier "$BUNDLE_ID" "$APP/Contents/MacOS/HushType-python"
codesign --force --sign "$SIGN" --identifier "$BUNDLE_ID" "$APP"
echo "Built $APP ($BUNDLE_ID, version $VERSION)"
