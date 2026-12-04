import json
from pathlib import Path
import flowlocal.config as config


def test_defaults_complete():
    for key in ["hotkey", "model", "language", "cleanup", "dictionary_path",
                "min_duration_sec", "clipboard_restore_delay_sec", "sound_cues"]:
        assert key in config.DEFAULTS


def test_load_returns_defaults_when_no_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    cfg = config.load_config()
    assert cfg["hotkey"] == "alt_r"
    assert cfg["min_duration_sec"] == 0.4


def test_load_merges_partial_file_and_expands_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    (tmp_path / "config.json").write_text(json.dumps({"hotkey": "cmd_r"}))
    cfg = config.load_config()
    assert cfg["hotkey"] == "cmd_r"
    assert cfg["cleanup"] is True
    assert "~" not in cfg["dictionary_path"]


def test_save_then_load_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    cfg = config.load_config()
    cfg["sound_cues"] = False
    config.save_config(cfg)
    assert config.load_config()["sound_cues"] is False
