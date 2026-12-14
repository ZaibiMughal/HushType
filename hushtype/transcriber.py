import mlx_whisper
import numpy as np
from mlx_whisper.tokenizer import LANGUAGES as WHISPER_LANGUAGES

from hushtype.guards import build_initial_prompt, is_prompt_echo

# Shown in the Language menu. Whisper knows about 100 languages (any code in
# WHISPER_LANGUAGES works); this is a short list of the most spoken ones.
MENU_LANGUAGES = [
    ("auto", "Auto detect"),
    ("en", "English"),
    ("ur", "Urdu"),
    ("hi", "Hindi"),
    ("ar", "Arabic"),
    ("bn", "Bengali"),
    ("pa", "Punjabi"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("pt", "Portuguese"),
    ("tr", "Turkish"),
    ("zh", "Chinese"),
    ("ja", "Japanese"),
]


def language_name(code: str) -> str:
    if code == "auto":
        return "Auto detect"
    return WHISPER_LANGUAGES.get(code, code).title()


def is_supported(code: str) -> bool:
    return code == "auto" or code in WHISPER_LANGUAGES


# Single-pass decoding: whisper's default retry ladder (temperature 0.0->1.0)
# silently multiplies latency on unclear audio; for live dictation a fast
# single pass plus our guards is the better trade.
_TUNED = dict(temperature=0.0, condition_on_previous_text=False)


class Transcriber:
    def __init__(self, model_repo: str, language: str, dictionary_path: str):
        self._repo = model_repo
        self._language = None if language == "auto" else language
        self._dictionary_path = dictionary_path
        self._task = None  # None => transcribe; "translate" => Whisper translate
        self.retried = False  # the last transcribe() ran again without hints

    def configure(self, model_repo: str, task: str | None = None) -> None:
        """Switch model/task; next transcribe() reloads (one-time cost per switch)."""
        self._repo = model_repo
        self._task = task

    def set_language(self, language: str) -> None:
        """ "auto" detects the language on every dictation; a code such as
        "ur" or "hi" forces that language and its script."""
        self._language = None if language == "auto" else language

    @property
    def model(self) -> str:
        return self._repo

    def warmup(self) -> None:
        """Trigger model download/load and compile GPU kernels."""
        mlx_whisper.transcribe(
            np.zeros(8000, dtype=np.float32),
            path_or_hf_repo=self._repo,
        )

    def transcribe(self, audio: np.ndarray, hints: tuple[str, ...] = ()) -> str:
        """hints: words seen on screen (names, projects) Whisper should
        expect to hear."""
        prompt = build_initial_prompt(self._dictionary_path, hints)
        text = self._run(audio, prompt)
        self.retried = bool(prompt) and is_prompt_echo(text)
        if self.retried:
            # Rare, but an echo replaces the speech. Spelling of names is
            # still fixed afterwards by context.snap.
            text = self._run(audio, None)
        return text

    def _run(self, audio: np.ndarray, prompt: str | None) -> str:
        extra = {"task": self._task} if self._task else {}
        result = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self._repo,
            language=self._language,
            initial_prompt=prompt,
            **_TUNED,
            **extra,
        )
        return result["text"].strip()
