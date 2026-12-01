import json
import re
from pathlib import Path

import jsonschema
import pytest

from modules import database, importer, output, path_validation, unused_assets_report
from modules.output_libraries_data import extract_libraries_bundle


@pytest.mark.parametrize("media,prefix", [("movie", "mov"), ("show", "sho")])
@pytest.mark.parametrize(
    "value,expected",
    [(True, True), ({}, True), ({"path": "reports/unused.yml"}, {"path": "reports/unused.yml"}), (False, None), (None, None)],
)
def test_import_and_export_forms(app, media, prefix, value, expected):
    source = {"libraries": {"My Library": {"operations": {"unused_assets_report": value}}}}
    payload, _ = importer.prepare_import_payload(source, {"My Library"} if media == "movie" else set(), {"My Library"} if media == "show" else set())
    stored = payload["libraries"]["libraries"]
    library_key = f"{prefix}-library_mylibrary-library"
    stored[library_key] = "My Library"
    with app.test_request_context():
        section = output.build_libraries_section(**extract_libraries_bundle(stored).to_section_kwargs())
    operations = section["libraries"]["My Library"].get("operations", {})
    assert operations.get("unused_assets_report") == expected


def test_disabled_report_keeps_saved_path_out_of_yaml(app):
    stored = {
        "mov-library_1-library": "Movies",
        "mov-library_1-attribute_unused_assets_report_enabled": False,
        "mov-library_1-attribute_unused_assets_report_path": "reports/unused.yml",
    }
    with app.test_request_context():
        section = output.build_libraries_section(**extract_libraries_bundle(stored).to_section_kwargs())
    assert "unused_assets_report" not in section["libraries"]["Movies"].get("operations", {})
    assert stored["mov-library_1-attribute_unused_assets_report_path"] == "reports/unused.yml"


def test_lazy_card_save_reload_and_library_isolation(app, client, isolated_config_dir, monkeypatch, library_routes_module):
    config_name = "unused_report"
    with client.session_transaction() as state:
        state["config_name"] = config_name
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_1", "name": "Movies", "type": "movie"}], [{"id": "sho-library_2", "name": "Shows", "type": "show"}], {"plex_pass": False}),
    )
    data = {
        "mov-library_1-library": "Movies",
        "sho-library_2-library": "Shows",
        "sho-library_2-attribute_unused_assets_report_enabled": True,
        "sho-library_2-attribute_unused_assets_report_path": "other.yml",
    }
    database.save_section_data(name=config_name, section="libraries", validated=True, user_entered=True, data={"libraries": data})
    values = {
        "mov-library_1-library": "Movies",
        "mov-library_1-attribute_unused_assets_report_enabled": "true",
        "mov-library_1-attribute_unused_assets_report_path": "reports/movies.yml",
    }
    response = client.post("/autosave_library/mov-library_1", json=values)
    assert response.status_code == 200 and response.json["success"]
    stored = database.retrieve_section_data(config_name, "libraries")[2]["libraries"]
    assert stored["sho-library_2-attribute_unused_assets_report_path"] == "other.yml"
    with app.test_request_context():
        section = output.build_libraries_section(**extract_libraries_bundle(stored).to_section_kwargs())
    assert section["libraries"]["Movies"]["operations"]["unused_assets_report"] == {"path": "reports/movies.yml"}
    assert section["libraries"]["Shows"]["operations"]["unused_assets_report"] == {"path": "other.yml"}
    page = client.get("/library_fragment/mov-library_1")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'data-library-override-label="Unused Assets Report"' in html
    assert re.search(r'id="mov-library_1-attribute_unused_assets_report_enabled"[^>]*checked', html)
    assert 'value="reports/movies.yml"' in html
    assert 'name="mov-library_1-attribute_unused_assets_report_path"' in html
    assert 'data-default=""' in html
    assert "Targeted item runs skip the report" in html


@pytest.mark.parametrize(
    "platform,value,valid",
    [
        ("linux", "reports/unused.yml", True),
        ("linux", "/config/unused.yml", True),
        ("windows", r"C:\\reports\\unused.yml", True),
        ("windows", r"\\server\share\unused.yml", True),
        ("windows", "bad|name.yml", False),
    ],
)
def test_shared_path_rule(app, platform, value, valid):
    with app.app_context():
        errors = path_validation.validate_payload({"mov-library_1-attribute_unused_assets_report_path": value}, platform_key=platform)
    assert (not errors) is valid


def test_runtime_compatibility_and_cached_schema(app, monkeypatch, tmp_path):
    root = tmp_path / "kometa"
    (root / "modules").mkdir(parents=True)
    (root / "kometa.py").write_text("")
    monkeypatch.setattr(unused_assets_report.helpers, "get_kometa_install_mode", lambda: "existing")
    monkeypatch.setattr(unused_assets_report.helpers, "get_kometa_root_path", lambda: root)
    (root / "modules" / "config.py").write_text("unused_assets_report")
    (root / "modules" / "operations.py").write_text("run_unused_assets_report")
    assert unused_assets_report.runtime_support()["supported"] is False
    config = {"libraries": {"Movies": {"operations": {"unused_assets_report": True}}}}
    assert unused_assets_report.configuration_errors(config, {"mov-library_1-library": "Movies", "mov-library_1-attribute_unused_assets_report_confirmed": True})
    (root / "modules" / "asset_audit.py").write_text("")
    assert unused_assets_report.runtime_support()["supported"] is True
    assert unused_assets_report.configuration_errors(config, {}) == []
    monkeypatch.setattr(unused_assets_report.helpers, "get_kometa_install_mode", lambda: "external")
    assert unused_assets_report.configuration_errors(config, {})
    assert not unused_assets_report.configuration_errors(config, {"mov-library_1-library": "Movies", "mov-library_1-attribute_unused_assets_report_confirmed": True})
    monkeypatch.setattr(unused_assets_report.persistence, "get_library_names", lambda _section: {"1": "Movies", "2": "Other"})
    selected = {"mov-library_1-library": "true", "mov-library_2-library": "true", "mov-library_2-attribute_unused_assets_report_confirmed": True}
    with app.test_request_context():
        assert unused_assets_report.configuration_errors(config, selected)
        selected["mov-library_1-attribute_unused_assets_report_confirmed"] = True
        assert not unused_assets_report.configuration_errors(config, selected)
    schema = json.loads((Path(__file__).parent / "fixtures/schema/config-schema.json").read_text(encoding="utf-8"))
    unused_assets_report.extend_config_schema(schema)
    validator = jsonschema.Draft7Validator({"$ref": "#/definitions/operations", "definitions": schema["definitions"]})
    for value in (True, False, {}, {"path": "report.yml"}):
        assert not list(validator.iter_errors({"unused_assets_report": value}))
    assert list(validator.iter_errors({"unused_assets_report": {"other": True}}))
