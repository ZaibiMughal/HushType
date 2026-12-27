import threading

import mlx.core as mx
import mlx_whisper
import numpy as np
import tqdm
from huggingface_hub import snapshot_download
from mlx_whisper.tokenizer import LANGUAGES as WHISPER_LANGUAGES

from hushtype.guards import build_initial_prompt, is_prompt_echo

# The download progress bars (tqdm) would otherwise make a multiprocessing
# lock, which starts a resource tracker process. HushType.app's interpreter
# refuses to run it (scripts/hushtype_python.c), and a thread lock is enough.
tqdm.tqdm.set_lock(threading.RLock())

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


# The exact model files HushType was tested with, by repository commit. These
# are downloaded at that commit, so a change upstream never reaches users
# unreviewed, and once downloaded no network check runs at launch. A model
# set by hand in config.json is fetched as mlx_whisper does it.
MODEL_REVISIONS = {
    "mlx-community/whisper-large-v3-turbo": "a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb",
    "mlx-community/whisper-small-mlx": "45f3915923c7a79a5a5b5a7d909d39aeb0e5630e",
}


def model_path(repo: str) -> str:
    """Local folder of a pinned model (downloaded on first use), or the repo
    name unchanged for any other model."""
    revision = MODEL_REVISIONS.get(repo)
    if revision is None:
        return repo
    return snapshot_download(repo_id=repo, revision=revision)


# Single-pass decoding: whisper's default retry ladder (temperature 0.0->1.0)
# silently multiplies latency on unclear audio; for live dictation a fast
# single pass plus our guards is the better trade.
_TUNED = dict(temperature=0.0, condition_on_previous_text=False)

# mlx keeps freed graphics buffers for reuse, by default up to almost all of
# memory, and dictations of different lengths keep asking for new sizes: the
# app grew to about 11 GB. 512 MB keeps the speed and gives the rest back.
MLX_CACHE_LIMIT = 512 * 1024 * 1024


class Transcriber:
    def __init__(self, model_repo: str, language: str, dictionary_path: str):
        self._repo = model_repo
        self._language = None if language == "auto" else language
        self._dictionary_path = dictionary_path
        self._task = None  # None => transcribe; "translate" => Whisper translate
        self._paths: dict[str, str] = {}
        self.retried = False  # the last transcribe() ran again without hints
        mx.set_cache_limit(MLX_CACHE_LIMIT)  # before any model loads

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

    def _path(self) -> str:
        if self._repo not in self._paths:
            self._paths[self._repo] = model_path(self._repo)
        return self._paths[self._repo]

    def warmup(self) -> None:
        """Trigger model download/load and compile GPU kernels."""
        mlx_whisper.transcribe(
            np.zeros(8000, dtype=np.float32),
            path_or_hf_repo=self._path(),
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
            path_or_hf_repo=self._path(),
            language=self._language,
            initial_prompt=prompt,
            **_TUNED,
            **extra,
        )
        return result["text"].strip()
