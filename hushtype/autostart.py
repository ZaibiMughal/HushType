"""Start-at-login via a per-user LaunchAgent plist."""

import plistlib
import subprocess
from pathlib import Path

LABEL = "com.hushtype.app"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


APP_BINARY = "/Applications/HushType.app/Contents/MacOS/HushType"


def is_enabled() -> bool:
    return PLIST.exists()


def enable() -> None:
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": LABEL,
        "ProgramArguments": [APP_BINARY],
        "RunAtLoad": True,
        "KeepAlive": False,
    }
    # Only write the file: macOS loads it at the next login. Loading it now
    # would start a second copy of the running app (RunAtLoad).
    PLIST.write_bytes(plistlib.dumps(plist))


def disable() -> None:
    subprocess.run(["/bin/launchctl", "unload", str(PLIST)], capture_output=True)
    PLIST.unlink(missing_ok=True)
