"""Frontmost-app detection and app-aware tone selection for AI polish."""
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


def tone_for(app_str: str, app_tones: dict[str, str]) -> str | None:
    """Match the frontmost app against the configured app->tone map."""
    for key, tone in app_tones.items():
        if key.lower() in app_str:
            return TONE_PROMPTS.get(tone)
    return None
