# Security

## Reporting a vulnerability

Please report security problems privately through GitHub: open the
**Security** tab of this repository and choose **Report a vulnerability**.
Do not open a public issue. You will get a reply within a week.

## What HushType stores

- `~/.flowlocal/`: settings, dictation history, the last 5 recordings, saved
  recordings, and (only if you set up cloud sync) `secrets.json` with your
  Supabase key, created readable only by your user.
- `~/Library/Logs/HushType.log`: timings and sizes, never dictated text.

HushType needs Microphone, Input Monitoring and Accessibility permissions.
It listens to the hotkey only and does not record keystrokes.

## Cloud sync

Optional sync uses a Supabase service_role key stored on the Mac. That key
bypasses database security, so it is meant for one person's own Supabase
project. See the README section on cloud sync before enabling it.
