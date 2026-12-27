"""Pinned model downloads, with the Hugging Face download faked."""

from hushtype import config, transcriber


def test_default_models_are_pinned():
    for key in ("model", "fast_model", "translate_model"):
        revision = transcriber.MODEL_REVISIONS[config.DEFAULTS[key]]
        assert len(revision) == 40  # a full commit hash, never a branch


def test_pinned_model_downloads_at_its_commit(monkeypatch):
    calls = []

    def fake(repo_id, revision):
        calls.append((repo_id, revision))
        return f"/models/{revision}"

    monkeypatch.setattr(transcriber, "snapshot_download", fake)
    repo = "mlx-community/whisper-large-v3-turbo"
    assert (
        transcriber.model_path(repo) == "/models/" + transcriber.MODEL_REVISIONS[repo]
    )
    assert calls == [(repo, transcriber.MODEL_REVISIONS[repo])]


def test_other_models_are_left_to_mlx_whisper(monkeypatch):
    monkeypatch.setattr(transcriber, "snapshot_download", None)  # must not be called
    assert transcriber.model_path("someone/other-model") == "someone/other-model"


def test_progress_bars_start_no_resource_tracker():
    # HushType.app's interpreter refuses to run multiprocessing's tracker
    from multiprocessing import resource_tracker

    from tqdm.auto import tqdm

    import hushtype.transcriber  # noqa: F401  (sets tqdm's lock)

    for _ in tqdm(range(2), disable=False):
        pass
    assert resource_tracker._resource_tracker._pid is None


def test_graphics_cache_is_capped_before_the_model_loads(monkeypatch):
    # without a cap mlx keeps every freed buffer, and HushType grew to ~11 GB
    order = []
    monkeypatch.setattr(
        transcriber.mx, "set_cache_limit", lambda n: order.append(("limit", n))
    )
    monkeypatch.setattr(
        transcriber.mlx_whisper, "transcribe", lambda *a, **k: order.append("load")
    )
    monkeypatch.setattr(transcriber, "model_path", lambda repo: repo)
    t = transcriber.Transcriber("someone/model", "auto", "dictionary.txt")
    t.warmup()
    assert order == [("limit", transcriber.MLX_CACHE_LIMIT), "load"]
    assert transcriber.MLX_CACHE_LIMIT == 512 * 1024 * 1024
