import json
from pathlib import Path
from unittest.mock import Mock

import jsonschema
import pytest
import requests
from flask import session
from werkzeug.datastructures import MultiDict

from modules import helpers, importer, output, persistence, validations_services
from modules.output_render import _dump_config_sections
from modules.workspace_step_status import _derive_step_status


def test_listrr_validation_uses_authoritative_connection_contract(client, monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {"items": []}
    get = Mock(return_value=response)
    monkeypatch.setattr(validations_services.requests, "get", get)
    result = client.post("/validate_listrr", json={"listrr_apikey": " secret "})
    assert result.status_code == 200 and result.json["valid"] is True
    get.assert_called_once_with("https://listrr.pro/api/List/My/1", headers={"Authorization": "APIKEY secret"}, timeout=10, allow_redirects=False)


@pytest.mark.parametrize("status,body", [(401, {}), (403, {}), (302, {}), (429, {}), (500, {}), (200, []), (200, ValueError("secret"))])
def test_listrr_validation_rejects_bad_responses_without_leaking_key(client, monkeypatch, status, body):
    response = Mock(status_code=status)
    if isinstance(body, Exception):
        response.json.side_effect = body
    else:
        response.json.return_value = body
    monkeypatch.setattr(validations_services.requests, "get", Mock(return_value=response))
    result = client.post("/validate_listrr", json={"listrr_apikey": "secret"})
    assert result.status_code >= 400 and result.json["valid"] is False
    assert "secret" not in result.get_data(as_text=True)


def test_listrr_blank_and_network_errors_are_safe(client, monkeypatch):
    get = Mock(side_effect=requests.Timeout("secret"))
    monkeypatch.setattr(validations_services.requests, "get", get)
    assert client.post("/validate_listrr", json={"listrr_apikey": " "}).status_code == 400
    get.assert_not_called()
    result = client.post("/validate_listrr", json={"listrr_apikey": "secret"})
    assert result.status_code == 400 and "secret" not in result.get_data(as_text=True)


def test_listrr_save_import_export_and_redaction(app, client, isolated_config_dir, monkeypatch, capsys):
    name = "listrr_test"
    with client.session_transaction() as sess:
        sess["config_name"] = name
    monkeypatch.setitem(app.config, "QS_DEBUG", True)
    with app.test_request_context("/step/061-listrr"):
        session["config_name"] = name
        persistence.save_settings("061-listrr", MultiDict({"listrr_apikey": "001234", "listrr_validated": "true"}))
        assert persistence.retrieve_settings("061-listrr")["listrr"]["apikey"] == "001234"
        sections, headers = output.retrieve_config_sections("single line")
        yaml = _dump_config_sections(sections, headers, "single line", name)
    assert "listrr:" in yaml and "apikey: '001234'" in yaml
    assert "001234" not in helpers.redact_sensitive_data(yaml)
    payload, _ = importer.prepare_import_payload({"listrr": {"apikey": "001234"}}, set(), set())
    assert payload["listrr"]["listrr"] == {"apikey": "001234"}
    page = client.get("/step/061-listrr")
    assert page.status_code == 200 and b'type="password"' in page.data and b"listrr-pro.png" in page.data
    assert b'value="001234"' in page.data
    with app.test_request_context("/step/061-listrr"):
        session["config_name"] = "other_listrr_test"
        assert not persistence.retrieve_settings("061-listrr")["listrr"].get("apikey")
    assert "001234" not in capsys.readouterr().out
    for path in (isolated_config_dir / "debug_logs").glob("061-listrr*.json"):
        assert "001234" not in path.read_text(encoding="utf-8")


def test_listrr_optional_status_and_redacted_import():
    assert _derive_step_status("061-listrr", "optional", {}, True) == "unknown"
    payload, _ = importer.prepare_import_payload({"listrr": {"apikey": "(redacted)"}}, set(), set())
    assert "listrr" not in payload


def test_listrr_schema_accepts_only_the_supported_api_key():
    schema = json.loads((Path(__file__).parent / "fixtures/schema/config-schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft7Validator({"$ref": "#/definitions/listrr-api", "definitions": schema["definitions"]})
    assert not list(validator.iter_errors({"apikey": "001234"}))
    assert list(validator.iter_errors({"api_key": "001234"}))
    assert list(validator.iter_errors({"apikey": "001234", "cache_expiration": 60}))


def test_listrr_builders_in_referenced_collection_files_are_preserved(app):
    values = ["0123456789abcdef01234567", {"url": "https://listrr.pro/Lists/ShowMovieList/0123456789abcdef01234567", "sort_by": "release.desc", "limit": 0}]
    entry = {"file": "config/collections/listrr.yml", "template_variables": {"listrr_list": values, "listrr_list_details": values}}
    payload, _ = importer.prepare_import_payload({"libraries": {"Movies": {"collection_files": [entry]}}}, {"Movies"}, set())
    stored = payload["libraries"]["libraries"]
    saved = json.loads(stored["mov-library_movies-collection_files"])
    assert saved[0]["template_variables"] == entry["template_variables"]
    from modules.output_collections import _parse_collection_file_block_entries

    assert _parse_collection_file_block_entries(json.dumps(saved)) == [entry]
