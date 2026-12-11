"""Trailing voice commands: 'and submit' at the end of a dictation presses
Enter after the paste."""

_TRAIL_PUNCT = " .!?,،۔"


def extract_command(text: str, phrases: list[str]) -> tuple[str, str | None]:
    """If text ends with a trigger phrase, strip it and return ("enter").

    Returns (text_without_command, action) where action is "enter" or None.
    Preserves the sentence-ending punctuation of the remaining text.
    """
    stripped = text.rstrip(_TRAIL_PUNCT)
    trailing = text[len(stripped) :].strip(" ,،")  # e.g. "." from "... and submit."
    low = stripped.lower()
    for phrase in phrases:
        p = phrase.lower().strip()
        if (
            low == p
            or low.endswith(" " + p)
            or low.endswith("," + p)
            or low.endswith(", " + p)
        ):
            remainder = stripped[: len(low) - len(p) - (0 if low == p else 1)]
            remainder = remainder.rstrip(" ,،")
            if (
                remainder
                and trailing
                and trailing in ".!?،۔"
                and not remainder.endswith(tuple(".!?،۔"))
            ):
                remainder += trailing
            return remainder, "enter"
    return text, None
