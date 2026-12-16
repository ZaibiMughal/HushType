#!/bin/bash
# Build /Applications/HushType.app as a self contained, signed bundle.
#
# Everything the app runs lives inside the bundle: a small C launcher, the
# Python interpreter and its standard library, the libraries from .venv and
# the hushtype package. Every binary is signed with the hardened runtime, so
# the code macOS grants Microphone, Input Monitoring and Accessibility to
# cannot be changed or extended from outside the bundle (a writable repo,
# .venv or Homebrew folder is never loaded). The interpreter, HushType-python
# (scripts/hushtype_python.c), embeds Python in isolated mode and runs only
# HushType, so other programs cannot use it to run their own code with these
# permissions.
#
# Code edits take effect after running this script again.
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

# The interpreter must be a framework build (python.org or Homebrew), whose
# Python library HushType-python embeds.
PYSTUB="$(readlink -f "$ROOT/.venv/bin/python")"
FW="$(cd "$(dirname "$PYSTUB")/.." && pwd -P)"
PYVER="$(basename "$FW")"
PYINC="$("$ROOT/.venv/bin/python" -c 'import sysconfig; print(sysconfig.get_path("include"))')"
if [ ! -f "$FW/Python" ] || [ ! -f "$PYINC/Python.h" ]; then
  echo "This Python is not a framework build ($PYSTUB)." >&2
  echo "Use Python from python.org or Homebrew, then run ./scripts/setup.sh again." >&2
  exit 1
fi
SITEPKG="$("$ROOT/.venv/bin/python" -c 'import site; print(site.getsitepackages()[0])')"

# Build in a temporary folder next to the app, then swap it in.
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/hushtype-app.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT
OUT="$STAGE/HushType.app"
C="$OUT/Contents"
PYFW="$C/Frameworks/Python.framework"
PYHOME="$PYFW/Versions/$PYVER"
LIB="$PYHOME/lib/python$PYVER"
mkdir -p "$C/MacOS" "$C/Resources" "$PYHOME/Resources" "$LIB"

say() { printf '\n==> %s\n' "$*"; }

say "Copying Python $PYVER"
cp "$FW/Python" "$PYHOME/Python"
cp "$FW/Resources/Info.plist" "$PYHOME/Resources/Info.plist"
ln -s "$PYVER" "$PYFW/Versions/Current"
ln -s Versions/Current/Python "$PYFW/Python"
ln -s Versions/Current/Resources "$PYFW/Resources"
cc -O2 -Wall -DPYVER="\"$PYVER\"" -I"$PYINC" -o "$C/MacOS/HushType-python" \
  "$ROOT/scripts/hushtype_python.c" "$FW/Python" -framework Security -framework CoreFoundation
# The standard library, without its tests, without Homebrew's sitecustomize
# (it adds Homebrew's site-packages to the path) and without the global
# site-packages link.
rsync -a \
  --exclude test/ --exclude idlelib/ --exclude __pycache__/ \
  --exclude site-packages --exclude sitecustomize.py \
  "$FW/lib/python$PYVER/" "$LIB/"

say "Copying the libraries from .venv"
# -c clones on APFS, so the copy is quick and takes little extra space
cp -c -R "$SITEPKG" "$LIB/site-packages" 2>/dev/null ||
  { rm -rf "$LIB/site-packages"; cp -R "$SITEPKG" "$LIB/site-packages"; }
find "$LIB/site-packages" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -f "$LIB/site-packages/distutils-precedence.pth"
rm -rf "$LIB/site-packages/hushtype"
cp -R "$ROOT/hushtype" "$LIB/site-packages/hushtype"
find "$LIB/site-packages/hushtype" -name __pycache__ -type d -prune -exec rm -rf {} +
# window.py reads the version from the folder above the package
cp "$ROOT/VERSION" "$LIB/site-packages/VERSION"
chmod -R u+w "$C"

say "Linking native libraries inside the bundle"
# Point the interpreter at the bundled Python library, and copy every
# library a binary loads from Homebrew into Contents/Frameworks.
install_name_tool -id "@executable_path/../Frameworks/Python.framework/Versions/$PYVER/Python" \
  "$PYHOME/Python" 2>/dev/null
