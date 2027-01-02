from modules import importer, output_library_ops, output_render


def test_new_settings_survive_import_and_output():
    config = {
        "settings": {"allow_smart_fallback": False},
        "people_posters": {"render_limit": 10, "branch": None},
        "libraries": {"Movies": {"replace_overlaid_posters": ["plex", "tmdb"], "settings": {"allow_smart_fallback": False}, "operations": {"mass_genre_update": "tmdb"}}},
    }
    payload, _report = importer.prepare_import_payload(config, {"Movies"}, set())

    libraries = payload["libraries"]["libraries"]
    library_id = next(key.removesuffix("-library").removeprefix("mov-library_") for key in libraries if key.endswith("-library"))
    assert output_library_ops.build_top_level_fields(libraries, "mov", library_id)["replace_overlaid_posters"] == ["server", "tmdb"]
    assert output_library_ops.build_library_settings(libraries, "mov", library_id)["allow_smart_fallback"] is False

    sections = {"settings": payload["settings"]}
    output_render._split_people_posters(sections)
    assert sections["people_posters"] == {"people_posters": {"render_limit": 10}}
    assert sections["settings"]["settings"] == {"allow_smart_fallback": False}


def test_new_settings_reach_the_config(app, qs_module, monkeypatch):
    from flask import session

    from modules import output

    saved = {"150-settings": {"validated": True, "settings": {"allow_smart_fallback": "false", "people_posters_render_limit": "10", "people_posters_branch": ""}}}
    monkeypatch.setattr(output.persistence, "retrieve_settings", lambda stem: saved.get(stem, {"validated": False}))
    monkeypatch.setattr(output.helpers, "ensure_json_schema", lambda: None)
    monkeypatch.setattr(output.helpers, "check_for_update", lambda: {"kometa_branch": "develop", "branch": "develop", "local_version": "1", "running_on": "Local-Windows"})
    monkeypatch.setattr(output.helpers, "get_plex_summary", lambda: "")
    monkeypatch.setattr(output.helpers, "get_quickstart_settings_summary", lambda: [])
    monkeypatch.setattr(output.helpers, "get_library_summaries", lambda _names: "")

    with app.test_request_context("/step/900-kometa"):
        session["config_name"] = "pytest_kometa3"
        _ok, _first, _data, yaml_content, _errors = output.build_config("none", config_name="pytest_kometa3")

    assert "people_posters:\n  render_limit: 10" in yaml_content
    assert "allow_smart_fallback: false" in yaml_content


def test_settings_page_offers_new_settings(client):
    html = client.get("/step/150-settings").get_data(as_text=True)

    assert 'name="allow_smart_fallback"' in html
    assert html.index("people_posters_render_limit") > html.index('name="custom_repo"')


def test_imported_source_list_and_decimal_rating_survive_a_page_save(app):
    from modules import helpers, persistence

    config = {"libraries": {"Movies": {"reset_overlays": ["plex", "tmdb"], "operations": {"mass_audience_rating_update": ["imdb", 7.5]}}}}
    payload, _report = importer.prepare_import_payload(config, {"Movies"}, set())
    # A page save sends the stored library values back through the form cleaner.
    with app.test_request_context("/step/025-libraries"):
        libraries = helpers.build_config_dict("libraries", persistence.clean_form_data(payload["libraries"]["libraries"]))["libraries"]

    library_id = next(key.removesuffix("-library").removeprefix("mov-library_") for key in libraries if key.endswith("-library"))
    assert output_library_ops.build_top_level_fields(libraries, "mov", library_id)["reset_overlays"] == ["server", "tmdb"]
    assert output_library_ops.build_mass_metadata_update_operation(libraries, "mov", library_id)["ratings"]["audience"] == ["imdb", 7.5]
