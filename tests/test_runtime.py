from hushtype import runtime


def test_fallback_notification_never_puts_the_message_in_the_script(monkeypatch):
    def broken(*a):
        raise RuntimeError("no bundle")

    calls = []
    monkeypatch.setattr(runtime.rumps, "notification", broken)
    monkeypatch.setattr(runtime.subprocess, "Popen", lambda args: calls.append(args))
    message = 'Saved: "x" & (do shell script "touch /tmp/pwned") & "'
    runtime._notify_now(message)
    (args,) = calls
    assert args[0] == "/usr/bin/osascript" and args[-1] == message
    script = " ".join(args[1:-1])
    assert "do shell script" not in script and "item 1 of argv" in script
