# Security

## Reporting a vulnerability

Please report security problems privately through GitHub: open the
**Security** tab of this repository and choose **Report a vulnerability**.
Do not open a public issue. You will get a reply within a week.

## What HushType stores

- `~/Library/Application Support/HushType/`: settings, dictation history, the last 5 recordings, saved
  recordings and saved recordings.
- `~/Library/Logs/HushType.log`: timings and sizes, never dictated text.

HushType needs Microphone, Input Monitoring and Accessibility permissions.
It listens to the hotkey only and does not record keystrokes.