mach_o_files() {
  find "$C" -type f \( -name '*.so' -o -name '*.dylib' -o -perm -u+x \) -print0 |
    xargs -0 file | awk -F: '/Mach-O/{sub(/ \(for architecture .*/, "", $1); print $1}' |
    sort -u
}
relink() {
  local bin="$1" dep base
  while read -r dep; do
    case "$dep" in
      "$FW"/Python | /opt/homebrew/*/Python.framework/Versions/"$PYVER"/Python)
        install_name_tool -change "$dep" \
          "@executable_path/../Frameworks/Python.framework/Versions/$PYVER/Python" "$bin" 2>/dev/null
        ;;
      /opt/homebrew/* | /usr/local/*)
        base="$(basename "$dep")"
        if [ ! -f "$C/Frameworks/$base" ]; then
          cp "$(readlink -f "$dep")" "$C/Frameworks/$base"
          chmod u+w "$C/Frameworks/$base"
          install_name_tool -id "@executable_path/../Frameworks/$base" "$C/Frameworks/$base" 2>/dev/null
          relink "$C/Frameworks/$base"
        fi
        install_name_tool -change "$dep" "@executable_path/../Frameworks/$base" "$bin" 2>/dev/null
        ;;
    esac
  done < <(otool -L "$bin" | tail -n +2 | awk '{print $1}')
}
while read -r bin; do relink "$bin"; done < <(mach_o_files)

# Search paths (LC_RPATH) that point outside the bundle are removed, then the
# build stops if any binary would still load a library from outside it.
outside() { grep -vE '^(@|/usr/lib/|/System/Library/)'; }
while read -r bin; do
  while read -r rp; do
    install_name_tool -delete_rpath "$rp" "$bin" 2>/dev/null
  done < <(otool -arch arm64 -l "$bin" | awk '/cmd LC_RPATH/{getline; getline; print $2}' | outside)
done < <(mach_o_files)
BAD=""
while read -r bin; do
  id="$(otool -arch arm64 -D "$bin" | sed -n 2p)"
  deps="$(otool -arch arm64 -L "$bin" | tail -n +2 | awk '{print $1}' | grep -vxF -- "$id" | outside || true)"
  rps="$(otool -arch arm64 -l "$bin" | awk '/cmd LC_RPATH/{getline; getline; print $2}' | outside || true)"
  if [ -n "$deps$rps" ]; then BAD="$BAD$bin: $deps $rps"$'\n'; fi
done < <(mach_o_files)
if [ -n "$BAD" ]; then
  printf 'These binaries still load from outside the bundle:\n%s' "$BAD" >&2
  exit 1
fi

say "Keeping library lookups inside the bundle"
# Python edits that must apply exactly once, or the build stops.
patch_py() {
  "$ROOT/.venv/bin/python" -I - "$@" <<'PY'
import re, sys
path, pattern, new = sys.argv[1:]
text = open(path).read()
text, count = re.subn(pattern, lambda m: new, text, flags=re.DOTALL)
if count != 1:
    sys.exit(f"patch did not apply to {path}")
open(path, "w").write(text)
PY
}
# ctypes.util.find_library would otherwise search Homebrew, ~/lib and
# /usr/local/lib, which other programs can write to
patch_py "$LIB/ctypes/macholib/dyld.py" 'DEFAULT_FRAMEWORK_FALLBACK = \[.*?\]' \
  'DEFAULT_FRAMEWORK_FALLBACK = ["/System/Library/Frameworks"]'
patch_py "$LIB/ctypes/macholib/dyld.py" 'DEFAULT_LIBRARY_FALLBACK = \[.*?\]' \
  'DEFAULT_LIBRARY_FALLBACK = ["/usr/lib"]'
# sounddevice looks for a PortAudio on the system before its own copy
patch_py "$LIB/site-packages/sounddevice.py" '\n    for _libname in \(' \
  $'\n    raise OSError  # HushType: only the bundled PortAudio\n    for _libname in ('

say "Compiling Python files"
# The bundle is read only once signed, so bytecode is written now, with the
# paths it will have in its final place.
"$ROOT/.venv/bin/python" -I -m compileall -q -j 0 -s "$OUT" -p "$APP" "$LIB" >/dev/null || true

cat > "$STAGE/launcher.c" <<'EOF'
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
#include <ApplicationServices/ApplicationServices.h>
#define LOG_LIMIT (5 * 1024 * 1024)
extern char **environ;
int main(void) {
    const char *home = getenv("HOME") ? getenv("HOME") : "/tmp";
    char logp[4096], oldp[4200];
    snprintf(logp, sizeof(logp), "%s/Library/Logs/HushType.log", home);
    /* keep the log small: past 5 MB it becomes HushType.log.1 */
    struct stat st;
    if (stat(logp, &st) == 0 && st.st_size > LOG_LIMIT) {
        snprintf(oldp, sizeof(oldp), "%s.1", logp);
        rename(logp, oldp);
    }
    int fd = open(logp, O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (fd >= 0) { dup2(fd, 1); dup2(fd, 2); }
    fprintf(stderr, "--- launcher start ---\n");
    /* Ask for Input Monitoring here, in the app's main executable: macOS
       only lists an app under Input Monitoring when the request comes from
       it, not from the Python process it starts. */
    if (!CGPreflightListenEventAccess()) CGRequestListenEventAccess();
    char self[4096]; uint32_t size = sizeof(self);
    if (_NSGetExecutablePath(self, &size) != 0) return 1;
    char dir[4096];
    strncpy(dir, dirname(self), sizeof(dir) - 1);
    dir[sizeof(dir) - 1] = 0;
    char py[4600];
    snprintf(py, sizeof(py), "%s/HushType-python", dir);
    /* the root folder, so a relative library name never resolves to a
       folder other programs can write to */
    if (chdir("/") != 0) return 1;
    /* HushType-python takes no arguments: it only runs the app */
    char *args[] = {py, 0};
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
cc -O2 -o "$C/MacOS/HushType" "$STAGE/launcher.c" -framework ApplicationServices

cat > "$C/Info.plist" <<EOF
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
cp "$ROOT/hushtype/resources/AppIcon.icns" "$C/Resources/AppIcon.icns"

say "Signing"
# Prefer a real Apple Development identity; fall back to ad hoc signing.
SIGN="$(security find-identity -v -p codesigning | awk -F'"' '/Apple Development/{print $2; exit}')"
ENT="$STAGE/entitlements.plist"
{
  echo '<?xml version="1.0" encoding="UTF-8"?>'
  echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
  echo '<plist version="1.0"><dict>'
  # the hardened runtime blocks the microphone unless this is granted
  echo '  <key>com.apple.security.device.audio-input</key><true/>'
  # mlx_whisper imports numba, whose compiler writes machine code at import
  # time; code still only loads from the signed bundle
  echo '  <key>com.apple.security.cs.allow-unsigned-executable-memory</key><true/>'
  if [ -z "$SIGN" ]; then
    # ad hoc signatures have no team, so library validation cannot tell the
    # bundle's own libraries apart; everything loaded is still in the bundle
    echo '  <key>com.apple.security.cs.disable-library-validation</key><true/>'
  fi
  echo '</dict></plist>'
} > "$ENT"
[ -z "$SIGN" ] && SIGN="-"
echo "Signing with: $SIGN"
sign() { codesign --force --options runtime --timestamp=none --sign "$SIGN" "$@"; }
# inside out: libraries first, then the framework, the executables, the app
mach_o_files | grep -v "/Contents/MacOS/" | tr '\n' '\0' | xargs -0 -n 200 \
  codesign --force --options runtime --timestamp=none --sign "$SIGN" 2>&1 |
  grep -v "replacing existing signature" || true
sign "$PYFW/Versions/$PYVER"
sign --identifier "$BUNDLE_ID" --entitlements "$ENT" "$C/MacOS/HushType-python"
sign --identifier "$BUNDLE_ID" --entitlements "$ENT" "$OUT"
codesign --verify --deep --strict "$OUT"

rm -rf "$APP"
mv "$OUT" "$APP"
echo "Built $APP ($BUNDLE_ID, version $VERSION, $(du -sh "$APP" | cut -f1))"
