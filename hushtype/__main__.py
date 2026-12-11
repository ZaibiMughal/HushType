import faulthandler
import signal
import sys

faulthandler.enable()
# `kill -USR1 <pid>` writes every thread's stack to the log without stopping
# the app: the way to see what a hang is stuck on.
faulthandler.register(signal.SIGUSR1, all_threads=True)
print("[hushtype] interpreter up, importing app...", file=sys.stderr, flush=True)

from hushtype.config import migrate_legacy_dir  # noqa: E402

if migrate_legacy_dir():  # before anything creates the new folder
    print("[hushtype] moved data from ~/.flowlocal", file=sys.stderr, flush=True)

from hushtype.app import main  # noqa: E402

print("[hushtype] app imported, starting run loop", file=sys.stderr, flush=True)
main()
print("[hushtype] run loop exited", file=sys.stderr, flush=True)
