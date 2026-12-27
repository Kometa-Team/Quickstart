from html.parser import HTMLParser

import pytest

from modules import imagemaid


class ImageMaidForm(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.run_after_kometa = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and attrs.get("id") == "imagemaid_run_after_kometa":
            self.run_after_kometa = attrs


@pytest.mark.parametrize("value, expected", [(True, True), ("true", True), (False, False), ("false", False), (None, False)])
def test_run_after_kometa_normalizes_boolean_settings(value, expected):
    assert imagemaid.canonicalize_imagemaid_section({"run_after_kometa": value})["run_after_kometa"] is expected


def test_run_after_kometa_defaults_off_for_existing_configs():
    assert imagemaid.canonicalize_imagemaid_section({"plex_path": "P:/Plex", "mode": "report"})["run_after_kometa"] is False


def test_run_after_kometa_autosaves_and_reloads_for_selected_config(client, isolated_config_dir):
    from modules import database

    source_config = "pytest_imagemaid_source"
    target_config = "pytest_imagemaid_after_kometa"
    with client.session_transaction() as state:
        state["config_name"] = source_config

    initial = client.get("/step/915-imagemaid")
    assert initial.status_code == 200
    assert "checked" not in ImageMaidForm(initial.get_data(as_text=True)).run_after_kometa

    for enabled in (True, False):
        response = client.post(
            "/autosave-imagemaid",
            json={"config_name": target_config, "plex_path": "P:/Plex", "mode": "report", "run_after_kometa": enabled},
        )
        assert response.status_code == 200
        assert response.get_json()["success"] is True
        saved = database.retrieve_section_data(target_config, "imagemaid")[2]
        assert saved["imagemaid"]["run_after_kometa"] is enabled

        page = client.get("/step/915-imagemaid")
        assert page.status_code == 200
        checkbox = ImageMaidForm(page.get_data(as_text=True)).run_after_kometa
        assert checkbox["name"] == "imagemaid_run_after_kometa"
        assert ("checked" in checkbox) is enabled

    assert database.retrieve_section_data(source_config, "imagemaid")[2] is None


def test_run_after_kometa_is_not_an_imagemaid_cli_flag(tmp_path):
    parts = imagemaid.build_imagemaid_command_parts({"mode": "report", "run_after_kometa": True}, "http://plex", "token", imagemaid_root=tmp_path)
    assert not any("run-after-kometa" in part or "run_after_kometa" in part for part in parts if part.startswith("--"))
