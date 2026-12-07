"""Frontmost-app detection, and the AI polish instruction for each tone."""
from AppKit import NSWorkspace

TONE_PROMPTS = {
    "casual": "Use a relaxed, friendly, conversational tone.",
    "professional": "Use a clear, professional, courteous tone.",
    "technical": "Use precise technical language and keep code terms exact.",
}


def frontmost_app() -> str:
    """Lowercased 'name bundle-id' of the app the user is dictating into."""
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return ""
    return f"{app.localizedName() or ''} {app.bundleIdentifier() or ''}".lower()

