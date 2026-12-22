import json

import hushtype.config as config


def test_defaults_complete():
    for key in [
        "hotkey",
        "model",
        "language",
        "cleanup",
        "dictionary_path",
        "min_duration_sec",
        "clipboard_restore_delay_sec",
        "sound_cues",
    ]:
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


def test_migrate_moves_old_folder_and_rewrites_saved_paths(tmp_path):
    import json

    from hushtype.config import migrate_legacy_dir

    old, new = tmp_path / ".flowlocal", tmp_path / "Support" / "HushType"
    (old / "snippets" / "a").mkdir(parents=True)
    (old / "history.jsonl").write_text('{"text": "hi"}\n')
    (old / "snippets" / "a" / "snippet.md").write_text("saved")
    (old / "config.json").write_text(
        json.dumps(
            {
                "dictionary_path": "~/.flowlocal/dictionary.txt",
                "other": str(old / "x.txt"),
                "hotkey": "alt_r",
            }
        )
    )
    assert migrate_legacy_dir(new, old) is True
    assert not old.exists()
    assert (new / "history.jsonl").read_text() == '{"text": "hi"}\n'
    assert (new / "snippets" / "a" / "snippet.md").read_text() == "saved"
    cfg = json.loads((new / "config.json").read_text())
    assert cfg["dictionary_path"] == str(new / "dictionary.txt")
    assert cfg["other"] == str(new / "x.txt")
    assert cfg["hotkey"] == "alt_r"


def test_migrate_never_overwrites_an_existing_new_folder(tmp_path):
    from hushtype.config import migrate_legacy_dir

    old, new = tmp_path / ".flowlocal", tmp_path / "HushType"
    old.mkdir()
    (old / "history.jsonl").write_text("old")
    new.mkdir()
    (new / "history.jsonl").write_text("new")
    assert migrate_legacy_dir(new, old) is False
    assert (new / "history.jsonl").read_text() == "new"
    assert (old / "history.jsonl").read_text() == "old"


def test_migrate_moves_into_an_empty_new_folder(tmp_path):
    from hushtype.config import migrate_legacy_dir

    old, new = tmp_path / ".flowlocal", tmp_path / "Support" / "HushType"
    old.mkdir()
    (old / "history.jsonl").write_text("kept")
    new.mkdir(parents=True)  # left behind empty, for example by an earlier build

    assert migrate_legacy_dir(new, old) is True
    assert (new / "history.jsonl").read_text() == "kept"
    assert not old.exists()


def test_migrate_does_nothing_without_an_old_folder(tmp_path):
    from hushtype.config import migrate_legacy_dir

    assert migrate_legacy_dir(tmp_path / "HushType", tmp_path / ".flowlocal") is False
    assert not (tmp_path / "HushType").exists()


def test_migrate_keeps_data_when_config_is_corrupt(tmp_path):
    from hushtype.config import migrate_legacy_dir

    old, new = tmp_path / ".flowlocal", tmp_path / "HushType"
    old.mkdir()
    (old / "config.json").write_text("{not json")
    assert migrate_legacy_dir(new, old) is True
    assert (new / "config.json").read_text() == "{not json"


def test_new_install_keeps_7_days_of_history(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    assert config.load_config()["recent_days"] == 7


def test_update_keeps_history_with_no_age_limit(tmp_path, monkeypatch):
    # a settings file from before the span setting: history then had no age
    # limit, so an update must not start deleting by age without asking
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    (tmp_path / "config.json").write_text(json.dumps({"hotkey": "cmd_r"}))
    cfg = config.load_config()
    assert cfg["recent_days"] is None
    config.save_config(cfg)  # and it stays that way after saving
    assert config.load_config()["recent_days"] is None
    (tmp_path / "config.json").write_text(json.dumps({"recent_days": 1}))
    assert config.load_config()["recent_days"] == 1


def test_settings_file_that_is_not_an_object_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    (tmp_path / "config.json").write_text("[1, 2]")
    assert config.load_config()["hotkey"] == "alt_r"
