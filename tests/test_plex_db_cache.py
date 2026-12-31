import pytest

from modules.plex_db_cache import cache_error, config_cache_error


@pytest.mark.parametrize("value", ["0", "8", "1024", 0, 8, 1024, ""])
def test_valid_setup_values(value):
    assert cache_error(value) is None


@pytest.mark.parametrize("value", ["7", "1025", "2048", "8.5", 8.5, "abc", True, -1])
def test_invalid_setup_values(value):
    assert "8 to 1024 MB" in cache_error(value)


@pytest.mark.parametrize("version,blocked", [("3.0.0", False), ("2.5.5", True), ("unknown", True)])
def test_out_of_range_only_blocks_kometa_that_does_not_clamp(version, blocked):
    assert bool(cache_error(2048, version)) is blocked
    assert cache_error(-1, version)


def test_omitted_config_cache_is_valid():
    assert config_cache_error({"plex": {}}) is None


def test_invalid_effective_config_blocks_run(client, tmp_path, monkeypatch, qs_module):
    config = tmp_path / "config.yml"
    config.write_text("plex:\n  db_cache: 2048\n", encoding="utf-8")
    monkeypatch.setattr(qs_module.helpers, "get_kometa_root_path", lambda: tmp_path)
    response = client.post("/start-kometa", json={"command": "python kometa.py --config config.yml"})
    assert response.status_code == 400
    assert response.get_json()["blocked_by"] == "plex_db_cache"
    assert "8 to 1024 MB" in response.get_json()["error"]
    spaced = tmp_path / "config with space.yml"
    spaced.write_text("plex:\n  db_cache: 2048\n", encoding="utf-8")
    response = client.post("/start-kometa", json={"command": f'python kometa.py --config "{spaced}"'})
    assert response.status_code == 400
    assert response.get_json()["blocked_by"] == "plex_db_cache"


def test_legacy_cache_import_preview_preserves_value_and_warns(client):
    from io import BytesIO

    response = client.post(
        "/import-config/preview",
        data={"config_name": "legacy_cache_2048", "file": (BytesIO(b"plex:\n  db_cache: 2048\nsettings:\n  cache: true\n"), "config.yml")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    data = response.get_json()
    assert "2048" in data["cache_warning"]
    assert "8 to 1024 MB" in data["cache_warning"]
    assert "2048" in data["annotated_report"]


def test_legacy_cache_import_can_be_confirmed_and_corrected(client, isolated_config_dir, monkeypatch, qs_module):
    from io import BytesIO
    from modules import database

    name = "legacy_cache_correction"
    preview = client.post(
        "/import-config/preview",
        data={"config_name": name, "file": (BytesIO(b"plex:\n  db_cache: 2048\nsettings:\n  cache: true\n"), "config.yml")},
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200, preview.get_json()
    confirm = client.post("/import-config/confirm", json={"token": preview.get_json()["token"]})
    assert confirm.status_code == 200, confirm.get_json()
    _, _, saved = database.retrieve_section_data(name, "plex")
    assert str(saved["plex"]["db_cache"]) == "2048"
    with client.session_transaction() as sess:
        sess["config_name"] = name
    invalid = client.post("/step/010-plex", data={"plex_db_cache": "2048"}, headers={"Referer": "http://localhost/step/010-plex", "X-QS-Autosave-Only": "1"})
    assert invalid.status_code == 400
    valid = client.post("/step/010-plex", data={"plex_db_cache": "1024"}, headers={"Referer": "http://localhost/step/010-plex", "X-QS-Autosave-Only": "1"})
    assert valid.status_code == 200
    _, _, saved = database.retrieve_section_data(name, "plex")
    assert saved["plex"]["db_cache"] == 1024
    generated = isolated_config_dir / "corrected.yml"
    generated.write_text("plex:\n  db_cache: 1024\n", encoding="utf-8")
    monkeypatch.setattr(qs_module.helpers, "is_kometa_running", lambda: False)
    monkeypatch.setattr(qs_module, "_find_running_kometa_process", lambda: None)
    monkeypatch.setattr(qs_module, "_get_active_work_blocker", lambda *_: None)
    monkeypatch.setattr(qs_module, "_resolve_maintenance_window_live", lambda **_: (None, None, None))
    monkeypatch.setattr(qs_module, "_resolve_maintenance_window_from_db", lambda **_: (None, None, None))
    monkeypatch.setattr(qs_module, "_is_within_maintenance_window", lambda *_: False)
    monkeypatch.setattr(qs_module, "_launch_kometa_command", lambda *_args, **_kwargs: (True, 12345))
    run = client.post("/start-kometa", json={"command": f'python kometa.py --config "{generated}"'})
    assert run.status_code == 200, run.get_json()


def test_builtin_logscan_emits_cache_warning_without_memory():
    from modules.logscan import LogscanAnalyzer
    from modules.logscan_recommendations_engine import make_recommendations

    analyzer = LogscanAnalyzer()
    messages, _ = make_recommendations(analyzer, "[config.py:1] [INFO] | Plex DB cache setting: 2048 MB |", None)
    text = " ".join(entry["message"] for entry in messages)
    assert "2048 MB" in text
    assert "8\u20131024 MB" in text
    assert "plex.db_cache" in text


def test_run_screen_blocks_invalid_generated_yaml_until_corrected(client, isolated_config_dir, monkeypatch, qs_module):
    state = {"value": 2048, "saved": []}
    monkeypatch.setattr(
        qs_module,
        "_build_final_gate",
        lambda *_args, **_kwargs: {
            "stage": "kometa",
            "todo_count": 0,
            "todo_blockers": [],
            "bulk_validation_fresh": True,
            "bulk_validation_at": qs_module.utc_now_iso(),
            "validation_ttl_hours": 12,
            "can_build_config": True,
            "config_valid": True,
        },
    )
    monkeypatch.setattr(
        qs_module.output,
        "build_config",
        lambda *_args, **_kwargs: (True, None, {"plex": {"plex": {"db_cache": state["value"]}}}, f"plex:\n  db_cache: {state['value']}\n", []),
    )
    monkeypatch.setattr(qs_module, "_normalize_generated_config_library_files", lambda data, _: (data, False, []))
    monkeypatch.setattr(qs_module.helpers, "save_to_named_config", lambda yaml, *_: state["saved"].append(yaml) or "test.yml")
    with client.session_transaction() as sess:
        sess["config_name"] = "cache_run_screen"
    response = client.get("/step/900-kometa")
    assert response.status_code == 200
    assert b"8 to 1024 MB" in response.data
    assert state["saved"] == []
    state["value"] = 1024
    response = client.get("/step/900-kometa")
    assert response.status_code == 200
    assert len(state["saved"]) == 1


def test_plex_setup_page_shows_range(client):
    response = client.get("/step/010-plex")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'min="0" step="1"' in html
    assert "whole numbers from 8 to 1024 MB" in html
