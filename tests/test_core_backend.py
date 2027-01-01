import builtins
import json
import os
import re

import pytest


def _contains_dummy_field(value, expected):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "dummy_field" and item == expected:
                return True
            if _contains_dummy_field(item, expected):
                return True
    elif isinstance(value, list):
        return any(_contains_dummy_field(item, expected) for item in value)
    return False


def test_config_round_trip_all_steps(client, isolated_config_dir, monkeypatch, app, qs_module):
    from modules import database, helpers, persistence

    config_name = "pytest_config"

    # Avoid heavy YAML generation in the final step during this sweep
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_, **__: (True, None, {}, "test: true\n", []))

    with app.app_context():
        templates = helpers.get_template_list()
    assert templates

    core_sections = {"plex", "tmdb", "libraries", "settings"}

    for rec in templates.values():
        step_name = rec["stem"]
        source, source_name = persistence.extract_names(step_name)

        resp = client.post(
            f"/step/{step_name}",
            data={"configSelector": config_name, "dummy_field": f"val-{source_name}"},
            headers={"Referer": f"http://localhost/step/{step_name}"},
        )
        assert resp.status_code in (200, 302)

        with app.app_context():
            validated, user_entered, data = database.retrieve_section_data(config_name, source_name)
        if source_name in core_sections:
            assert data is not None
            assert data.get(source_name, {}).get("dummy_field") == f"val-{source_name}"
            assert user_entered is True
        elif data is not None:
            assert _contains_dummy_field(data.get(source_name, {}), f"val-{source_name}")


def test_step_rejects_invalid_path_payload(client, isolated_config_dir):
    from modules import database

    config_name = "pytest_invalid_path"
    step_name = "150-settings"

    resp = client.post(
        f"/step/{step_name}",
        data={"configSelector": config_name, "temp_path": "relative/path"},
        headers={"Referer": f"http://localhost/step/{step_name}"},
    )
    assert resp.status_code == 200
    assert b"Invalid values:" in resp.data

    validated, user_entered, data = database.retrieve_section_data(config_name, "settings")
    assert data is None
    assert validated is False
    assert user_entered is False


def test_step_rejects_invalid_auto_sort_hubs_payload(client, isolated_config_dir):
    from modules import database

    config_name = "pytest_invalid_auto_sort_hubs"
    step_name = "150-settings"

    resp = client.post(
        f"/step/{step_name}",
        data={"configSelector": config_name, "auto_sort_hubs": "bogus"},
        headers={"Referer": f"http://localhost/step/{step_name}"},
    )
    assert resp.status_code == 200
    assert b"auto_sort_hubs must be one of" in resp.data

    validated, user_entered, data = database.retrieve_section_data(config_name, "settings")
    assert data is None
    assert validated is False
    assert user_entered is False


def test_settings_page_disables_auto_sort_hubs_without_plex_pass(client, monkeypatch, qs_module):
    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        data = original_retrieve_settings(target)
        if target == "150-settings":
            data.setdefault("settings", {})["auto_sort_hubs"] = "alpha"
        elif target == "010-plex":
            data.setdefault("plex", {})["telemetry"] = {"plex_pass": False}
        elif target == "plex_telemetry":
            data["plex_telemetry"] = {"plex_pass": False}
        return data

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/step/150-settings")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    match = re.search(r'<select class="form-select" id="auto_sort_hubs"([^>]*)>', html)
    assert match is not None
    attrs = match.group(1)
    assert 'disabled aria-disabled="true"' in attrs
    assert 'name="auto_sort_hubs"' not in attrs
    assert 'name="auto_sort_hubs" value="alpha"' in html
    assert "Requires Plex Pass. Validate Plex first if this should be available." in html


def test_settings_page_enables_auto_sort_hubs_with_plex_pass(client, monkeypatch, qs_module):
    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        data = original_retrieve_settings(target)
        if target == "150-settings":
            data.setdefault("settings", {})["auto_sort_hubs"] = "configured.desc"
        elif target == "010-plex":
            data.setdefault("plex", {})["telemetry"] = {"plex_pass": True}
        elif target == "plex_telemetry":
            data["plex_telemetry"] = {"plex_pass": True}
        return data

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/step/150-settings")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    match = re.search(r'<select class="form-select" id="auto_sort_hubs"([^>]*)>', html)
    assert match is not None
    attrs = match.group(1)
    assert 'name="auto_sort_hubs"' in attrs
    assert "disabled" not in attrs
    assert 'value="configured.desc" selected' in html


def test_mal_page_preserves_distinct_authorization_hidden_fields(client, monkeypatch, qs_module):
    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "140-mal":
            return {
                "validated": True,
                "validated_at": "2026-07-20T00:00:00Z",
                "user_entered": True,
                "code_verifier": "verifier",
                "mal": {
                    "client_id": "client-id",
                    "client_secret": "client-secret",
                    "cache_expiration": 60,
                    "authorization": {
                        "access_token": "MAL-AT",
                        "token_type": "Bearer",
                        "expires_in": 2592000,
                        "refresh_token": "MAL-RT",
                    },
                },
            }
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/step/140-mal")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    for field_id, expected in {
        "access_token": "MAL-AT",
        "token_type": "Bearer",
        "expires_in": "2592000",
        "refresh_token": "MAL-RT",
    }.items():
        match = re.search(rf'id="{field_id}"[^>]+value="([^"]*)"', html)
        assert match is not None
        assert match.group(1) == expected


def test_validate_library_auto_sort_hubs_rejects_invalid_value(qs_module):
    errors = qs_module._validate_library_auto_sort_hubs(
        {
            "mov-library_movies-library": "Movies",
            "mov-library_movies-top_level_auto_sort_hubs": "bogus",
        },
        ["mov-library_movies"],
    )

    assert errors == ["Movies: auto_sort_hubs must be one of: alpha, alpha.desc, configured, configured.desc, random, sort_title, sort_title.desc"]


def test_library_fragment_disables_auto_sort_hubs_without_plex_pass(client, monkeypatch, qs_module, library_routes_module):
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_movies", "name": "Movies", "type": "movie"}], [], {"plex_pass": False}),
    )
    monkeypatch.setattr(library_routes_module, "_migrate_legacy_playlist_libraries_to_library_toggles", lambda *_args: set())
    monkeypatch.setattr(library_routes_module, "_build_preview_image_data", lambda: {"movie": {}, "show": {}})

    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "025-libraries":
            return {"libraries": {"mov-library_movies-top_level_auto_sort_hubs": "alpha"}}
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/library_fragment/mov-library_movies")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    match = re.search(r'<select class="form-select" id="mov-library_movies-top_level_auto_sort_hubs"([^>]*)>', html)
    assert match is not None
    attrs = match.group(1)
    assert 'disabled aria-disabled="true"' in attrs
    assert 'name="mov-library_movies-top_level_auto_sort_hubs"' not in attrs
    assert 'name="mov-library_movies-top_level_auto_sort_hubs" value="alpha"' in html
    assert "Requires Plex Pass. Validate Plex first if this should be available." in html


def test_library_fragment_defers_heavy_collection_and_overlay_sections(client, monkeypatch, qs_module, library_routes_module):
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_movies", "name": "Movies", "type": "movie"}], [], {"plex_pass": True}),
    )
    monkeypatch.setattr(library_routes_module, "_migrate_legacy_playlist_libraries_to_library_toggles", lambda *_args: set())
    monkeypatch.setattr(
        library_routes_module.helpers,
        "load_quickstart_config",
        lambda filename: (
            [
                {
                    "accordion": "Award Collections",
                    "collections": [
                        {
                            "id": "collection_award",
                            "media_types": ["movie"],
                            "template_variables": [
                                {"key": "style", "type": "text_input", "default": "default"},
                            ],
                        }
                    ],
                }
            ]
            if filename == "quickstart_collections.json"
            else {}
        ),
    )
    monkeypatch.setattr(
        library_routes_module.helpers,
        "load_quickstart_overlay_config",
        lambda: [
            {
                "accordion": "Media Overlays",
                "overlays": [
                    {
                        "id": "overlay_resolution",
                        "media_types": ["movie"],
                        "template_variables": {
                            "style": {"input_type": "select", "default": "default"},
                        },
                    }
                ],
            }
        ],
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_preview_image_data",
        lambda: (_ for _ in ()).throw(AssertionError("Initial library fragment should defer preview image data")),
    )

    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "025-libraries":
            return {
                "libraries": {
                    "mov-library_movies-library": "Movies",
                    "mov-library_movies-template_collection_award_style": "custom",
                    "mov-library_movies-movie-overlay_resolution": "true",
                    "mov-library_movies-movie-template_overlay_resolution[style]": "custom",
                }
            }
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/library_fragment/mov-library_movies")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-library-lazy-section="collections"' in html
    assert 'data-library-lazy-section="overlays"' in html
    assert html.count('data-lazy-override-count="1"') == 2
    assert "Open this section to load collection settings." in html
    assert "Open this section to load overlay settings." in html


def test_library_fragment_lazy_overlay_count_ignores_inactive_overlay_values(client, monkeypatch, qs_module, library_routes_module):
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_movies", "name": "Movies", "type": "movie"}], [], {"plex_pass": True}),
    )
    monkeypatch.setattr(library_routes_module, "_migrate_legacy_playlist_libraries_to_library_toggles", lambda *_args: set())
    monkeypatch.setattr(library_routes_module.helpers, "load_quickstart_config", lambda _filename: [])
    monkeypatch.setattr(
        library_routes_module.helpers,
        "load_quickstart_overlay_config",
        lambda: [
            {
                "accordion": "Media Overlays",
                "overlays": [
                    {
                        "id": "overlay_content_rating_commonsense",
                        "media_types": ["movie"],
                        "template_variables": {
                            "style": {"input_type": "select", "default": "default"},
                        },
                    }
                ],
            }
        ],
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_preview_image_data",
        lambda: (_ for _ in ()).throw(AssertionError("Initial library fragment should defer preview image data")),
    )

    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "025-libraries":
            return {
                "libraries": {
                    "mov-library_movies-library": "Movies",
                    "mov-library_movies-movie-overlay_content_rating_commonsense": "false",
                    "mov-library_movies-movie-template_overlay_content_rating_commonsense[style]": "custom",
                }
            }
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/library_fragment/mov-library_movies")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'data-library-lazy-section="overlays"' in html
    assert 'data-lazy-override-count="0"' in html


def test_collection_section_entries_endpoint_uses_server_data(client, monkeypatch, qs_module, library_routes_module):
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_movies", "name": "Movies", "type": "movie"}], [], {"plex_pass": True}),
    )
    monkeypatch.setattr(
        library_routes_module.helpers,
        "load_quickstart_config",
        lambda _filename: [
            {
                "accordion": "Awards",
                "collections": [
                    {
                        "id": "collection_oscars",
                        "label": "Academy Awards",
                        "media_types": ["movie"],
                        "template_variables": [{"key": "collection_section", "type": "text_input", "default": "130"}],
                    }
                ],
            },
            {
                "accordion": "Other",
                "collections": [
                    {
                        "id": "collection_collectionless",
                        "label": "Collectionless",
                        "media_types": ["movie", "show"],
                        "template_variables": [{"key": "collection_section", "type": "text_input", "default": "999"}],
                    }
                ],
            },
        ],
    )
    monkeypatch.setattr(
        qs_module.persistence,
        "retrieve_settings",
        lambda _target: {
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-collection_collectionless": True,
                "mov-library_movies-template_collection_collectionless_collection_section": "010",
            }
        },
    )

    resp = client.post(
        "/library_fragment/mov-library_movies/collection_section_entries",
        json={
            "source_payload": {
                "__loaded_sections": [],
                "mov-library_movies-library": "Movies",
                "mov-library_movies-collection_oscars": "true",
                "mov-library_movies-template_collection_oscars_collection_section": "020",
            }
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert [entry["collectionId"] for entry in payload["entries"]] == ["collection_collectionless", "collection_oscars"]
    assert [entry["currentValue"] for entry in payload["entries"]] == ["010", "020"]


def test_collection_section_order_endpoint_saves_and_resets_without_dom(client, isolated_config_dir, monkeypatch, app, library_routes_module):
    from modules import database

    config_name = "pytest_collection_section_order"
    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-collection_collectionless": True,
                "mov-library_movies-collection_oscars": True,
                "mov-library_movies-template_collection_collectionless_collection_section": "010",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_movies", "name": "Movies", "type": "movie"}], [], {"plex_pass": True}),
    )
    monkeypatch.setattr(
        library_routes_module.helpers,
        "load_quickstart_config",
        lambda _filename: [
            {
                "accordion": "Awards",
                "collections": [
                    {
                        "id": "collection_oscars",
                        "label": "Academy Awards",
                        "media_types": ["movie"],
                        "template_variables": [{"key": "collection_section", "type": "text_input", "default": "130"}],
                    },
                    {
                        "id": "collection_collectionless",
                        "label": "Collectionless",
                        "media_types": ["movie", "show"],
                        "template_variables": [{"key": "collection_section", "type": "text_input", "default": "999"}],
                    },
                ],
            }
        ],
    )
    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/library_fragment/mov-library_movies/collection_section_order",
        json={"collection_ids": ["collection_oscars", "collection_collectionless"]},
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    libraries = stored["libraries"]
    assert libraries["mov-library_movies-template_collection_oscars_collection_section"] == "010"
    assert libraries["mov-library_movies-template_collection_collectionless_collection_section"] == "020"

    reset_resp = client.post(
        "/library_fragment/mov-library_movies/collection_section_order",
        json={"collection_ids": ["collection_oscars", "collection_collectionless"], "reset": True},
    )

    assert reset_resp.status_code == 200
    _validated, _user_entered, reset_stored = database.retrieve_section_data(config_name, "libraries")
    reset_libraries = reset_stored["libraries"]
    assert "mov-library_movies-template_collection_oscars_collection_section" not in reset_libraries
    assert "mov-library_movies-template_collection_collectionless_collection_section" not in reset_libraries


def test_lazy_overlay_count_uses_rendered_ratings_defaults(library_routes_module):
    library = {"id": "mov-library_movies", "name": "Movies", "type": "movie"}
    libraries_data = {
        "mov-library_movies-movie-overlay_ratings": "true",
        "mov-library_movies-movie-template_overlay_ratings[rating1]": "user",
        "mov-library_movies-movie-template_overlay_ratings[rating1_image]": "rt_tomato",
        "mov-library_movies-movie-template_overlay_ratings[rating1_font]": "LibreFranklin-Bold.ttf",
        "mov-library_movies-movie-template_overlay_ratings[rating1_horizontal_offset]": "-30",
        "mov-library_movies-movie-template_overlay_ratings[rating1_vertical_offset]": "-205",
        "mov-library_movies-movie-template_overlay_ratings[rating2]": "critic",
        "mov-library_movies-movie-template_overlay_ratings[rating2_image]": "imdb",
        "mov-library_movies-movie-template_overlay_ratings[rating2_font]": "Roboto-Medium.ttf",
        "mov-library_movies-movie-template_overlay_ratings[rating2_horizontal_offset]": "-30",
        "mov-library_movies-movie-template_overlay_ratings[rating2_vertical_offset]": "0",
        "mov-library_movies-movie-template_overlay_ratings[rating3]": "audience",
        "mov-library_movies-movie-template_overlay_ratings[rating3_image]": "tmdb",
        "mov-library_movies-movie-template_overlay_ratings[rating3_font]": "Consensus-SemiBold.otf",
        "mov-library_movies-movie-template_overlay_ratings[rating3_horizontal_offset]": "-30",
        "mov-library_movies-movie-template_overlay_ratings[rating3_vertical_offset]": "205",
        "mov-library_movies-movie-template_overlay_ratings[horizontal_position]": "right",
        "mov-library_movies-movie-template_overlay_ratings[vertical_position]": "center",
        "mov-library_movies-movie-template_overlay_ratings[rating_alignment]": "vertical",
        "mov-library_movies-movie-overlay_aspect": "true",
        "mov-library_movies-movie-template_overlay_aspect[text]": "1.78",
        "mov-library_movies-movie-template_overlay_aspect[horizontal_offset]": "-332",
        "mov-library_movies-movie-template_overlay_aspect[vertical_offset]": "510",
        "mov-library_movies-movie-overlay_languages_subtitles": "true",
        "mov-library_movies-movie-template_overlay_languages_subtitles[use_subtitles]": True,
    }
    overlay_config = [
        {
            "accordion": "Media Overlays",
            "overlays": [
                {
                    "id": "overlay_ratings",
                    "media_types": ["movie"],
                    "template_variables": {
                        "rating1": {"input_type": "select", "default": "user"},
                        "rating1_image": {"input_type": "select", "default": "rt_tomato"},
                        "rating1_font": {"input_type": "text", "default": "Inter-Medium.ttf"},
                        "rating1_horizontal_offset": {"input_type": "number", "default": 15},
                        "rating1_vertical_offset": {"input_type": "number", "default": 0},
                        "rating2": {"input_type": "select", "default": "critic"},
                        "rating2_image": {"input_type": "select", "default": "imdb"},
                        "rating2_font": {"input_type": "text", "default": "Inter-Medium.ttf"},
                        "rating2_horizontal_offset": {"input_type": "number", "default": 15},
                        "rating2_vertical_offset": {"input_type": "number", "default": 0},
                        "rating3": {"input_type": "select", "default": "audience"},
                        "rating3_image": {"input_type": "select", "default": "tmdb"},
                        "rating3_font": {"input_type": "text", "default": "Inter-Medium.ttf"},
                        "rating3_horizontal_offset": {"input_type": "number", "default": 15},
                        "rating3_vertical_offset": {"input_type": "number", "default": 0},
                        "horizontal_position": {"input_type": "select", "default": "left"},
                        "vertical_position": {"input_type": "select", "default": "center"},
                        "rating_alignment": {"input_type": "select", "default": "vertical"},
                    },
                },
                {
                    "id": "overlay_aspect",
                    "media_types": ["movie"],
                    "template_variables": [
                        {"key": "text", "input_type": "text"},
                        {"key": "horizontal_offset", "input_type": "number", "default": 0},
                        {"key": "vertical_offset", "input_type": "number", "default": 150},
                    ],
                },
                {
                    "id": "overlay_languages_subtitles",
                    "media_types": ["movie"],
                    "template_variables": {
                        "use_subtitles": {"input_type": "hidden", "default": True},
                    },
                },
            ],
        }
    ]

    assert library_routes_module._count_overlay_overrides_for_library(library, libraries_data, overlay_config) == 6


def test_lazy_override_count_ignores_none_sentinels(library_routes_module):
    assert library_routes_module._template_value_is_configured("None", "") is False
    assert library_routes_module._template_value_is_configured(" null ", "") is False


def test_library_fragment_section_renders_requested_heavy_section(client, monkeypatch, qs_module, library_routes_module):
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: ([{"id": "mov-library_movies", "name": "Movies", "type": "movie"}], [], {"plex_pass": True}),
    )
    monkeypatch.setattr(library_routes_module, "_migrate_legacy_playlist_libraries_to_library_toggles", lambda *_args: set())
    monkeypatch.setattr(library_routes_module, "_build_preview_image_data", lambda: {"movie": [], "show": [], "season": [], "episode": []})

    original_load_quickstart_config = library_routes_module.helpers.load_quickstart_config

    def fake_load_quickstart_config(filename):
        if filename == "quickstart_collections.json":
            return [
                {
                    "accordion": "Award Collections",
                    "collections": [
                        {
                            "id": "collection_award",
                            "label": "Awards Default Row",
                            "url": "https://example.com/award",
                            "media_types": ["movie"],
                            "template_variables": [
                                {"key": "style", "label": "Style", "type": "text_input", "default": ""},
                            ],
                        }
                    ],
                }
            ]
        return original_load_quickstart_config(filename)

    monkeypatch.setattr(library_routes_module.helpers, "load_quickstart_config", fake_load_quickstart_config)
    monkeypatch.setattr(library_routes_module.helpers, "load_quickstart_overlay_config", lambda: [])

    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "025-libraries":
            return {"libraries": {"mov-library_movies-library": "Movies"}}
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    collections = client.get("/library_fragment/mov-library_movies/section/collections")
    collection_group = client.get("/library_fragment/mov-library_movies/section/collections/group/0")
    collection_detail = client.get("/library_fragment/mov-library_movies/section/collections/group/0/detail/collection_award")
    overlays = client.get("/library_fragment/mov-library_movies/section/overlays")

    assert collections.status_code == 200
    assert "Reorder Collection Sections" in collections.get_data(as_text=True)
    assert "data-collection-group-lazy-collapse" in collections.get_data(as_text=True)
    assert "Awards Default Row" not in collections.get_data(as_text=True)
    assert collection_group.status_code == 200
    assert "Awards Default Row" in collection_group.get_data(as_text=True)
    assert "data-collection-detail-lazy-placeholder" in collection_group.get_data(as_text=True)
    assert 'data-template-variable-key="style"' not in collection_group.get_data(as_text=True)
    assert collection_detail.status_code == 200
    assert "Awards Default Row" in collection_detail.get_data(as_text=True)
    assert 'data-template-variable-key="style"' in collection_detail.get_data(as_text=True)
    assert overlays.status_code == 200
    assert "Preview Overlays" in overlays.get_data(as_text=True)


def test_libraries_step_initial_render_skips_heavy_lazy_card_payload(client, monkeypatch, qs_module):
    original_load_quickstart_config = qs_module.helpers.load_quickstart_config

    def fail_on_lazy_card_payload(filename):
        if filename in {
            "quickstart_attributes.json",
            "quickstart_collections.json",
            "quickstart_overlays.json",
        }:
            raise AssertionError(f"{filename} should only load from library fragments")
        return original_load_quickstart_config(filename)

    monkeypatch.setattr(qs_module.helpers, "load_quickstart_config", fail_on_lazy_card_payload)
    monkeypatch.setattr(
        qs_module.helpers,
        "load_quickstart_overlay_config",
        lambda: (_ for _ in ()).throw(AssertionError("quickstart_overlays.json should only load from library fragments")),
    )
    monkeypatch.setattr(
        qs_module,
        "_build_preview_image_data",
        lambda: (_ for _ in ()).throw(AssertionError("preview image data should only load from library fragments")),
    )
    resp = client.get("/step/025-libraries")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'id="libraryPicker"' in html
    assert 'id="library-form-container"' in html


def test_quickstart_json_config_cache_reuses_file_reads_and_isolates_callers(tmp_path, monkeypatch):
    from modules.helpers import _overlays

    json_dir = tmp_path / "json"
    json_dir.mkdir()
    config_file = json_dir / "sample.json"
    config_file.write_text(json.dumps({"items": [{"name": "one"}]}), encoding="utf-8")
    monkeypatch.setattr(_overlays, "JSON_SETTINGS", str(json_dir))
    _overlays._QUICKSTART_CONFIG_CACHE.clear()

    first = _overlays.load_quickstart_config("sample.json")
    first["items"][0]["name"] = "mutated"

    original_open = builtins.open

    def fail_open(*args, **kwargs):
        raise AssertionError("cached config should not reopen the JSON file")

    monkeypatch.setattr(builtins, "open", fail_open)
    second = _overlays.load_quickstart_config("sample.json")
    monkeypatch.setattr(builtins, "open", original_open)

    assert second == {"items": [{"name": "one"}]}


def test_quickstart_json_config_cache_invalidates_when_file_changes(tmp_path, monkeypatch):
    from modules.helpers import _overlays

    json_dir = tmp_path / "json"
    json_dir.mkdir()
    config_file = json_dir / "sample.json"
    config_file.write_text(json.dumps({"value": "old"}), encoding="utf-8")
    monkeypatch.setattr(_overlays, "JSON_SETTINGS", str(json_dir))
    _overlays._QUICKSTART_CONFIG_CACHE.clear()

    assert _overlays.load_quickstart_config("sample.json") == {"value": "old"}

    config_file.write_text(json.dumps({"value": "new"}), encoding="utf-8")
    stat = config_file.stat()
    os.utime(config_file, ns=(stat.st_atime_ns + 1_000_000_000, stat.st_mtime_ns + 1_000_000_000))

    assert _overlays.load_quickstart_config("sample.json") == {"value": "new"}


def test_validate_apprise_rejects_bad_url(client):
    resp = client.post("/validate_apprise", json={"apprise_location": "not-a-url"})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False


def test_validate_apprise_accepts_existing_local_file(client, tmp_path):
    apprise_file = tmp_path / "apprise.yml"
    apprise_file.write_text("urls:\n  - discord://token\n", encoding="utf-8")

    resp = client.post("/validate_apprise", json={"apprise_location": str(apprise_file)})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True


def test_validate_apprise_rejects_non_yaml_extension(client, tmp_path):
    apprise_file = tmp_path / "apprise.txt"
    apprise_file.write_text("urls:\n  - discord://token\n", encoding="utf-8")

    resp = client.post("/validate_apprise", json={"apprise_location": str(apprise_file)})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert ".yml or .yaml" in payload["error"]


def test_validate_apprise_rejects_invalid_local_yaml(client, tmp_path):
    apprise_file = tmp_path / "apprise.yml"
    apprise_file.write_text("urls: [broken\n", encoding="utf-8")

    resp = client.post("/validate_apprise", json={"apprise_location": str(apprise_file)})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "valid YAML" in payload["error"]


def test_validate_apprise_rejects_empty_local_yaml(client, tmp_path):
    apprise_file = tmp_path / "apprise.yml"
    apprise_file.write_text("", encoding="utf-8")

    resp = client.post("/validate_apprise", json={"apprise_location": str(apprise_file)})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "must not be empty" in payload["error"]


def test_lookup_template_string_value_imdb_id_plex_returns_plex_title(client, monkeypatch, qs_module):
    monkeypatch.setattr(
        qs_module.helpers,
        "find_item_by_imdb_id",
        lambda library_name, imdb_id, media_type: {"id": imdb_id, "title": "The Matrix"},
    )

    resp = client.post(
        "/lookup_template_string_value",
        json={
            "preset": "imdb_id_plex",
            "value": "tt0133093",
            "library_name": "Movies",
            "media_type": "movie",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["verified"] is True
    assert payload["label"] == "The Matrix"
    assert payload["message"] == "Plex: The Matrix"


def test_lookup_template_string_value_imdb_id_plex_warns_when_missing(client, monkeypatch, qs_module):
    monkeypatch.setattr(qs_module.helpers, "find_item_by_imdb_id", lambda library_name, imdb_id, media_type: None)

    resp = client.post(
        "/lookup_template_string_value",
        json={
            "preset": "imdb_id_plex",
            "value": "tt0133093",
            "library_name": "Movies",
            "media_type": "movie",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["verified"] is False
    assert "no matching item was found" in payload["message"]


def test_validate_apprise_rejects_invalid_remote_yaml(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 200
        reason = "OK"
        text = "urls: [broken\n"

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())

    resp = client.post("/validate_apprise", json={"apprise_location": "https://example.com/apprise.yml"})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "valid YAML" in payload["error"]


def test_validate_apprise_rejects_empty_remote_yaml(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 200
        reason = "OK"
        text = ""

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())

    resp = client.post("/validate_apprise", json={"apprise_location": "https://example.com/apprise.yml"})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "must not be empty" in payload["error"]


def test_validate_yamtrack_returns_version_from_about_page(client, monkeypatch, qs_module):
    class _Resp:
        def __init__(self, status_code=200, text=""):
            self.status_code = status_code
            self.reason = "OK"
            self.text = text

    class _Session:
        def __init__(self):
            self.cookies = {}

        def get(self, url, timeout=10):
            if url.endswith("/accounts/login/"):
                return _Resp(200, '<input name="csrfmiddlewaretoken" value="token"><input name="login"><input name="password">')
            if url.endswith("/settings/about/"):
                return _Resp(
                    200,
                    """
                    <p class="text-gray-400 text-sm">
                      Version: <span class="font-mono">v0.25.3-15-g6a240cc2</span>
                    </p>
                    """,
                )
            return _Resp(404, "")

        def post(self, *_args, **kwargs):
            data = kwargs.get("data") or {}
            if data.get("login") != "kometa" or data.get("password") != "secret":
                return _Resp(200, '<form><input name="login"><input name="password"></form>')
            return _Resp(200, "<html><body>Dashboard</body></html>")

    monkeypatch.setattr(qs_module.validations.requests, "Session", _Session)

    resp = client.post(
        "/validate_yamtrack",
        json={
            "yamtrack_url": "http://yamtrack.local:8000",
            "yamtrack_username": "kometa",
            "yamtrack_password": "secret",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["version"] == "v0.25.3-15-g6a240cc2"


def test_validate_yamtrack_rejects_public_about_with_failed_login(client, monkeypatch, qs_module):
    class _Resp:
        def __init__(self, status_code=200, text=""):
            self.status_code = status_code
            self.reason = "OK"
            self.text = text

    class _Session:
        def __init__(self):
            self.cookies = {}

        def get(self, url, timeout=10):
            if url.endswith("/accounts/login/"):
                return _Resp(200, '<input name="csrfmiddlewaretoken" value="token"><input name="login"><input name="password">')
            if url.endswith("/settings/about/"):
                return _Resp(
                    200,
                    """
                    <p class="text-gray-400 text-sm">
                      Version: <span class="font-mono">v0.25.3-15-g6a240cc2</span>
                    </p>
                    """,
                )
            return _Resp(404, "")

        def post(self, *_args, **_kwargs):
            return _Resp(200, '<form><input name="login"><input name="password"></form><p>Please enter a correct username and password.</p>')

    monkeypatch.setattr(qs_module.validations.requests, "Session", _Session)

    resp = client.post(
        "/validate_yamtrack",
        json={
            "yamtrack_url": "http://yamtrack.local:8000",
            "yamtrack_username": "fake-user",
            "yamtrack_password": "wrong",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Unable to validate Yamtrack credentials" in payload["error"]


def test_validate_yamtrack_rejects_login_without_about_version(client, monkeypatch, qs_module):
    class _Resp:
        def __init__(self, status_code=200, text=""):
            self.status_code = status_code
            self.reason = "OK"
            self.text = text

    class _Session:
        def __init__(self):
            self.cookies = {}

        def get(self, url, timeout=10):
            if url.endswith("/accounts/login/"):
                return _Resp(200, '<input name="csrfmiddlewaretoken" value="token"><input name="login"><input name="password">')
            if url.endswith("/settings/about/"):
                return _Resp(200, "<html><body>About Yamtrack</body></html>")
            return _Resp(404, "")

        def post(self, *_args, **_kwargs):
            return _Resp(200, "<html><body>Dashboard</body></html>")

    monkeypatch.setattr(qs_module.validations.requests, "Session", _Session)

    resp = client.post(
        "/validate_yamtrack",
        json={
            "yamtrack_url": "http://yamtrack.local:8000",
            "yamtrack_username": "kometa",
            "yamtrack_password": "secret",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "settings/about did not return a version" in payload["error"]


def test_validate_metadata_file_accepts_existing_local_file(client, tmp_path):
    metadata_file = tmp_path / "metadata.yml"
    metadata_file.write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "file", "metadata_file_location": str(metadata_file)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True


def test_validate_collection_file_accepts_existing_local_file(client, tmp_path):
    collection_file = tmp_path / "collections.yml"
    collection_file.write_text("collections:\n  test:\n    plex_search:\n      any:\n        title: Example\n", encoding="utf-8")

    resp = client.post(
        "/validate_collection_file",
        json={"collection_file_type": "file", "collection_file_location": str(collection_file)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True


def test_validate_overlay_file_accepts_existing_local_file(client, tmp_path):
    overlay_file = tmp_path / "overlays.yml"
    overlay_file.write_text("overlays:\n  test:\n    template:\n      - name: ribbon\n", encoding="utf-8")

    resp = client.post(
        "/validate_overlay_file",
        json={"overlay_file_type": "file", "overlay_file_location": str(overlay_file)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True


def test_validate_playlist_file_accepts_existing_local_file(client, tmp_path):
    playlist_file = tmp_path / "playlists.yml"
    playlist_file.write_text("playlists:\n  test:\n    trakt_list:\n      - https://trakt.tv/users/example/lists/test\n", encoding="utf-8")

    resp = client.post(
        "/validate_playlist_file",
        json={"playlist_file_type": "file", "playlist_file_location": str(playlist_file)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True


def test_validate_metadata_file_organizes_local_file_into_managed_store(client, isolated_config_dir, tmp_path):
    from pathlib import Path

    config_name = "pytest_validate_library_files"
    metadata_file = tmp_path / "metadata.yml"
    metadata_file.write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={
            "config_name": config_name,
            "library_id": "mov-library_movies",
            "metadata_file_type": "file",
            "metadata_file_location": str(metadata_file),
        },
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["organized"] is True
    normalized_location = payload["normalized_location"]
    assert normalized_location.startswith(f"config/{config_name}/metadata_files/mov-library_movies/")
    managed_file = isolated_config_dir.parent / Path(normalized_location)
    assert managed_file.exists()
    assert managed_file.read_text(encoding="utf-8") == metadata_file.read_text(encoding="utf-8")


def test_validate_overlay_source_override_organizes_local_file_into_managed_store(client, isolated_config_dir, tmp_path):
    from pathlib import Path

    from PIL import Image

    config_name = "pytest_validate_overlay_source"
    image_path = tmp_path / "4k.png"
    Image.new("RGBA", (4, 4), (255, 0, 0, 0)).save(image_path)

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "config_name": config_name,
            "library_id": "mov-library_movies",
            "overlay_id": "overlay_resolution",
            "template_key": "file_4k",
            "source_type": "file",
            "source_value": str(image_path),
        },
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["organized"] is True
    normalized_location = str(payload["normalized_location"]).replace("\\", "/")
    assert normalized_location.startswith(f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/")
    managed_file = isolated_config_dir.parent / Path(normalized_location)
    assert managed_file.exists()
    assert managed_file.read_bytes() == image_path.read_bytes()


def test_validate_overlay_source_override_rejects_opaque_png_file(client, tmp_path):
    from PIL import Image

    image_path = tmp_path / "opaque.png"
    Image.new("RGBA", (4, 4), (255, 0, 0, 255)).save(image_path)

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "file",
            "source_value": str(image_path),
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "must include transparency" in payload["error"]


def test_validate_overlay_source_override_rejects_file_suffix_mismatch(client, tmp_path):
    import io

    from PIL import Image

    image_path = tmp_path / "badge.webp"
    image_bytes = io.BytesIO()
    Image.new("RGBA", (4, 4), (255, 0, 0, 0)).save(image_bytes, format="PNG")
    image_path.write_bytes(image_bytes.getvalue())

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "file",
            "source_value": str(image_path),
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "path suffix must match the detected PNG format" in payload["error"]


def test_validate_overlay_source_override_rejects_jpg_url(client, monkeypatch):
    import io

    from PIL import Image

    image_bytes = io.BytesIO()
    Image.new("RGB", (4, 4), (255, 0, 0)).save(image_bytes, format="JPEG")

    class _Response:
        status_code = 200
        reason = "OK"
        content = image_bytes.getvalue()
        headers = {"Content-Type": "image/jpeg"}

    monkeypatch.setattr("modules.validations.requests.get", lambda *_args, **_kwargs: _Response())

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "url",
            "source_value": "https://example.com/badge.jpg",
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "must be PNG or WEBP images" in payload["error"]


def test_validate_overlay_source_override_rejects_url_content_type_mismatch(client, monkeypatch):
    import io

    from PIL import Image

    image_bytes = io.BytesIO()
    Image.new("RGBA", (4, 4), (255, 0, 0, 0)).save(image_bytes, format="PNG")

    class _Response:
        status_code = 200
        reason = "OK"
        content = image_bytes.getvalue()
        headers = {"Content-Type": "image/webp"}

    monkeypatch.setattr("modules.validations.requests.get", lambda *_args, **_kwargs: _Response())

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "url",
            "source_value": "https://example.com/badge.png",
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Content-Type must match the detected PNG format" in payload["error"]


def test_validate_overlay_source_override_warns_for_poster_sized_image(client, tmp_path):
    from PIL import Image

    image_path = tmp_path / "posterish.png"
    Image.new("RGBA", (1000, 1500), (255, 0, 0, 0)).save(image_path)

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "file",
            "source_value": str(image_path),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert "warning" in payload
    assert "unusually large for a badge overlay" in payload["warning"]
    assert "close to a full poster/canvas size" in payload["warning"]


def test_validate_overlay_source_override_warns_for_tiny_extreme_aspect_image(client, tmp_path):
    from PIL import Image

    image_path = tmp_path / "tiny-wide.png"
    Image.new("RGBA", (100, 10), (255, 0, 0, 0)).save(image_path)

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "file",
            "source_value": str(image_path),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert "warning" in payload
    assert "extremely small" in payload["warning"]


def test_validate_overlay_source_override_does_not_warn_for_resolution_badge_aspect(client, tmp_path):
    from PIL import Image

    image_path = tmp_path / "4k.png"
    Image.new("RGBA", (292, 60), (255, 0, 0, 0)).save(image_path)

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "file",
            "source_value": str(image_path),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert "warning" not in payload


def test_validate_overlay_source_override_rejects_oversized_file(client, tmp_path):
    image_path = tmp_path / "too-big.png"
    image_path.write_bytes(b"x" * (1024 * 1024))

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "file",
            "source_value": str(image_path),
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "must be 1 MB or smaller" in payload["error"]


def test_validate_overlay_source_override_rejects_oversized_url(client, monkeypatch):
    class _Response:
        status_code = 200
        reason = "OK"
        content = b"x" * (1024 * 1024)
        headers = {"Content-Type": "image/png"}

    monkeypatch.setattr("modules.validations.requests.get", lambda *_args, **_kwargs: _Response())

    resp = client.post(
        "/validate_overlay_source_override",
        json={
            "source_type": "url",
            "source_value": "https://example.com/badge.png",
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "must be 1 MB or smaller" in payload["error"]


def test_overlay_source_make_local_rehomes_remote_image(client, isolated_config_dir, monkeypatch):
    import io
    from pathlib import Path

    from PIL import Image

    config_name = "pytest_make_local_overlay_source"
    image_bytes = io.BytesIO()
    Image.new("RGBA", (24, 24), (255, 0, 0, 0)).save(image_bytes, format="PNG")

    class _Response:
        status_code = 200
        reason = "OK"
        content = image_bytes.getvalue()
        headers = {"Content-Type": "image/png"}

    monkeypatch.setattr("modules.validations.requests.get", lambda *_args, **_kwargs: _Response())

    resp = client.post(
        "/overlay-source-make-local",
        json={
            "config_name": config_name,
            "library_id": "mov-library_movies",
            "overlay_id": "overlay_resolution",
            "template_key": "url_4k",
            "source_type": "url",
            "source_value": "https://example.com/4k.png",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["source_type"] == "file"
    assert payload["organized"] is True
    normalized_location = str(payload["normalized_location"]).replace("\\", "/")
    assert normalized_location.startswith(f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/")
    managed_file = isolated_config_dir.parent / Path(normalized_location)
    assert managed_file.exists()
    assert managed_file.read_bytes() == image_bytes.getvalue()


def test_overlay_source_make_local_rejects_file_source(client):
    resp = client.post(
        "/overlay-source-make-local",
        json={
            "config_name": "pytest_make_local_overlay_source",
            "library_id": "mov-library_movies",
            "overlay_id": "overlay_resolution",
            "template_key": "file_4k",
            "source_type": "file",
            "source_value": "config/pytest/overlay_images/example.png",
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Only URL, git, or repo overlay sources can be made local." in payload["error"]


def test_overlay_source_cleanup_removes_requested_managed_file(client, isolated_config_dir):

    config_name = "pytest_overlay_cleanup_remove"
    managed_dir = isolated_config_dir / config_name / "overlay_images" / "mov-library_movies" / "overlay_resolution"
    managed_dir.mkdir(parents=True, exist_ok=True)
    managed_file = managed_dir / "file_4k.png"
    managed_file.write_bytes(b"png")

    resp = client.post(
        "/overlay-source-cleanup",
        json={
            "config_name": config_name,
            "library_id": "mov-library_movies",
            "overlay_id": "overlay_resolution",
            "remove_locations": [f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/file_4k.png"],
            "retain_locations": [],
            "sweep": False,
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert managed_file.exists() is False
    assert f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/file_4k.png" in payload["removed"]
    assert payload["errors"] == []


def test_overlay_source_cleanup_sweeps_only_unreferenced_files_in_scope(client, isolated_config_dir):
    config_name = "pytest_overlay_cleanup_sweep"
    scope_dir = isolated_config_dir / config_name / "overlay_images" / "mov-library_movies" / "overlay_resolution"
    other_overlay_dir = isolated_config_dir / config_name / "overlay_images" / "mov-library_movies" / "overlay_audio_codec"
    other_library_dir = isolated_config_dir / config_name / "overlay_images" / "sho-library_shows" / "overlay_resolution"
    scope_dir.mkdir(parents=True, exist_ok=True)
    other_overlay_dir.mkdir(parents=True, exist_ok=True)
    other_library_dir.mkdir(parents=True, exist_ok=True)

    keep_file = scope_dir / "keep.png"
    orphan_file = scope_dir / "orphan.png"
    other_overlay_file = other_overlay_dir / "other.png"
    other_library_file = other_library_dir / "show.png"
    keep_file.write_bytes(b"keep")
    orphan_file.write_bytes(b"orphan")
    other_overlay_file.write_bytes(b"other-overlay")
    other_library_file.write_bytes(b"other-library")

    resp = client.post(
        "/overlay-source-cleanup",
        json={
            "config_name": config_name,
            "library_id": "mov-library_movies",
            "overlay_id": "overlay_resolution",
            "retain_locations": [f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/keep.png"],
            "sweep": True,
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert keep_file.exists() is True
    assert orphan_file.exists() is False
    assert other_overlay_file.exists() is True
    assert other_library_file.exists() is True
    assert f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/orphan.png" in payload["removed"]


def test_overlay_render_preview_stacks_resolution_and_edition_sources(client, isolated_config_dir):
    import io

    from PIL import Image

    resolution_path = isolated_config_dir / "overlay_images" / "4k.png"
    edition_path = isolated_config_dir / "overlay_images" / "enhanced.png"
    resolution_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (160, 48), (255, 0, 0, 0)).save(resolution_path)
    Image.new("RGBA", (220, 64), (0, 255, 0, 0)).save(edition_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_resolution",
            "use_resolution": True,
            "use_edition": True,
            "spacing": 12,
            "resolution": {
                "badge_key": "4k",
                "source_type": "file",
                "source_value": str(resolution_path),
            },
            "edition": {
                "badge_key": "enhanced",
                "source_type": "file",
                "source_value": str(edition_path),
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (220, 124)


def test_overlay_render_preview_returns_single_resolution_badge(client, isolated_config_dir):
    import io

    from PIL import Image

    resolution_path = isolated_config_dir / "overlay_images" / "720p.png"
    resolution_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (140, 52), (255, 0, 0, 0)).save(resolution_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_resolution",
            "use_resolution": True,
            "use_edition": False,
            "resolution": {
                "badge_key": "720p",
                "source_type": "file",
                "source_value": str(resolution_path),
            },
            "edition": {
                "badge_key": "enhanced",
                "source_type": "",
                "source_value": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (140, 52)


def test_overlay_render_preview_returns_audio_codec_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    audio_path = isolated_config_dir / "overlay_images" / "plus_atmos.png"
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (180, 60), (255, 0, 0, 0)).save(audio_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_audio_codec",
            "audio_codec": {
                "badge_key": "plus_atmos",
                "source_type": "file",
                "source_value": str(audio_path),
                "variant": "compact",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (180, 60)


def test_overlay_render_preview_returns_bundled_audio_codec_badge_with_underscores(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_audio_codec",
            "audio_codec": {
                "badge_key": "plus_atmos",
                "source_type": "",
                "source_value": "",
                "variant": "compact",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_streaming_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    streaming_path = isolated_config_dir / "overlay_images" / "Prime Video.png"
    streaming_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (220, 72), (255, 0, 0, 0)).save(streaming_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_streaming",
            "streaming": {
                "badge_key": "amazon",
                "source_type": "file",
                "source_value": str(streaming_path),
                "variant": "color",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (220, 72)


def test_overlay_render_preview_returns_bundled_streaming_badge_from_key_map(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_streaming",
            "streaming": {
                "badge_key": "amazon",
                "source_type": "",
                "source_value": "",
                "variant": "white",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_network_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    network_path = isolated_config_dir / "overlay_images" / "BBC One.png"
    network_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (240, 80), (255, 0, 0, 0)).save(network_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_network",
            "network": {
                "badge_key": "BBC One",
                "source_type": "file",
                "source_value": str(network_path),
                "variant": "white",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (240, 80)


def test_overlay_render_preview_returns_bundled_network_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_network",
            "network": {
                "badge_key": "BBC One",
                "source_type": "",
                "source_value": "",
                "variant": "color",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_studio_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    studio_path = isolated_config_dir / "overlay_images" / "8bit.png"
    studio_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (260, 90), (255, 0, 0, 0)).save(studio_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_studio",
            "studio": {
                "badge_key": "8bit",
                "source_type": "file",
                "source_value": str(studio_path),
                "variant": "standard",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (260, 90)


def test_overlay_render_preview_returns_bundled_studio_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_studio",
            "studio": {
                "badge_key": "8bit",
                "source_type": "",
                "source_value": "",
                "variant": "bigger",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_ribbon_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    ribbon_path = isolated_config_dir / "overlay_images" / "oscars_director.png"
    ribbon_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (210, 60), (255, 0, 0, 0)).save(ribbon_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_ribbon",
            "ribbon": {
                "badge_key": "oscars_director",
                "source_type": "file",
                "source_value": str(ribbon_path),
                "variant": "gray",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (210, 60)


def test_overlay_render_preview_returns_bundled_ribbon_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_ribbon",
            "ribbon": {
                "badge_key": "oscars_director",
                "source_type": "",
                "source_value": "",
                "variant": "black",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_language_count_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    language_path = isolated_config_dir / "overlay_images" / "dual_audio.png"
    language_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (166, 84), (255, 0, 0, 0)).save(language_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_language_count",
            "language_count": {
                "badge_key": "dual",
                "source_type": "file",
                "source_value": str(language_path),
                "variant": "audio",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (166, 84)


def test_overlay_render_preview_returns_bundled_language_count_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_language_count",
            "language_count": {
                "badge_key": "multi",
                "source_type": "",
                "source_value": "",
                "variant": "subs",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_versions_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    versions_path = isolated_config_dir / "overlay_images" / "versions.png"
    versions_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (105, 105), (255, 0, 0, 0)).save(versions_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_versions",
            "versions": {
                "badge_key": "versions",
                "source_type": "file",
                "source_value": str(versions_path),
                "variant": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (105, 105)


def test_overlay_render_preview_returns_bundled_versions_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_versions",
            "versions": {
                "badge_key": "versions",
                "source_type": "",
                "source_value": "",
                "variant": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_mediastinger_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    mediastinger_path = isolated_config_dir / "overlay_images" / "Mediastinger.png"
    mediastinger_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (85, 88), (255, 0, 0, 0)).save(mediastinger_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_mediastinger",
            "mediastinger": {
                "badge_key": "Mediastinger",
                "source_type": "file",
                "source_value": str(mediastinger_path),
                "variant": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (85, 88)


def test_overlay_render_preview_returns_bundled_mediastinger_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_mediastinger",
            "mediastinger": {
                "badge_key": "Mediastinger",
                "source_type": "",
                "source_value": "",
                "variant": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_render_preview_returns_direct_play_badge_from_file_source(client, isolated_config_dir):
    import io

    from PIL import Image

    direct_play_path = isolated_config_dir / "overlay_images" / "Direct-Play.png"
    direct_play_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (270, 132), (255, 0, 0, 0)).save(direct_play_path)

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_direct_play",
            "direct_play": {
                "badge_key": "Direct-Play",
                "source_type": "file",
                "source_value": str(direct_play_path),
                "variant": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size == (270, 132)


def test_overlay_render_preview_returns_bundled_direct_play_badge(client):
    import io

    from PIL import Image

    resp = client.post(
        "/overlay-render-preview",
        json={
            "overlay_id": "overlay_direct_play",
            "direct_play": {
                "badge_key": "Direct-Play",
                "source_type": "",
                "source_value": "",
                "variant": "",
            },
        },
    )

    assert resp.status_code == 200
    with Image.open(io.BytesIO(resp.data)) as rendered:
        assert rendered.size[0] > 0
        assert rendered.size[1] > 0


def test_overlay_preview_keys_returns_network_keys(client):
    resp = client.get("/overlay-preview-keys?family=network")

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "success"
    assert payload["family"] == "network"
    assert "BBC One" in payload["keys"]


def test_overlay_preview_keys_returns_studio_keys(client):
    resp = client.get("/overlay-preview-keys?family=studio")

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "success"
    assert payload["family"] == "studio"
    assert "8bit" in payload["keys"]


def test_overlay_preview_keys_rejects_unsupported_family(client):
    resp = client.get("/overlay-preview-keys?family=resolution")

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["status"] == "error"
    assert "Unsupported bundled overlay key family" in payload["message"]


def test_validate_collection_file_rejects_missing_top_level_collections(client, tmp_path):
    collection_file = tmp_path / "collections.yml"
    collection_file.write_text("templates:\n  test:\n    default: true\n", encoding="utf-8")

    resp = client.post(
        "/validate_collection_file",
        json={"collection_file_type": "file", "collection_file_location": str(collection_file)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Top-level `collections:` was not found" in payload["error"]
    assert "`collections.yml`" in payload["error"]


def test_validate_collection_file_rejects_empty_top_level_collections(client, tmp_path):
    collection_file = tmp_path / "collections.yml"
    collection_file.write_text("collections: {}\n", encoding="utf-8")

    resp = client.post(
        "/validate_collection_file",
        json={"collection_file_type": "file", "collection_file_location": str(collection_file)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Top-level `collections:` in `collections.yml` must be a non-empty mapping." == payload["error"]


def test_validate_overlay_file_rejects_missing_top_level_overlays(client, tmp_path):
    overlay_file = tmp_path / "overlays.yml"
    overlay_file.write_text("templates:\n  test:\n    default: true\n", encoding="utf-8")

    resp = client.post(
        "/validate_overlay_file",
        json={"overlay_file_type": "file", "overlay_file_location": str(overlay_file)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Top-level `overlays:` was not found" in payload["error"]
    assert "`overlays.yml`" in payload["error"]


def test_validate_metadata_file_rejects_missing_top_level_metadata(client, tmp_path):
    metadata_file = tmp_path / "metadata.yml"
    metadata_file.write_text("templates:\n  test:\n    default: true\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "file", "metadata_file_location": str(metadata_file)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Top-level `metadata:` was not found" in payload["error"]
    assert "`metadata.yml`" in payload["error"]


def test_validate_metadata_file_rejects_empty_top_level_metadata(client, tmp_path):
    metadata_file = tmp_path / "metadata.yml"
    metadata_file.write_text("metadata: {}\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "file", "metadata_file_location": str(metadata_file)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Top-level `metadata:` in `metadata.yml` must be a non-empty mapping." == payload["error"]


def test_validate_metadata_file_rejects_invalid_type(client):
    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "default", "metadata_file_location": "config/metadata.yml"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "file, folder, url, git, or repo" in payload["error"]


def test_validate_metadata_folder_accepts_top_level_yaml_files(client, tmp_path):
    metadata_dir = tmp_path / "metadata"
    metadata_dir.mkdir()
    (metadata_dir / "godzilla.yml").write_text("metadata:\n  test:\n    title: Godzilla\n", encoding="utf-8")
    (metadata_dir / "refresh.yaml").write_text("metadata:\n  refresh:\n    title: Refresh\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "folder", "metadata_file_location": str(metadata_dir)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["validated_files"] == 2
    assert payload["files"] == ["godzilla.yml", "refresh.yaml"]
    assert payload["message"] == "Validated 2 YAML files in folder."


def test_validate_metadata_folder_organizes_generic_folder_name_into_descriptive_managed_store(client, isolated_config_dir, tmp_path):
    source_dir = tmp_path / "movies" / "metadata_files"
    source_dir.mkdir(parents=True)
    (source_dir / "godzilla.yml").write_text("metadata:\n  test:\n    title: Godzilla\n", encoding="utf-8")

    config_name = "pytest_metadata_folder_name"
    resp = client.post(
        "/validate_metadata_file",
        json={
            "metadata_file_type": "folder",
            "metadata_file_location": str(source_dir),
            "library_id": "mov-library_movies",
            "config_name": config_name,
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    normalized_location = str(payload["normalized_location"]).replace("\\", "/")
    assert normalized_location.startswith(f"config/{config_name}/metadata_files/mov-library_movies/")
    assert "/movies_metadata_files_" in normalized_location
    assert (isolated_config_dir.parent / normalized_location).exists()


def test_validate_collection_folder_accepts_top_level_yaml_files(client, tmp_path):
    collection_dir = tmp_path / "collections"
    collection_dir.mkdir()
    (collection_dir / "godzilla.yml").write_text("collections:\n  test:\n    title: Godzilla\n", encoding="utf-8")
    (collection_dir / "refresh.yaml").write_text("collections:\n  refresh:\n    title: Refresh\n", encoding="utf-8")

    resp = client.post(
        "/validate_collection_file",
        json={"collection_file_type": "folder", "collection_file_location": str(collection_dir)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["validated_files"] == 2
    assert payload["files"] == ["godzilla.yml", "refresh.yaml"]
    assert payload["message"] == "Validated 2 YAML files in folder."


def test_validate_collection_folder_accepts_managed_relative_folder_path(client, isolated_config_dir):
    managed_dir = isolated_config_dir / "collection_files"
    managed_dir.mkdir(parents=True, exist_ok=True)
    (managed_dir / "godzilla.yml").write_text("collections:\n  test:\n    title: Godzilla\n", encoding="utf-8")

    resp = client.post(
        "/validate_collection_file",
        json={
            "config_name": "pytest_managed_collection_folder",
            "library_id": "mov-library_movies",
            "collection_file_type": "folder",
            "collection_file_location": "collection_files",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["normalized_location"].startswith("config/pytest_managed_collection_folder/collection_files/mov-library_movies/")
    assert payload["organized"] is True


def test_validate_overlay_folder_accepts_imported_managed_config_path(client, isolated_config_dir):
    config_name = "pytest_imported_overlay_folder"
    managed_dir = isolated_config_dir / config_name / "overlay_files" / "mov-library_movies" / "config_overlay_files_abc123"
    managed_dir.mkdir(parents=True, exist_ok=True)
    (managed_dir / "ratings.yml").write_text("overlays:\n  test:\n    overlay:\n      name: test\n", encoding="utf-8")

    resp = client.post(
        "/validate_overlay_file",
        json={
            "config_name": config_name,
            "library_id": "mov-library_movies",
            "overlay_file_type": "folder",
            "overlay_file_location": f"config/{config_name}/overlay_files/mov-library_movies/config_overlay_files_abc123",
        },
    )

    assert resp.status_code == 200, resp.get_json()
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["validated_files"] == 1
    assert payload["files"] == ["ratings.yml"]
    assert payload["organized"] is False


def test_validate_metadata_folder_rejects_empty_folder(client, tmp_path):
    metadata_dir = tmp_path / "metadata"
    metadata_dir.mkdir()

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "folder", "metadata_file_location": str(metadata_dir)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "at least one top-level .yml or .yaml file" in payload["error"]


def test_validate_metadata_folder_does_not_recurse_into_subfolders(client, tmp_path):
    metadata_dir = tmp_path / "metadata"
    metadata_dir.mkdir()
    (metadata_dir / "godzilla.yml").write_text("metadata:\n  test:\n    title: Godzilla\n", encoding="utf-8")
    nested_dir = metadata_dir / "nested"
    nested_dir.mkdir()
    (nested_dir / "broken.yml").write_text("metadata: [broken\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "folder", "metadata_file_location": str(metadata_dir)},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["validated_files"] == 1
    assert payload["files"] == ["godzilla.yml"]


def test_validate_metadata_folder_rejects_top_level_yaml_without_metadata(client, tmp_path):
    metadata_dir = tmp_path / "metadata"
    metadata_dir.mkdir()
    (metadata_dir / "godzilla.yml").write_text("metadata:\n  test:\n    title: Godzilla\n", encoding="utf-8")
    (metadata_dir / "broken.yml").write_text("templates:\n  sample:\n    test: true\n", encoding="utf-8")
    (metadata_dir / "empty.yml").write_text("metadata: {}\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "folder", "metadata_file_location": str(metadata_dir)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["error"] == "Metadata folder path: Scanned 3 top-level YAML files and found 2 invalid files."
    assert payload["error_details"]["text"] == payload["error"]
    assert payload["files"] == ["Top-level `metadata:` was not found in `broken.yml`.", "Top-level `metadata:` in `empty.yml` must be a non-empty mapping."]


def test_validate_collection_folder_rejects_top_level_yaml_without_collections(client, tmp_path):
    collection_dir = tmp_path / "collections"
    collection_dir.mkdir()
    (collection_dir / "godzilla.yml").write_text("collections:\n  test:\n    title: Godzilla\n", encoding="utf-8")
    (collection_dir / "broken.yml").write_text("templates:\n  sample:\n    test: true\n", encoding="utf-8")
    (collection_dir / "empty.yml").write_text("collections: {}\n", encoding="utf-8")

    resp = client.post(
        "/validate_collection_file",
        json={"collection_file_type": "folder", "collection_file_location": str(collection_dir)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["error"] == "Collection folder path: Scanned 3 top-level YAML files and found 2 invalid files."
    assert payload["error_details"]["text"] == payload["error"]
    assert payload["files"] == ["Top-level `collections:` was not found in `broken.yml`.", "Top-level `collections:` in `empty.yml` must be a non-empty mapping."]


def test_validate_metadata_url_rejects_missing_top_level_metadata(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 200
        reason = "OK"
        text = "templates:\n  sample:\n    default: true\n"

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "url", "metadata_file_location": "https://example.com/metadata.yml"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["error"] == "Top-level `metadata:` was not found in `metadata.yml`."


def test_validate_metadata_file_accepts_git(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 200
        reason = "OK"
        text = "metadata:\n  test:\n    title: Example\n"

    captured = {}

    def _fake_get(url, timeout=10):
        captured["url"] = url
        return _Resp()

    monkeypatch.setattr(qs_module.validations.requests, "get", _fake_get)

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "git", "metadata_file_location": "bullmoose20/godzilla.yml"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["valid"] is True
    assert captured["url"] == "https://raw.githubusercontent.com/Kometa-Team/Community-Configs/master/bullmoose20/godzilla.yml"


def test_validate_collection_file_rejects_repo_without_custom_repo(client):
    resp = client.post(
        "/validate_collection_file",
        json={"collection_file_type": "repo", "collection_file_location": "bullmoose20/collections.yml"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["error"] == "Collection file repo entries require Custom Repo to be configured and saved first within the Settings page."


def test_validate_playlist_file_rejects_repo_without_custom_repo(client):
    resp = client.post(
        "/validate_playlist_file",
        json={"playlist_file_type": "repo", "playlist_file_location": "bullmoose20/playlists.yml"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["error"] == "Playlist file repo entries require Custom Repo to be configured and saved first within the Settings page."


def test_validate_metadata_file_rejects_repo_without_custom_repo(client):
    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "repo", "metadata_file_location": "bullmoose20/godzilla.yml"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert payload["error"] == "Metadata file repo entries require Custom Repo to be configured and saved first within the Settings page."


def test_validate_metadata_file_accepts_repo_with_saved_custom_repo(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 200
        reason = "OK"
        text = "metadata:\n  test:\n    title: Example\n"

    captured = {}

    def _fake_get(url, timeout=10):
        captured["url"] = url
        return _Resp()

    monkeypatch.setattr(
        qs_module.validations.persistence,
        "retrieve_settings",
        lambda _section: {"settings": {"custom_repo": "https://github.com/example/custom-repo/tree/master"}},
    )
    monkeypatch.setattr(qs_module.validations.requests, "get", _fake_get)

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "repo", "metadata_file_location": "bullmoose20/godzilla.yml"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["valid"] is True
    assert captured["url"] == "https://raw.githubusercontent.com/example/custom-repo/master/bullmoose20/godzilla.yml"


def test_validate_metadata_file_rejects_url_in_file_mode(client):
    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "file", "metadata_file_location": "https://example.com/metadata.yml"},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "local file path" in payload["error"]


def test_validate_metadata_file_rejects_invalid_local_yaml(client, tmp_path):
    metadata_file = tmp_path / "metadata.yml"
    metadata_file.write_text("metadata: [broken\n", encoding="utf-8")

    resp = client.post(
        "/validate_metadata_file",
        json={"metadata_file_type": "file", "metadata_file_location": str(metadata_file)},
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "valid YAML" in payload["error"]


def test_autosave_library_rejects_invalid_metadata_files(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 404
        reason = "Not Found"
        text = ""

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())

    resp = client.post(
        "/autosave_library/mov-library_movies",
        json={
            "mov-library_movies-library": "Movies",
            "mov-library_movies-metadata_files": '[{"type":"url","location":"https://example.com/missing.yml"}]',
        },
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "Invalid metadata files" in payload["error"]


def test_autosave_library_rejects_invalid_collection_files(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 404
        reason = "Not Found"
        text = ""

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())

    resp = client.post(
        "/autosave_library/mov-library_movies",
        json={
            "mov-library_movies-library": "Movies",
            "mov-library_movies-collection_files": '[{"type":"url","location":"https://example.com/missing.yml"}]',
        },
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "Invalid collection files" in payload["error"]


def test_autosave_library_accepts_managed_relative_collection_folder_path(client, isolated_config_dir, monkeypatch, qs_module):
    import json

    managed_dir = isolated_config_dir / "collection_files"
    managed_dir.mkdir(parents=True, exist_ok=True)
    (managed_dir / "godzilla.yml").write_text("collections:\n  test:\n    title: Godzilla\n", encoding="utf-8")

    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))

    resp = client.post(
        "/autosave_library/mov-library_movies",
        json={
            "config_name": "pytest_autosave_managed_collection_folder",
            "mov-library_movies-library": "Movies",
            "mov-library_movies-collection_files": '[{"type":"folder","location":"collection_files","validated":true}]',
        },
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    saved_entries = json.loads(payload["libraries"]["mov-library_movies-collection_files"])
    assert len(saved_entries) == 1
    assert saved_entries[0]["type"] == "folder"
    assert saved_entries[0]["validated"] is True
    assert saved_entries[0]["location"].startswith("config/pytest_autosave_managed_collection_folder/collection_files/mov-library_movies/")


def test_autosave_library_rejects_invalid_overlay_files(client, monkeypatch, qs_module):
    class _Resp:
        status_code = 404
        reason = "Not Found"
        text = ""

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())

    resp = client.post(
        "/autosave_library/mov-library_movies",
        json={
            "mov-library_movies-library": "Movies",
            "mov-library_movies-overlay_files": '[{"type":"url","location":"https://example.com/missing.yml"}]',
        },
    )
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "Invalid overlay files" in payload["error"]


def test_autosave_library_organizes_overlay_folder(client, isolated_config_dir, tmp_path):
    import json

    from modules import database

    config_name = "pytest_autosave_overlay_folder"
    overlay_dir = tmp_path / "overlays"
    overlay_dir.mkdir(parents=True, exist_ok=True)
    (overlay_dir / "movies.yml").write_text("overlays:\n  test:\n    template:\n      - name: ribbon\n", encoding="utf-8")

    resp = client.post(
        "/autosave_library/mov-library_movies",
        json={
            "config_name": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-overlay_files": json.dumps([{"type": "folder", "location": str(overlay_dir)}], ensure_ascii=True),
        },
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["normalized"] is True

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    overlay_entries = json.loads(stored["libraries"]["mov-library_movies-overlay_files"])
    assert len(overlay_entries) == 1
    assert overlay_entries[0]["type"] == "folder"
    managed_location = overlay_entries[0]["location"]
    assert managed_location.startswith(f"config/{config_name}/overlay_files/mov-library_movies/")
    managed_dir = isolated_config_dir.parent / managed_location
    assert managed_dir.is_dir()
    assert (managed_dir / "movies.yml").exists()


def test_output_metadata_file_entries_are_sorted():
    import json

    from modules import output

    parsed = output._parse_metadata_file_entries(
        json.dumps(
            [
                {"type": "url", "location": "https://example.com/zeta.yml"},
                {"type": "repo", "location": "custom/movies.yml"},
                {"type": "file", "location": "config/beta.yml"},
                {"type": "folder", "location": "config/zeta"},
                {"type": "git", "location": "community/alpha.yml"},
                {"type": "file", "location": "config/alpha.yml"},
                {"type": "folder", "location": "config/alpha"},
                {"type": "url", "location": "https://example.com/alpha.yml"},
            ]
        )
    )

    assert parsed == [
        {"file": "config/alpha.yml"},
        {"file": "config/beta.yml"},
        {"folder": "config/alpha"},
        {"folder": "config/zeta"},
        {"git": "community/alpha.yml"},
        {"repo": "custom/movies.yml"},
        {"url": "https://example.com/alpha.yml"},
        {"url": "https://example.com/zeta.yml"},
    ]


def test_output_collection_file_entries_are_sorted():
    import json

    from modules import output

    parsed = output._parse_collection_file_block_entries(
        json.dumps(
            [
                {"type": "url", "location": "https://example.com/zeta.yml"},
                {"type": "repo", "location": "custom/movies.yml"},
                {"type": "file", "location": "config/beta.yml"},
                {"type": "folder", "location": "config/zeta"},
                {"type": "git", "location": "community/alpha.yml"},
                {"type": "file", "location": "config/alpha.yml"},
                {"type": "folder", "location": "config/alpha"},
                {"type": "url", "location": "https://example.com/alpha.yml"},
            ]
        )
    )

    assert parsed == [
        {"file": "config/alpha.yml"},
        {"file": "config/beta.yml"},
        {"folder": "config/alpha"},
        {"folder": "config/zeta"},
        {"git": "community/alpha.yml"},
        {"repo": "custom/movies.yml"},
        {"url": "https://example.com/alpha.yml"},
        {"url": "https://example.com/zeta.yml"},
    ]


def test_output_file_entries_preserve_supported_schedules():
    import json

    from modules import output

    raw = json.dumps(
        [
            {"type": "file", "location": "config/metadata.yml", "schedule": "weekly(friday)"},
            {"type": "repo", "location": "custom/collections.yml", "schedule": "range(12/01-12/31)"},
        ]
    )

    assert output._parse_metadata_file_entries(raw) == [
        {"file": "config/metadata.yml", "schedule": "weekly(friday)"},
        {"repo": "custom/collections.yml", "schedule": "range(12/01-12/31)"},
    ]
    assert output._parse_collection_file_block_entries(raw) == [
        {"file": "config/metadata.yml", "schedule": "weekly(friday)"},
        {"repo": "custom/collections.yml", "schedule": "range(12/01-12/31)"},
    ]


def test_output_overlay_file_entries_drop_unsupported_schedules():
    import json

    from modules import output

    parsed = output._parse_overlay_file_block_entries(json.dumps([{"type": "file", "location": "config/overlays.yml", "schedule": "weekly(friday)"}]))

    assert parsed == [{"file": "config/overlays.yml"}]


def test_output_overlay_file_entries_are_sorted():
    import json

    from modules import output

    parsed = output._parse_overlay_file_block_entries(
        json.dumps(
            [
                {"type": "url", "location": "https://example.com/zeta.yml"},
                {"type": "repo", "location": "custom/movies.yml"},
                {"type": "file", "location": "config/beta.yml"},
                {"type": "folder", "location": "config/zeta"},
                {"type": "git", "location": "community/alpha.yml"},
                {"type": "file", "location": "config/alpha.yml"},
                {"type": "folder", "location": "config/alpha"},
                {"type": "url", "location": "https://example.com/alpha.yml"},
            ]
        )
    )

    assert parsed == [
        {"file": "config/alpha.yml"},
        {"file": "config/beta.yml"},
        {"folder": "config/alpha"},
        {"folder": "config/zeta"},
        {"git": "community/alpha.yml"},
        {"repo": "custom/movies.yml"},
        {"url": "https://example.com/alpha.yml"},
        {"url": "https://example.com/zeta.yml"},
    ]


def test_clean_form_data_preserves_overlay_language_multiselect_values():
    from werkzeug.datastructures import MultiDict

    from modules import persistence

    payload = MultiDict(
        [
            ("mov-library_movies-movie-template_overlay_languages[languages]", "en"),
            ("mov-library_movies-movie-template_overlay_languages[languages]", "ja"),
            ("mov-library_movies-movie-template_overlay_languages[style]", "square"),
        ]
    )

    cleaned = persistence.clean_form_data(payload)

    assert cleaned["mov-library_movies-movie-template_overlay_languages[languages]"] == ["en", "ja"]
    assert cleaned["mov-library_movies-movie-template_overlay_languages[style]"] == "square"


def test_build_libraries_section_emits_metadata_files(app):
    import json

    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_metadata_files={
                "movies": {
                    "mov-library_movies-metadata_files": json.dumps(
                        [
                            {"type": "url", "location": "https://example.com/movies_refresh.yml"},
                            {"type": "repo", "location": "custom/movies_meta.yml"},
                            {"type": "file", "location": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\godzilla.yml"},
                            {"type": "folder", "location": "config\\metadata\\movies"},
                            {"type": "git", "location": "bullmoose20/collections/godzilla.yml"},
                        ]
                    )
                }
            },
        )

        assert libraries_section["libraries"]["Movies"]["metadata_files"] == [
            {"file": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\godzilla.yml"},
            {"folder": "config\\metadata\\movies"},
            {"git": "bullmoose20/collections/godzilla.yml"},
            {"repo": "custom/movies_meta.yml"},
            {"url": "https://example.com/movies_refresh.yml"},
        ]
    assert list(libraries_section["libraries"]["Movies"].keys())[:2] == ["template_variables", "metadata_files"]


def test_build_libraries_section_emits_raw_overlay_files(app):
    import json

    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-overlay_files": json.dumps(
                        [
                            {"type": "url", "location": "https://example.com/movies_refresh.yml"},
                            {"type": "repo", "location": "custom/movies_overlay.yml"},
                            {"type": "file", "location": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\overlays.yml"},
                            {"type": "folder", "location": "config\\overlays\\movies"},
                            {"type": "git", "location": "bullmoose20/overlays.yml"},
                        ]
                    )
                }
            },
        )

        assert libraries_section["libraries"]["Movies"]["overlay_files"] == [
            {"file": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\overlays.yml"},
            {"folder": "config\\overlays\\movies"},
            {"git": "bullmoose20/overlays.yml"},
            {"repo": "custom/movies_overlay.yml"},
            {"url": "https://example.com/movies_refresh.yml"},
        ]
    assert list(libraries_section["libraries"]["Movies"].keys())[:2] == ["template_variables", "overlay_files"]


@pytest.mark.parametrize(
    "field,location",
    [
        ("metadata_files", "https://example.com/custom-metadata.yml"),
        ("collection_files", "https://example.com/custom-collection.yml"),
        ("overlay_files", "https://example.com/custom-overlay.yml"),
    ],
)
def test_normalize_library_file_entries_preserves_template_variables(field, location):
    import json

    from modules.library_file_entries import _normalize_library_file_entries_payload

    raw_entry = {
        "type": "url",
        "location": location,
        "template_variables": {
            "resolution_only": True,
            "custom_text": "value",
        },
        "validated": True,
    }

    normalized, errors, changed = _normalize_library_file_entries_payload(
        {f"mov-library_movies-{field}": json.dumps([raw_entry])},
        config_name="pytest_file_template_vars",
        validate_local=True,
    )

    assert errors == []
    assert changed is False
    entries = json.loads(normalized[f"mov-library_movies-{field}"])
    assert entries == [raw_entry]


def test_build_libraries_section_emits_overlay_file_template_variables(app):
    import json

    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-overlay_files": json.dumps(
                        [
                            {
                                "type": "file",
                                "location": "config/overlays/media_info.yml",
                                "template_variables": {
                                    "resolution_only": True,
                                    "horizontal_align": "left",
                                    "use_gradient_bottom": False,
                                },
                            }
                        ]
                    )
                }
            },
        )

    assert libraries_section["libraries"]["Movies"]["overlay_files"] == [
        {
            "file": "config/overlays/media_info.yml",
            "template_variables": {
                "resolution_only": True,
                "horizontal_align": "left",
                "use_gradient_bottom": False,
            },
        }
    ]


def test_build_libraries_section_emits_metadata_file_template_variables(app):
    import json

    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_metadata_files={
                "movies": {
                    "mov-library_movies-metadata_files": json.dumps(
                        [
                            {
                                "type": "file",
                                "location": "config/metadata/custom_metadata.yml",
                                "template_variables": {
                                    "include_extras": True,
                                    "label": "Imported",
                                },
                            }
                        ]
                    )
                }
            },
        )

    assert libraries_section["libraries"]["Movies"]["metadata_files"] == [
        {
            "file": "config/metadata/custom_metadata.yml",
            "template_variables": {
                "include_extras": True,
                "label": "Imported",
            },
        }
    ]


def test_build_libraries_section_emits_collection_file_template_variables(app):
    import json

    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collection_files={
                "movies": {
                    "mov-library_movies-collection_files": json.dumps(
                        [
                            {
                                "type": "file",
                                "location": "config/collections/custom_collection.yml",
                                "template_variables": {
                                    "radarr_add_missing": True,
                                    "schedule_christmas": "range(12/01-12/31)",
                                },
                            }
                        ]
                    )
                }
            },
        )

    assert libraries_section["libraries"]["Movies"]["collection_files"] == [
        {
            "file": "config/collections/custom_collection.yml",
            "template_variables": {
                "radarr_add_missing": True,
                "schedule_christmas": "range(12/01-12/31)",
            },
        }
    ]


def test_build_libraries_section_emits_collection_files(app):
    import json

    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={"movies": {"mov-library_movies-collection_collectionless": True}},
            movie_collection_files={
                "movies": {
                    "mov-library_movies-collection_files": json.dumps(
                        [
                            {"type": "url", "location": "https://example.com/movies_refresh.yml"},
                            {"type": "repo", "location": "custom/movies_meta.yml"},
                            {"type": "file", "location": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\godzilla.yml"},
                            {"type": "folder", "location": "config\\metadata\\movies"},
                            {"type": "git", "location": "bullmoose20/collections/godzilla.yml"},
                        ]
                    )
                }
            },
        )

        assert libraries_section["libraries"]["Movies"]["collection_files"] == [
            {"file": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\godzilla.yml"},
            {"folder": "config\\metadata\\movies"},
            {"git": "bullmoose20/collections/godzilla.yml"},
            {"repo": "custom/movies_meta.yml"},
            {"url": "https://example.com/movies_refresh.yml"},
            {"default": "collectionless"},
        ]


def test_build_libraries_section_preserves_collection_include_and_exclude(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_actor": True,
                    "mov-library_movies-template_collection_actor_include": ["Tom Hanks"],
                    "mov-library_movies-template_collection_actor_exclude": ["Morgan Freeman"],
                }
            },
        )

    actor_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "actor"),
        None,
    )
    assert actor_entry is not None
    assert actor_entry["template_variables"]["include"] == ["Tom Hanks"]
    assert actor_entry["template_variables"]["exclude"] == ["Morgan Freeman"]


def test_build_libraries_section_preserves_chart_builder_size_template_variables(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_tautulli": True,
                    "mov-library_movies-template_collection_tautulli_list_days": "14",
                    "mov-library_movies-template_collection_tautulli_list_size": "50",
                    "mov-library_movies-template_collection_tautulli_list_days_popular": "7",
                    "mov-library_movies-template_collection_tautulli_list_size_watched": "25",
                    "mov-library_movies-template_collection_tautulli_image": "chart/color/plex",
                    "mov-library_movies-template_collection_tautulli_url_logo_popular": "https://example.com/plex-popular.png",
                    "mov-library_movies-template_collection_tautulli_sync_mode_watched": "append",
                    "mov-library_movies-template_collection_tautulli_cache_builders_popular": "0",
                    "mov-library_movies-template_collection_tautulli_collection_order_popular": "custom",
                    "mov-library_movies-collection_trakt": True,
                    "mov-library_movies-template_collection_trakt_limit": "75",
                    "mov-library_movies-template_collection_trakt_limit_popular": "50",
                    "mov-library_movies-template_collection_trakt_limit_recommended": "30",
                    "mov-library_movies-template_collection_trakt_image": "chart/color/trakt",
                    "mov-library_movies-template_collection_trakt_url_logo_collected": "https://example.com/trakt-collected.png",
                    "mov-library_movies-template_collection_trakt_sync_mode_recommended": "append",
                    "mov-library_movies-template_collection_trakt_cache_builders_trending": "0",
                    "mov-library_movies-template_collection_trakt_collection_order_watched": "custom",
                    "mov-library_movies-template_collection_trakt_radarr_folder_collected": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_trakt_sonarr_search_watched": "false",
                    "mov-library_movies-collection_tmdb": True,
                    "mov-library_movies-template_collection_tmdb_limit": "60",
                    "mov-library_movies-template_collection_tmdb_limit_airing": "20",
                    "mov-library_movies-template_collection_tmdb_limit_trending": "40",
                    "mov-library_movies-template_collection_tmdb_allowed_libraries": "show",
                    "mov-library_movies-template_collection_tmdb_image": "chart/color/tmdb",
                    "mov-library_movies-template_collection_tmdb_url_logo_airing": "https://example.com/tmdb-airing.png",
                    "mov-library_movies-template_collection_tmdb_collection_order_air": "custom",
                    "mov-library_movies-template_collection_tmdb_radarr_folder_top": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_tmdb_sonarr_search_air": "false",
                    "mov-library_movies-collection_simkl": True,
                    "mov-library_movies-template_collection_simkl_period": "week",
                    "mov-library_movies-template_collection_simkl_limit_trending_today": "15",
                    "mov-library_movies-template_collection_simkl_limit_dvd": "10",
                    "mov-library_movies-template_collection_simkl_image": "chart/color/simkl",
                    "mov-library_movies-template_collection_simkl_url_logo_trending_week": "https://example.com/simkl-week.png",
                    "mov-library_movies-template_collection_simkl_collection_order_dvd": "custom",
                    "mov-library_movies-template_collection_simkl_radarr_folder_dvd": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_simkl_sonarr_search_trending_week": "false",
                    "mov-library_movies-collection_anilist": True,
                    "mov-library_movies-template_collection_anilist_limit": "80",
                    "mov-library_movies-template_collection_anilist_limit_popular": "40",
                    "mov-library_movies-template_collection_anilist_limit_season": "25",
                    "mov-library_movies-template_collection_anilist_image": "chart/color/anilist",
                    "mov-library_movies-template_collection_anilist_url_logo_season": "https://example.com/anilist-season.png",
                    "mov-library_movies-template_collection_anilist_sync_mode_trending": "append",
                    "mov-library_movies-template_collection_anilist_cache_builders_season": "0",
                    "mov-library_movies-template_collection_anilist_collection_order_top": "custom",
                    "mov-library_movies-template_collection_anilist_radarr_folder_popular": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_anilist_sonarr_search_season": "false",
                    "mov-library_movies-collection_myanimelist": True,
                    "mov-library_movies-template_collection_myanimelist_limit": "90",
                    "mov-library_movies-template_collection_myanimelist_limit_favorited": "45",
                    "mov-library_movies-template_collection_myanimelist_limit_airing": "12",
                    "mov-library_movies-template_collection_myanimelist_starting_only": "true",
                    "mov-library_movies-template_collection_myanimelist_starting_only_season": "false",
                    "mov-library_movies-template_collection_myanimelist_image": "chart/color/mal",
                    "mov-library_movies-template_collection_myanimelist_url_logo_favorited": "https://example.com/mal-favorited.png",
                    "mov-library_movies-template_collection_myanimelist_sync_mode_season": "append",
                    "mov-library_movies-template_collection_myanimelist_cache_builders_airing": "0",
                    "mov-library_movies-template_collection_myanimelist_collection_order_top": "custom",
                    "mov-library_movies-template_collection_myanimelist_radarr_folder_favorited": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_myanimelist_sonarr_search_season": "false",
                    "mov-library_movies-collection_basic": True,
                    "mov-library_movies-template_collection_basic_limit": "20",
                    "mov-library_movies-template_collection_basic_limit_released": "10",
                    "mov-library_movies-template_collection_basic_limit_episodes": "5",
                    "mov-library_movies-template_collection_basic_allowed_libraries": "show",
                    "mov-library_movies-template_collection_basic_schedule": "weekly(sunday)",
                    "mov-library_movies-template_collection_basic_url_logo_released": "https://example.com/released.png",
                    "mov-library_movies-template_collection_basic_sort_by_episodes": "episode_air_date.asc",
                    "mov-library_movies-collection_letterboxd": True,
                    "mov-library_movies-template_collection_letterboxd_limit": "120",
                    "mov-library_movies-template_collection_letterboxd_limit_1001_movies": "80",
                    "mov-library_movies-template_collection_letterboxd_limit_top_500": "60",
                    "mov-library_movies-template_collection_letterboxd_limit_women_directors": "40",
                    "mov-library_movies-template_collection_letterboxd_allowed_libraries": "movie",
                    "mov-library_movies-template_collection_letterboxd_image": "chart/color/letterboxd",
                    "mov-library_movies-template_collection_letterboxd_url_logo_top_500": "https://example.com/letterboxd-top-500.png",
                    "mov-library_movies-template_collection_letterboxd_url_logo_cannes": "https://example.com/letterboxd-cannes.png",
                    "mov-library_movies-template_collection_letterboxd_sync_mode_oscars": "append",
                    "mov-library_movies-template_collection_letterboxd_cache_builders_black_directors": "0",
                    "mov-library_movies-template_collection_letterboxd_collection_order_cannes": "custom",
                    "mov-library_movies-template_collection_letterboxd_radarr_folder_women_directors": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_letterboxd_sonarr_search_imdb_top_250": "false",
                    "mov-library_movies-collection_imdb": True,
                    "mov-library_movies-template_collection_imdb_limit": "250",
                    "mov-library_movies-template_collection_imdb_allowed_libraries": "movie",
                    "mov-library_movies-template_collection_imdb_url_logo_lowest": "https://example.com/lowest.png",
                    "mov-library_movies-template_collection_imdb_collection_order_top": "custom",
                    "mov-library_movies-template_collection_imdb_radarr_folder_top": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_imdb_sonarr_search_popular": "false",
                    "mov-library_movies-collection_other_chart": True,
                    "mov-library_movies-template_collection_other_chart_limit": "125",
                    "mov-library_movies-collection_streaming": True,
                    "mov-library_movies-template_collection_streaming_limit": "500",
                    "mov-library_movies-template_collection_streaming_discover_limit": "150",
                    "mov-library_movies-collection_seasonal": True,
                    "mov-library_movies-template_collection_seasonal_limit": "30",
                    "mov-library_movies-template_collection_seasonal_limit_halloween": "12",
                    "mov-library_movies-collection_year": True,
                    "mov-library_movies-template_collection_year_limit": "8",
                    "mov-library_movies-collection_content_rating_us": True,
                    "mov-library_movies-template_collection_content_rating_us_search_term": "content_rating",
                    "mov-library_movies-template_collection_content_rating_us_image": "content_rating/us/<<key_name>>",
                    "mov-library_movies-template_collection_content_rating_us_translation_key": "content_rating",
                    "mov-library_movies-template_collection_content_rating_us_limit": "40",
                    "mov-library_movies-template_collection_content_rating_us_limit_other": "5",
                    "mov-library_movies-template_collection_content_rating_us_child_visible_home_overrides": '{"PG-13": "true"}',
                    "mov-library_movies-template_collection_content_rating_us_child_hub_priority_overrides": '{"PG-13": "1"}',
                    "mov-library_movies-template_collection_content_rating_us_child_image_overrides": '{"PG-13": "content_rating/us/PG-13-custom"}',
                    "mov-library_movies-template_collection_content_rating_us_child_item_radarr_tag_overrides": '{"R": "rating,r"}',
                }
            },
        )

    collection_entries = libraries_section["libraries"]["Movies"]["collection_files"]

    tautulli_entry = next((entry for entry in collection_entries if entry.get("default") == "tautulli"), None)
    tmdb_entry = next((entry for entry in collection_entries if entry.get("default") == "tmdb"), None)
    simkl_entry = next((entry for entry in collection_entries if entry.get("default") == "simkl"), None)
    anilist_entry = next((entry for entry in collection_entries if entry.get("default") == "anilist"), None)
    myanimelist_entry = next((entry for entry in collection_entries if entry.get("default") == "myanimelist"), None)
    basic_entry = next((entry for entry in collection_entries if entry.get("default") == "basic"), None)
    letterboxd_entry = next((entry for entry in collection_entries if entry.get("default") == "letterboxd"), None)
    imdb_entry = next((entry for entry in collection_entries if entry.get("default") == "imdb"), None)
    other_chart_entry = next((entry for entry in collection_entries if entry.get("default") == "other_chart"), None)
    streaming_entry = next((entry for entry in collection_entries if entry.get("default") == "streaming"), None)
    seasonal_entry = next((entry for entry in collection_entries if entry.get("default") == "seasonal"), None)
    year_entry = next((entry for entry in collection_entries if entry.get("default") == "year"), None)
    content_rating_us_entry = next((entry for entry in collection_entries if entry.get("default") == "content_rating_us"), None)

    assert tautulli_entry["template_variables"]["list_days"] == "14"
    assert tautulli_entry["template_variables"]["list_size"] == "50"
    assert tautulli_entry["template_variables"]["list_days_popular"] == "7"
    assert tautulli_entry["template_variables"]["list_size_watched"] == "25"
    assert tautulli_entry["template_variables"]["image"] == "chart/color/plex"
    assert tautulli_entry["template_variables"]["url_logo_popular"] == "https://example.com/plex-popular.png"
    assert tautulli_entry["template_variables"]["sync_mode_watched"] == "append"
    assert tautulli_entry["template_variables"]["cache_builders_popular"] == "0"
    assert tautulli_entry["template_variables"]["collection_order_popular"] == "custom"
    assert tmdb_entry["template_variables"]["limit"] == "60"
    assert tmdb_entry["template_variables"]["limit_airing"] == "20"
    assert tmdb_entry["template_variables"]["limit_trending"] == "40"
    assert tmdb_entry["template_variables"]["allowed_libraries"] == "show"
    assert tmdb_entry["template_variables"]["image"] == "chart/color/tmdb"
    assert tmdb_entry["template_variables"]["url_logo_airing"] == "https://example.com/tmdb-airing.png"
    assert tmdb_entry["template_variables"]["collection_order_air"] == "custom"
    assert tmdb_entry["template_variables"]["radarr_folder_top"] == r"C:\Media\Movies"
    assert tmdb_entry["template_variables"]["sonarr_search_air"] is False
    assert simkl_entry["template_variables"]["period"] == "week"
    assert simkl_entry["template_variables"]["limit_trending_today"] == "15"
    assert simkl_entry["template_variables"]["limit_dvd"] == "10"
    assert simkl_entry["template_variables"]["image"] == "chart/color/simkl"
    assert simkl_entry["template_variables"]["url_logo_trending_week"] == "https://example.com/simkl-week.png"
    assert simkl_entry["template_variables"]["collection_order_dvd"] == "custom"
    assert simkl_entry["template_variables"]["radarr_folder_dvd"] == r"C:\Media\Movies"
    assert simkl_entry["template_variables"]["sonarr_search_trending_week"] is False
    assert anilist_entry["template_variables"]["limit"] == "80"
    assert anilist_entry["template_variables"]["limit_popular"] == "40"
    assert anilist_entry["template_variables"]["limit_season"] == "25"
    assert anilist_entry["template_variables"]["image"] == "chart/color/anilist"
    assert anilist_entry["template_variables"]["url_logo_season"] == "https://example.com/anilist-season.png"
    assert anilist_entry["template_variables"]["sync_mode_trending"] == "append"
    assert anilist_entry["template_variables"]["cache_builders_season"] == "0"
    assert anilist_entry["template_variables"]["collection_order_top"] == "custom"
    assert anilist_entry["template_variables"]["radarr_folder_popular"] == r"C:\Media\Movies"
    assert anilist_entry["template_variables"]["sonarr_search_season"] is False
    assert myanimelist_entry["template_variables"]["limit"] == "90"
    assert myanimelist_entry["template_variables"]["limit_favorited"] == "45"
    assert myanimelist_entry["template_variables"]["limit_airing"] == "12"
    assert myanimelist_entry["template_variables"]["starting_only"] is True
    assert myanimelist_entry["template_variables"]["starting_only_season"] is False
    assert myanimelist_entry["template_variables"]["image"] == "chart/color/mal"
    assert myanimelist_entry["template_variables"]["url_logo_favorited"] == "https://example.com/mal-favorited.png"
    assert myanimelist_entry["template_variables"]["sync_mode_season"] == "append"
    assert myanimelist_entry["template_variables"]["cache_builders_airing"] == "0"
    assert myanimelist_entry["template_variables"]["collection_order_top"] == "custom"
    assert myanimelist_entry["template_variables"]["radarr_folder_favorited"] == r"C:\Media\Movies"
    assert myanimelist_entry["template_variables"]["sonarr_search_season"] is False
    assert basic_entry["template_variables"]["limit"] == "20"
    assert basic_entry["template_variables"]["limit_released"] == "10"
    assert basic_entry["template_variables"]["limit_episodes"] == "5"
    assert basic_entry["template_variables"]["allowed_libraries"] == "show"
    assert basic_entry["template_variables"]["schedule"] == "weekly(sunday)"
    assert basic_entry["template_variables"]["url_logo_released"] == "https://example.com/released.png"
    assert basic_entry["template_variables"]["sort_by_episodes"] == "episode_air_date.asc"
    assert letterboxd_entry["template_variables"]["limit"] == "120"
    assert letterboxd_entry["template_variables"]["limit_1001_movies"] == "80"
    assert letterboxd_entry["template_variables"]["limit_top_500"] == "60"
    assert letterboxd_entry["template_variables"]["limit_women_directors"] == "40"
    assert letterboxd_entry["template_variables"]["allowed_libraries"] == "movie"
    assert letterboxd_entry["template_variables"]["image"] == "chart/color/letterboxd"
    assert letterboxd_entry["template_variables"]["url_logo_top_500"] == "https://example.com/letterboxd-top-500.png"
    assert letterboxd_entry["template_variables"]["url_logo_cannes"] == "https://example.com/letterboxd-cannes.png"
    assert letterboxd_entry["template_variables"]["sync_mode_oscars"] == "append"
    assert letterboxd_entry["template_variables"]["cache_builders_black_directors"] == "0"
    assert letterboxd_entry["template_variables"]["collection_order_cannes"] == "custom"
    assert letterboxd_entry["template_variables"]["radarr_folder_women_directors"] == r"C:\Media\Movies"
    assert letterboxd_entry["template_variables"]["sonarr_search_imdb_top_250"] is False
    assert imdb_entry["template_variables"]["limit"] == "250"
    assert imdb_entry["template_variables"]["allowed_libraries"] == "movie"
    assert imdb_entry["template_variables"]["url_logo_lowest"] == "https://example.com/lowest.png"
    assert imdb_entry["template_variables"]["collection_order_top"] == "custom"
    assert imdb_entry["template_variables"]["radarr_folder_top"] == r"C:\Media\Movies"
    assert imdb_entry["template_variables"]["sonarr_search_popular"] is False
    assert other_chart_entry["template_variables"]["limit"] == "125"
    assert streaming_entry["template_variables"]["limit"] == "500"
    assert streaming_entry["template_variables"]["discover_limit"] == "150"
    assert seasonal_entry["template_variables"]["limit"] == "30"
    assert seasonal_entry["template_variables"]["limit_halloween"] == "12"
    assert year_entry["template_variables"]["limit"] == "8"
    assert content_rating_us_entry["template_variables"]["search_term"] == "content_rating"
    assert content_rating_us_entry["template_variables"]["image"] == "content_rating/us/<<key_name>>"
    assert content_rating_us_entry["template_variables"]["translation_key"] == "content_rating"
    assert content_rating_us_entry["template_variables"]["limit"] == "40"
    assert content_rating_us_entry["template_variables"]["limit_other"] == "5"
    assert content_rating_us_entry["template_variables"]["visible_home_PG-13"] is True
    assert content_rating_us_entry["template_variables"]["hub_priority_PG-13"] == "1"
    assert content_rating_us_entry["template_variables"]["image_PG-13"] == "content_rating/us/PG-13-custom"
    assert content_rating_us_entry["template_variables"]["item_radarr_tag_R"] == ["rating", "r"]


def test_build_libraries_section_normalizes_collection_arr_tag_lists(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            show_libraries={"sho-library_shows-library": "Shows"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_franchise": True,
                    "mov-library_movies-template_collection_franchise_build_collection": False,
                    "mov-library_movies-template_collection_franchise_radarr_folder": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_franchise_radarr_tag": '["4k", "favorite"]',
                    "mov-library_movies-template_collection_franchise_item_radarr_tag": '["collected", "franchise"]',
                    "mov-library_movies-template_collection_franchise_title_override": '{"10": "Star Wars: Skywalker Saga"}',
                }
            },
            show_collections={
                "shows": {
                    "sho-library_shows-collection_franchise": True,
                    "sho-library_shows-template_collection_franchise_build_collection": False,
                    "sho-library_shows-template_collection_franchise_sonarr_folder": r"C:\Media\Shows",
                    "sho-library_shows-template_collection_franchise_sonarr_monitor": "future",
                    "sho-library_shows-template_collection_franchise_sonarr_tag": '["ongoing", "priority"]',
                    "sho-library_shows-template_collection_franchise_item_sonarr_tag": '["watched", "tracked"]',
                }
            },
        )

    movie_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "franchise"),
        None,
    )
    show_entry = next(
        (entry for entry in libraries_section["libraries"]["Shows"]["collection_files"] if entry.get("default") == "franchise"),
        None,
    )

    assert movie_entry is not None
    assert show_entry is not None
    assert movie_entry["template_variables"]["build_collection"] is False
    assert movie_entry["template_variables"]["radarr_folder"] == r"C:\Media\Movies"
    assert movie_entry["template_variables"]["radarr_tag"] == ["4k", "favorite"]
    assert movie_entry["template_variables"]["item_radarr_tag"] == ["collected", "franchise"]
    assert movie_entry["template_variables"]["title_override"] == {"10": "Star Wars: Skywalker Saga"}
    assert show_entry["template_variables"]["build_collection"] is False
    assert show_entry["template_variables"]["sonarr_folder"] == r"C:\Media\Shows"
    assert show_entry["template_variables"]["sonarr_monitor"] == "future"
    assert show_entry["template_variables"]["sonarr_tag"] == ["ongoing", "priority"]
    assert show_entry["template_variables"]["item_sonarr_tag"] == ["watched", "tracked"]


def test_runtime_config_schema_accepts_franchise_build_collection_and_title_override(isolated_config_dir):
    import json

    import jsonschema

    schema_path = isolated_config_dir / ".schema" / "config-schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    sample = {
        "plex": {"url": "http://example", "token": "x"},
        "tmdb": {"apikey": "x"},
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "franchise",
                        "template_variables": {
                            "build_collection": False,
                            "title_override": {"10": "Star Wars: Skywalker Saga"},
                        },
                    }
                ]
            }
        },
    }

    errors = sorted(jsonschema.Draft7Validator(schema).iter_errors(sample), key=lambda err: list(err.path))

    assert errors == []


def test_runtime_config_schema_accepts_external_file_template_variables(isolated_config_dir):
    import json

    import jsonschema

    schema_path = isolated_config_dir / ".schema" / "config-schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    sample = {
        "plex": {"url": "http://example", "token": "x"},
        "tmdb": {"apikey": "x"},
        "playlist_files": [
            {
                "folder": "config/custom/playlists",
                "template_variables": {
                    "custom_playlist_flag": True,
                    "custom_playlist_values": ["one", 2],
                },
            }
        ],
        "libraries": {
            "Movies": {
                "metadata_files": [
                    {
                        "file": "config/custom/metadata.yml",
                        "template_variables": {
                            "custom_metadata_flag": True,
                            "custom_metadata_text": "anything",
                        },
                    }
                ],
                "collection_files": [
                    {
                        "folder": "config/custom/collections",
                        "template_variables": {
                            "custom_collection_flag": True,
                            "custom_collection_values": ["one", 2],
                        },
                    }
                ],
                "overlay_files": [
                    {
                        "file": "config/custom/overlay.yml",
                        "template_variables": {
                            "video_only": True,
                            "resolution_only": True,
                            "custom_overlay_map": {"nested": True},
                        },
                    }
                ],
            }
        },
    }

    errors = sorted(jsonschema.Draft7Validator(schema).iter_errors(sample), key=lambda err: list(err.path))

    assert errors == []


def test_runtime_config_schema_accepts_playlist_exclude_users_keyed_override(isolated_config_dir):
    import json

    import jsonschema

    schema_path = isolated_config_dir / ".schema" / "config-schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    sample = {
        "plex": {"url": "http://example", "token": "x"},
        "tmdb": {"apikey": "x"},
        "playlist_files": [
            {
                "default": "playlist",
                "template_variables": {
                    "libraries": ["Movies"],
                    "exclude_users_mcu": ["guest"],
                },
            }
        ],
    }

    errors = sorted(jsonschema.Draft7Validator(schema).iter_errors(sample), key=lambda err: list(err.path))

    assert errors == []


def test_runtime_config_schema_accepts_seasonal_child_radarr_add_missing(isolated_config_dir):
    import json

    import jsonschema

    schema_path = isolated_config_dir / ".schema" / "config-schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    sample = {
        "plex": {"url": "http://example", "token": "x"},
        "tmdb": {"apikey": "x"},
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "seasonal",
                        "template_variables": {
                            "radarr_add_missing_christmas": True,
                        },
                    }
                ]
            }
        },
    }

    errors = sorted(jsonschema.Draft7Validator(schema).iter_errors(sample), key=lambda err: list(err.path))

    assert errors == []


def test_build_libraries_section_emits_collection_hub_priority(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_content_rating_uk": True,
                    "mov-library_movies-template_collection_content_rating_uk_visible_home": "true",
                    "mov-library_movies-template_collection_content_rating_uk_hub_priority": "2",
                    "mov-library_movies-template_collection_content_rating_uk_visible_home_12A": "true",
                    "mov-library_movies-template_collection_content_rating_uk_hub_priority_12A": "1",
                }
            },
        )

    movie_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "content_rating_uk"),
        None,
    )

    assert movie_entry is not None
    assert movie_entry["template_variables"]["visible_home"] is True
    assert movie_entry["template_variables"]["hub_priority"] == "2"
    assert movie_entry["template_variables"]["visible_home_12A"] is True
    assert movie_entry["template_variables"]["hub_priority_12A"] == "1"


def test_build_libraries_section_prunes_default_seasonal_schedule_and_keeps_child_radarr(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_seasonal": True,
                    "mov-library_movies-template_collection_seasonal_schedule_memorial": "range(05/18-06/07)",
                    "mov-library_movies-template_collection_seasonal_radarr_add_missing_christmas": "true",
                }
            },
        )

    seasonal_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "seasonal"),
        None,
    )

    assert seasonal_entry is not None
    assert seasonal_entry["template_variables"] == {"radarr_add_missing_christmas": True}


def test_build_libraries_section_expands_franchise_dynamic_child_override_maps(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            show_libraries={"sho-library_shows-library": "Shows"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_franchise": True,
                    "mov-library_movies-template_collection_franchise_child_name_overrides": '{"10": "Skywalker Saga"}',
                    "mov-library_movies-template_collection_franchise_child_sync_mode_overrides": '{"10": "append"}',
                    "mov-library_movies-template_collection_franchise_child_name_mapping_overrides": '{"10": "Star Wars Skywalker Saga"}',
                    "mov-library_movies-template_collection_franchise_child_order_overrides": '{"10": "01"}',
                    "mov-library_movies-template_collection_franchise_child_movie_overrides": '{"10": ["1891", "1892"]}',
                    "mov-library_movies-template_collection_franchise_child_radarr_tag_overrides": '{"10": "4k,franchise"}',
                    "mov-library_movies-template_collection_franchise_child_radarr_add_missing_overrides": '{"10": "true"}',
                    "mov-library_movies-template_collection_franchise_child_file_poster_overrides": '{"10": "C:\\\\Posters\\\\star-wars.jpg"}',
                    "mov-library_movies-template_collection_franchise_child_url_background_overrides": '{"10": "https://example.com/star-wars-bg.jpg"}',
                    "mov-library_movies-template_collection_franchise_child_url_logo_overrides": '{"10": "https://example.com/star-wars-logo.png"}',
                }
            },
            show_collections={
                "shows": {
                    "sho-library_shows-collection_franchise": True,
                    "sho-library_shows-template_collection_franchise_child_summary_overrides": '{"1399": "Dragons and dynasties"}',
                    "sho-library_shows-template_collection_franchise_child_name_mapping_overrides": '{"1399": "Game of Thrones"}',
                    "sho-library_shows-template_collection_franchise_child_order_overrides": '{"1399": "02"}',
                    "sho-library_shows-template_collection_franchise_child_url_poster_overrides": '{"1399": "https://example.com/got.jpg"}',
                    "sho-library_shows-template_collection_franchise_child_collection_order_overrides": '{"1399": "custom"}',
                    "sho-library_shows-template_collection_franchise_child_sonarr_monitor_overrides": '{"1399": "future"}',
                    "sho-library_shows-template_collection_franchise_child_item_sonarr_tag_overrides": '{"1399": "tracked,priority"}',
                }
            },
        )

    movie_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "franchise"),
        None,
    )
    show_entry = next(
        (entry for entry in libraries_section["libraries"]["Shows"]["collection_files"] if entry.get("default") == "franchise"),
        None,
    )

    assert movie_entry is not None
    assert show_entry is not None
    assert movie_entry["template_variables"]["name_10"] == "Skywalker Saga"
    assert movie_entry["template_variables"]["sync_mode_10"] == "append"
    assert movie_entry["template_variables"]["name_mapping_10"] == "Star Wars Skywalker Saga"
    assert movie_entry["template_variables"]["order_10"] == "01"
    assert movie_entry["template_variables"]["movie_10"] == ["1891", "1892"]
    assert movie_entry["template_variables"]["radarr_tag_10"] == ["4k", "franchise"]
    assert movie_entry["template_variables"]["radarr_add_missing_10"] is True
    assert movie_entry["template_variables"]["file_poster_10"] == r"C:\Posters\star-wars.jpg"
    assert movie_entry["template_variables"]["url_background_10"] == "https://example.com/star-wars-bg.jpg"
    assert movie_entry["template_variables"]["url_logo_10"] == "https://example.com/star-wars-logo.png"
    assert show_entry["template_variables"]["summary_1399"] == "Dragons and dynasties"
    assert show_entry["template_variables"]["name_mapping_1399"] == "Game of Thrones"
    assert show_entry["template_variables"]["order_1399"] == "02"
    assert show_entry["template_variables"]["url_poster_1399"] == "https://example.com/got.jpg"
    assert show_entry["template_variables"]["collection_order_1399"] == "custom"
    assert show_entry["template_variables"]["sonarr_monitor_1399"] == "future"
    assert show_entry["template_variables"]["item_sonarr_tag_1399"] == ["tracked", "priority"]


def test_build_libraries_section_preserves_based_template_variables(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_based": True,
                    "mov-library_movies-template_collection_based_translation_key": "based",
                    "mov-library_movies-template_collection_based_schedule": "weekly(sunday)",
                    "mov-library_movies-template_collection_based_delete_collections_named": '["Old Based Collection"]',
                    "mov-library_movies-template_collection_based_keywords_books": '["based on book", "based on novel"]',
                    "mov-library_movies-template_collection_based_image_comics": "based/comics",
                    "mov-library_movies-template_collection_based_limit_true_story": "25",
                    "mov-library_movies-template_collection_based_sort_by_video_games": "release.desc",
                    "mov-library_movies-template_collection_based_url_poster_true_story": "https://example.com/true-story.jpg",
                    "mov-library_movies-template_collection_based_radarr_folder_books": r"C:\Media\Movies",
                    "mov-library_movies-template_collection_based_sonarr_search_video_games": "false",
                }
            },
        )

    based_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "based"),
        None,
    )

    assert based_entry is not None
    template_vars = based_entry["template_variables"]
    assert template_vars["translation_key"] == "based"
    assert template_vars["schedule"] == "weekly(sunday)"
    assert template_vars["delete_collections_named"] == ["Old Based Collection"]
    assert template_vars["keywords_books"] == ["based on book", "based on novel"]
    assert template_vars["image_comics"] == "based/comics"
    assert template_vars["limit_true_story"] == "25"
    assert template_vars["sort_by_video_games"] == "release.desc"
    assert template_vars["url_poster_true_story"] == "https://example.com/true-story.jpg"
    assert template_vars["radarr_folder_books"] == r"C:\Media\Movies"
    assert template_vars["sonarr_search_video_games"] is False


def test_build_libraries_section_preserves_collectionless_template_variables(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_collectionless": True,
                    "mov-library_movies-template_collection_collectionless_collection_mode": "hide",
                    "mov-library_movies-template_collection_collectionless_name_collectionless": "No Collections",
                    "mov-library_movies-template_collection_collectionless_summary_collectionless": "Items not assigned to a collection.",
                    "mov-library_movies-template_collection_collectionless_url_poster": "https://example.com/collectionless.jpg",
                    "mov-library_movies-template_collection_collectionless_tmdb_movie": "603, 604",
                    "mov-library_movies-template_collection_collectionless_tmdb_show": '["1399"]',
                    "mov-library_movies-template_collection_collectionless_imdb_id": "tt1234567, tt7654321",
                    "mov-library_movies-template_collection_collectionless_imdb_list": "ls123456789",
                    "mov-library_movies-template_collection_collectionless_plex_search": '{"all": {"title": "Example"}}',
                    "mov-library_movies-template_collection_collectionless_mdblist_list": "https://mdblist.com/lists/example/list",
                    "mov-library_movies-template_collection_collectionless_trakt_list": "https://trakt.tv/users/example/lists/list",
                    "mov-library_movies-template_collection_collectionless_exclude": "Marvel Cinematic Universe",
                    "mov-library_movies-template_collection_collectionless_exclude_prefix": '["!", "~"]',
                }
            },
        )

    collectionless_entry = next(
        (entry for entry in libraries_section["libraries"]["Movies"]["collection_files"] if entry.get("default") == "collectionless"),
        None,
    )

    assert collectionless_entry is not None
    template_vars = collectionless_entry["template_variables"]
    assert template_vars["collection_mode"] == "hide"
    assert template_vars["name_collectionless"] == "No Collections"
    assert template_vars["summary_collectionless"] == "Items not assigned to a collection."
    assert template_vars["url_poster"] == "https://example.com/collectionless.jpg"
    assert template_vars["tmdb_movie"] == ["603", "604"]
    assert template_vars["tmdb_show"] == ["1399"]
    assert template_vars["imdb_id"] == ["tt1234567", "tt7654321"]
    assert template_vars["imdb_list"] == ["ls123456789"]
    assert template_vars["plex_search"] == {"all": {"title": "Example"}}
    assert template_vars["mdblist_list"] == ["https://mdblist.com/lists/example/list"]
    assert template_vars["exclude"] == ["Marvel Cinematic Universe"]
    assert template_vars["exclude_prefix"] == ["!", "~"]


def test_build_libraries_section_expands_geography_dynamic_child_override_maps(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            show_libraries={"sho-library_shows-library": "Shows"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_country": True,
                    "mov-library_movies-template_collection_country_trakt_list": '["https://trakt.tv/users/example/lists/france"]',
                    "mov-library_movies-template_collection_country_child_name_overrides": '{"France": "French Cinema"}',
                    "mov-library_movies-template_collection_country_child_schedule_overrides": '{"France": "weekly(sunday)"}',
                    "mov-library_movies-template_collection_country_child_file_background_overrides": '{"France": "C:\\\\Posters\\\\france-bg.jpg"}',
                    "mov-library_movies-template_collection_country_child_item_radarr_tag_overrides": '{"France": "country,france"}',
                    "mov-library_movies-collection_continent": True,
                    "mov-library_movies-template_collection_continent_child_url_poster_overrides": '{"Europe": "https://example.com/europe.jpg"}',
                    "mov-library_movies-template_collection_continent_child_minimum_items_overrides": '{"Europe": "5"}',
                    "mov-library_movies-template_collection_continent_child_item_radarr_tag_overrides": '{"Europe": ["continent", "europe"]}',
                }
            },
            show_collections={
                "shows": {
                    "sho-library_shows-collection_country": True,
                    "sho-library_shows-template_collection_country_child_sync_mode_overrides": '{"fr": "append"}',
                    "sho-library_shows-template_collection_country_child_name_overrides": '{"fr": "French TV"}',
                    "sho-library_shows-template_collection_country_child_item_sonarr_tag_overrides": '{"fr": "country,france"}',
                    "sho-library_shows-collection_region": True,
                    "sho-library_shows-template_collection_region_child_sync_mode_overrides": '{"Eastern Asia": "append"}',
                    "sho-library_shows-template_collection_region_child_file_logo_overrides": '{"Eastern Asia": "C:\\\\Logos\\\\asia.png"}',
                    "sho-library_shows-template_collection_region_child_item_sonarr_tag_overrides": '{"Eastern Asia": ["region", "asia"]}',
                }
            },
        )

    movie_entries = libraries_section["libraries"]["Movies"]["collection_files"]
    show_entries = libraries_section["libraries"]["Shows"]["collection_files"]
    movie_country = next(entry for entry in movie_entries if entry.get("default") == "country")
    movie_continent = next(entry for entry in movie_entries if entry.get("default") == "continent")
    show_country = next(entry for entry in show_entries if entry.get("default") == "country")
    show_region = next(entry for entry in show_entries if entry.get("default") == "region")

    assert movie_country["template_variables"]["name_France"] == "French Cinema"
    assert movie_country["template_variables"]["schedule_France"] == "weekly(sunday)"
    assert movie_country["template_variables"]["file_background_France"] == r"C:\Posters\france-bg.jpg"
    assert movie_country["template_variables"]["item_radarr_tag_France"] == ["country", "france"]
    assert movie_continent["template_variables"]["url_poster_Europe"] == "https://example.com/europe.jpg"
    assert movie_continent["template_variables"]["minimum_items_Europe"] == 5
    assert movie_continent["template_variables"]["item_radarr_tag_Europe"] == ["continent", "europe"]
    assert show_country["template_variables"]["sync_mode_fr"] == "append"
    assert show_country["template_variables"]["name_fr"] == "French TV"
    assert show_country["template_variables"]["item_sonarr_tag_fr"] == ["country", "france"]
    assert show_region["template_variables"]["sync_mode_Eastern Asia"] == "append"
    assert show_region["template_variables"]["file_logo_Eastern Asia"] == r"C:\Logos\asia.png"
    assert show_region["template_variables"]["item_sonarr_tag_Eastern Asia"] == ["region", "asia"]


def test_build_libraries_section_expands_language_dynamic_child_override_maps(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            show_libraries={"sho-library_shows-library": "Shows"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_audio_language": True,
                    "mov-library_movies-template_collection_audio_language_include": '["en", "fr"]',
                    "mov-library_movies-template_collection_audio_language_child_use_overrides": '{"en": "false"}',
                    "mov-library_movies-template_collection_audio_language_child_name_overrides": '{"en": "English Audio"}',
                    "mov-library_movies-template_collection_audio_language_child_summary_overrides": '{"en": "Movies with English audio"}',
                    "mov-library_movies-template_collection_audio_language_child_schedule_overrides": '{"fr": "weekly(sunday)"}',
                    "mov-library_movies-template_collection_audio_language_child_sort_by_overrides": '{"fr": "title.asc"}',
                    "mov-library_movies-template_collection_audio_language_child_limit_overrides": '{"fr": "25"}',
                    "mov-library_movies-template_collection_audio_language_child_minimum_items_overrides": '{"fr": "3"}',
                    "mov-library_movies-template_collection_audio_language_child_url_background_overrides": '{"en": "https://example.com/en-bg.jpg"}',
                    "mov-library_movies-template_collection_audio_language_child_file_logo_overrides": '{"fr": "C:\\\\Logos\\\\fr-audio.png"}',
                    "mov-library_movies-template_collection_audio_language_child_visible_home_overrides": '{"en": "true"}',
                    "mov-library_movies-template_collection_audio_language_child_hub_priority_overrides": '{"fr": "4"}',
                    "mov-library_movies-template_collection_audio_language_child_item_radarr_tag_overrides": '{"en": "audio,english"}',
                }
            },
            show_collections={
                "shows": {
                    "sho-library_shows-collection_subtitle_language": True,
                    "sho-library_shows-template_collection_subtitle_language_exclude": "ja",
                    "sho-library_shows-template_collection_subtitle_language_child_name_overrides": '{"fr": "French Subtitles"}',
                    "sho-library_shows-template_collection_subtitle_language_child_file_poster_overrides": '{"fr": "C:\\\\Posters\\\\fr-subtitles.jpg"}',
                    "sho-library_shows-template_collection_subtitle_language_child_visible_library_overrides": '{"fr": "false"}',
                    "sho-library_shows-template_collection_subtitle_language_child_item_sonarr_tag_overrides": '{"fr": ["subtitle", "french"]}',
                }
            },
        )

    movie_entries = libraries_section["libraries"]["Movies"]["collection_files"]
    show_entries = libraries_section["libraries"]["Shows"]["collection_files"]
    audio_language = next(entry for entry in movie_entries if entry.get("default") == "audio_language")
    subtitle_language = next(entry for entry in show_entries if entry.get("default") == "subtitle_language")

    assert audio_language["template_variables"]["include"] == ["en", "fr"]
    assert audio_language["template_variables"]["use_en"] is False
    assert audio_language["template_variables"]["name_en"] == "English Audio"
    assert audio_language["template_variables"]["summary_en"] == "Movies with English audio"
    assert audio_language["template_variables"]["schedule_fr"] == "weekly(sunday)"
    assert audio_language["template_variables"]["sort_by_fr"] == "title.asc"
    assert audio_language["template_variables"]["limit_fr"] == 25
    assert audio_language["template_variables"]["minimum_items_fr"] == 3
    assert audio_language["template_variables"]["url_background_en"] == "https://example.com/en-bg.jpg"
    assert audio_language["template_variables"]["file_logo_fr"] == r"C:\Logos\fr-audio.png"
    assert audio_language["template_variables"]["visible_home_en"] is True
    assert audio_language["template_variables"]["hub_priority_fr"] == "4"
    assert audio_language["template_variables"]["item_radarr_tag_en"] == ["audio", "english"]
    assert subtitle_language["template_variables"]["exclude"] == ["ja"]
    assert subtitle_language["template_variables"]["name_fr"] == "French Subtitles"
    assert subtitle_language["template_variables"]["file_poster_fr"] == r"C:\Posters\fr-subtitles.jpg"
    assert subtitle_language["template_variables"]["visible_library_fr"] is False
    assert subtitle_language["template_variables"]["item_sonarr_tag_fr"] == ["subtitle", "french"]


def test_build_libraries_section_expands_aspect_resolution_dynamic_child_override_maps(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            show_libraries={"sho-library_shows-library": "Shows"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_aspect": True,
                    "mov-library_movies-template_collection_aspect_filter_term": "aspect",
                    "mov-library_movies-template_collection_aspect_use_1.78": False,
                    "mov-library_movies-template_collection_aspect_name_1.78": "Widescreen TV",
                    "mov-library_movies-template_collection_aspect_child_schedule_overrides": '{"2.35": "weekly(sunday)"}',
                    "mov-library_movies-template_collection_aspect_child_sync_mode_overrides": '{"2.35": "append"}',
                    "mov-library_movies-template_collection_aspect_child_minimum_items_overrides": '{"1.33": "3"}',
                    "mov-library_movies-template_collection_aspect_child_url_background_overrides": '{"1.78": "https://example.com/aspect-bg.jpg"}',
                    "mov-library_movies-template_collection_aspect_child_item_radarr_tag_overrides": '{"1.78": "aspect,widescreen"}',
                    "mov-library_movies-collection_resolution": True,
                    "mov-library_movies-template_collection_resolution_include": '["4k", "1080"]',
                    "mov-library_movies-template_collection_resolution_child_name_overrides": '{"4k": "Ultra HD"}',
                    "mov-library_movies-template_collection_resolution_child_order_overrides": '{"4k": "01"}',
                    "mov-library_movies-template_collection_resolution_child_schedule_overrides": '{"1080": "weekly(friday)"}',
                    "mov-library_movies-template_collection_resolution_child_url_poster_overrides": '{"4k": "https://example.com/4k.jpg"}',
                    "mov-library_movies-template_collection_resolution_child_item_radarr_tag_overrides": '{"4k": "resolution,4k"}',
                }
            },
            show_collections={
                "shows": {
                    "sho-library_shows-collection_aspect": True,
                    "sho-library_shows-template_collection_aspect_child_item_sonarr_tag_overrides": '{"2.35": ["aspect", "scope"]}',
                    "sho-library_shows-collection_resolution": True,
                    "sho-library_shows-template_collection_resolution_exclude": "480",
                    "sho-library_shows-template_collection_resolution_child_file_square_art_overrides": '{"1080": "C:\\\\Square\\\\1080.png"}',
                    "sho-library_shows-template_collection_resolution_child_item_sonarr_tag_overrides": '{"1080": ["resolution", "1080p"]}',
                }
            },
        )

    movie_entries = libraries_section["libraries"]["Movies"]["collection_files"]
    show_entries = libraries_section["libraries"]["Shows"]["collection_files"]
    movie_aspect = next(entry for entry in movie_entries if entry.get("default") == "aspect")
    movie_resolution = next(entry for entry in movie_entries if entry.get("default") == "resolution")
    show_aspect = next(entry for entry in show_entries if entry.get("default") == "aspect")
    show_resolution = next(entry for entry in show_entries if entry.get("default") == "resolution")

    assert movie_aspect["template_variables"]["filter_term"] == "aspect"
    assert movie_aspect["template_variables"]["use_1.78"] is False
    assert movie_aspect["template_variables"]["name_1.78"] == "Widescreen TV"
    assert movie_aspect["template_variables"]["schedule_2.35"] == "weekly(sunday)"
    assert movie_aspect["template_variables"]["sync_mode_2.35"] == "append"
    assert movie_aspect["template_variables"]["minimum_items_1.33"] == 3
    assert movie_aspect["template_variables"]["url_background_1.78"] == "https://example.com/aspect-bg.jpg"
    assert movie_aspect["template_variables"]["item_radarr_tag_1.78"] == ["aspect", "widescreen"]
    assert movie_resolution["template_variables"]["include"] == ["4k", "1080"]
    assert movie_resolution["template_variables"]["name_4k"] == "Ultra HD"
    assert movie_resolution["template_variables"]["order_4k"] == "01"
    assert movie_resolution["template_variables"]["schedule_1080"] == "weekly(friday)"
    assert movie_resolution["template_variables"]["url_poster_4k"] == "https://example.com/4k.jpg"
    assert movie_resolution["template_variables"]["item_radarr_tag_4k"] == ["resolution", "4k"]
    assert show_aspect["template_variables"]["item_sonarr_tag_2.35"] == ["aspect", "scope"]
    assert show_resolution["template_variables"]["exclude"] == ["480"]
    assert show_resolution["template_variables"]["file_square_art_1080"] == r"C:\Square\1080.png"
    assert show_resolution["template_variables"]["item_sonarr_tag_1080"] == ["resolution", "1080p"]


def test_build_libraries_section_emits_library_arr_overrides(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            show_libraries={"sho-library_shows-library": "Shows"},
            movie_attributes={
                "movies": {
                    "mov-library_movies-attribute_radarr_url": "http://radarr.local:7878",
                    "mov-library_movies-attribute_radarr_quality_profile": "HD-1080p",
                    "mov-library_movies-attribute_radarr_search": "true",
                    "mov-library_movies-attribute_radarr_add_existing": "false",
                }
            },
            show_attributes={
                "shows": {
                    "sho-library_shows-attribute_sonarr_url": "http://sonarr.local:8989",
                    "sho-library_shows-attribute_sonarr_language_profile": "English",
                    "sho-library_shows-attribute_sonarr_monitor": "future",
                    "sho-library_shows-attribute_sonarr_season_folder": "true",
                }
            },
        )

    movies = libraries_section["libraries"]["Movies"]["radarr"]
    shows = libraries_section["libraries"]["Shows"]["sonarr"]
    assert movies["url"] == "http://radarr.local:7878"
    assert movies["quality_profile"] == "HD-1080p"
    assert movies["search"] is True
    assert movies["add_existing"] is False
    assert shows["url"] == "http://sonarr.local:8989"
    assert shows["language_profile"] == "English"
    assert shows["monitor"] == "future"
    assert shows["season_folder"] is True


def test_build_config_includes_saved_library_metadata_files(app, isolated_config_dir, monkeypatch):
    import json

    from flask import session
    from modules import database, output

    config_name = "pytest_library_metadata_output"
    metadata_value = json.dumps(
        [
            {"type": "file", "location": "C:\\Users\\bullmoose20\\Community-Configs\\bullmoose20\\godzilla.yml"},
            {"type": "folder", "location": "config\\metadata\\movies"},
            {"type": "url", "location": "https://example.com/movies_refresh.yml"},
        ]
    )

    database.save_section_data(
        name=config_name,
        section="libraries",
        validated=True,
        user_entered=True,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-metadata_files": metadata_value,
                "mov-template_variables": {},
                "sho-template_variables": {},
            },
            "validated_at": "2026-05-19T00:00:00Z",
        },
    )

    monkeypatch.setattr(output.helpers, "ensure_json_schema", lambda: None)
    monkeypatch.setattr(
        output.helpers,
        "check_for_update",
        lambda: {
            "kometa_branch": "develop",
            "branch": "develop",
            "local_version": "0.10.3-build2",
            "running_on": "Local-Windows",
        },
    )
    monkeypatch.setattr(output.helpers, "get_plex_summary", lambda: "Plex summary unavailable")
    monkeypatch.setattr(output.helpers, "get_quickstart_settings_summary", lambda: [])
    monkeypatch.setattr(output.helpers, "get_library_summaries", lambda _names: "Library summary unavailable")
    monkeypatch.setattr(output.jsonschema.Draft7Validator, "iter_errors", lambda self, parsed: [])
    monkeypatch.setitem(app.config, "QS_OPTIMIZE_DEFAULTS", False)

    with app.test_request_context("/step/900-kometa"):
        session["config_name"] = config_name
        _validated, _validation_error, _config_data, yaml_content, _validation_errors = output.build_config("single line", config_name=config_name)

    assert "metadata_files:" in yaml_content
    assert "libraries:\n  libraries:" not in yaml_content
    assert "godzilla.yml" in yaml_content
    assert "config\\metadata\\movies" in yaml_content
    assert "movies_refresh.yml" in yaml_content


def test_collapse_collection_data_template_vars_handles_direct_libraries_dict():
    from modules import output

    config_data = {
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "oscars",
                        "template_variables": {
                            "data_starting": "first",
                        },
                    },
                    {
                        "default": "year",
                        "template_variables": {
                            "data_starting": "1880",
                            "data_ending": "current_year",
                        },
                    },
                ]
            }
        }
    }

    collapsed = output._collapse_collection_data_template_vars(config_data)
    entries = collapsed["libraries"]["Movies"]["collection_files"]

    assert entries[0]["template_variables"] == {"data": {"starting": "first"}}
    assert entries[1]["template_variables"] == {"data": {"starting": 1880, "ending": "current_year"}}


def test_collapse_collection_data_template_vars_handles_actor_style_data_blocks():
    from modules import output

    config_data = {
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "actor",
                        "template_variables": {
                            "collection_section": "001",
                            "style": "signature",
                            "data_depth": 1,
                            "data_limit": 15,
                            "sort_by": "audience_rating.desc",
                        },
                    },
                    {
                        "default": "director",
                        "template_variables": {
                            "style": "signature",
                            "data_depth": 1,
                            "data_limit": 15,
                        },
                    },
                ]
            }
        }
    }

    collapsed = output._collapse_collection_data_template_vars(config_data)
    actor_tv = collapsed["libraries"]["Movies"]["collection_files"][0]["template_variables"]
    director_tv = collapsed["libraries"]["Movies"]["collection_files"][1]["template_variables"]

    assert actor_tv == {
        "collection_section": "001",
        "style": "signature",
        "sort_by": "audience_rating.desc",
        "data": {"depth": 1, "limit": 15},
    }
    assert director_tv == {
        "style": "signature",
        "data": {"depth": 1, "limit": 15},
    }


def test_collection_section_blank_normalizes_to_none():
    from modules import output

    assert output._normalize_collection_template_var_value("collection_section", "") is None
    assert output._normalize_collection_template_var_value("collection_section", None) is None


def test_collection_template_variable_sibling_groups_emit_in_stable_sorted_order(app):
    from modules.output_optimize import optimize_template_variables

    config_data = {
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "seasonal",
                        "template_variables": {
                            "schedule_women": "daily",
                            "schedule_black_history": "daily",
                            "schedule_aapi": "daily",
                            "schedule_valentine": "daily",
                            "schedule_years": "daily",
                        },
                    }
                ]
            }
        }
    }

    optimized = optimize_template_variables(config_data, {"Movies": "movie"})
    template_variables = optimized["libraries"]["Movies"]["collection_files"][0]["template_variables"]

    assert list(template_variables) == [
        "schedule_aapi",
        "schedule_black_history",
        "schedule_valentine",
        "schedule_women",
        "schedule_years",
    ]


def test_collapse_collection_data_template_vars_removes_flat_data_keys_from_all_collection_entries():
    from modules import output

    config_data = {
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "oscars",
                        "template_variables": {
                            "data_starting": "first",
                        },
                    },
                    {
                        "default": "actor",
                        "template_variables": {
                            "style": "signature",
                            "data_depth": 1,
                            "data_limit": 15,
                        },
                    },
                    {
                        "default": "year",
                        "template_variables": {
                            "data_starting": "1880",
                            "data_ending": "current_year",
                        },
                    },
                ]
            }
        }
    }

    collapsed = output._collapse_collection_data_template_vars(config_data)
    entries = collapsed["libraries"]["Movies"]["collection_files"]

    for entry in entries:
        template_variables = entry.get("template_variables", {})
        flat_data_keys = [key for key in template_variables.keys() if isinstance(key, str) and key.startswith("data_")]
        assert flat_data_keys == []
        if "data" in template_variables:
            assert isinstance(template_variables["data"], dict)


def test_normalize_collection_template_var_value_handles_dynamic_family_controls():
    from modules import output

    assert output._normalize_collection_template_var_value("append_include", '["US", "CA", "US"]') == ["US", "CA"]
    assert output._normalize_collection_template_var_value("remove_suffix", '["Collection", " Edition ", "Collection"]') == "Collection,Edition"
    assert output._normalize_collection_template_var_value(
        "addons",
        '{"Action": ["Adventure", "Adventure", "Thriller"], "Drama": "Crime, Mystery", "": ["Skip"]}',
    ) == {
        "Action": ["Adventure", "Thriller"],
        "Drama": ["Crime", "Mystery"],
    }
    assert output._normalize_collection_template_var_value(
        "append_addons",
        '{"Top 250": ["IMDb Top 250"]}',
    ) == {"Top 250": ["IMDb Top 250"]}
    assert output._normalize_collection_template_var_value(
        "title_override",
        '{"10": "Star Wars: Skywalker Saga", "535313": "Godzilla (MonsterVerse)"}',
    ) == {"10": "Star Wars: Skywalker Saga", "535313": "Godzilla (MonsterVerse)"}
    assert output._normalize_collection_template_var_value(
        "tmdb_birthday",
        '{"this_month": true, "before": 7, "after": "2"}',
    ) == {"this_month": True, "before": 7, "after": 2}
    assert output._normalize_collection_template_var_value(
        "tmdb_birthday",
        "before=14, after=3",
    ) == {"before": 14, "after": 3}


def test_dynamic_family_template_var_normalization_matches_collection_export_shapes():
    from modules import output

    template_vars = {
        "include": '["US", "CA"]',
        "append_include": '["MX", "CA"]',
        "addons": '{"US": ["Canada", "Mexico"], "CA": "United States"}',
        "append_addons": '{"US": ["Brazil"]}',
        "remove_suffix": '["Collection"]',
        "title_override": '{"10": "Star Wars: Skywalker Saga"}',
    }

    for list_key in ("include", "exclude", "exclude_prefix"):
        if list_key not in template_vars:
            continue
        list_values = output._parse_string_list(template_vars.get(list_key))
        if list_values:
            template_vars[list_key] = list_values
        else:
            template_vars.pop(list_key, None)

    for template_key in list(template_vars.keys()):
        normalized_value = output._normalize_collection_template_var_value(template_key, template_vars.get(template_key))
        if normalized_value is None:
            template_vars.pop(template_key, None)
        else:
            template_vars[template_key] = normalized_value

    assert template_vars == {
        "include": ["US", "CA"],
        "append_include": ["MX", "CA"],
        "addons": {
            "US": ["Canada", "Mexico"],
            "CA": ["United States"],
        },
        "append_addons": {
            "US": ["Brazil"],
        },
        "remove_suffix": "Collection",
        "title_override": {
            "10": "Star Wars: Skywalker Saga",
        },
    }


def test_build_config_prunes_default_horizontal_ratings_offsets(app, monkeypatch):
    from flask import session
    from modules import output

    ratings_payload = {
        "validated": True,
        "libraries": {
            "mov-library_movies-library": "Movies",
            "mov-library_movies-collection_collectionless": True,
            "mov-library_movies-movie-overlay_ratings": True,
            "mov-library_movies-movie-template_overlay_ratings[rating_alignment]": "horizontal",
            "mov-library_movies-movie-template_overlay_ratings[horizontal_position]": "left",
            "mov-library_movies-movie-template_overlay_ratings[vertical_position]": "center",
            "mov-library_movies-movie-template_overlay_ratings[back_height]": 80,
            "mov-library_movies-movie-template_overlay_ratings[back_width]": 270,
            "mov-library_movies-movie-template_overlay_ratings[back_padding]": 15,
            "mov-library_movies-movie-template_overlay_ratings[rating1]": "user",
            "mov-library_movies-movie-template_overlay_ratings[rating1_image]": "rt_tomato",
            "mov-library_movies-movie-template_overlay_ratings[rating1_horizontal_offset]": 30,
            "mov-library_movies-movie-template_overlay_ratings[rating1_vertical_offset]": -125,
            "mov-library_movies-movie-template_overlay_ratings[rating2]": "critic",
            "mov-library_movies-movie-template_overlay_ratings[rating2_image]": "imdb",
            "mov-library_movies-movie-template_overlay_ratings[rating2_horizontal_offset]": 345,
            "mov-library_movies-movie-template_overlay_ratings[rating2_vertical_offset]": 0,
            "mov-library_movies-movie-template_overlay_ratings[rating3]": "audience",
            "mov-library_movies-movie-template_overlay_ratings[rating3_image]": "tmdb",
            "mov-library_movies-movie-template_overlay_ratings[rating3_horizontal_offset]": 660,
            "mov-library_movies-movie-template_overlay_ratings[rating3_vertical_offset]": 125,
        },
    }

    monkeypatch.setattr(output.persistence, "retrieve_settings", lambda section: ratings_payload if section == "025-libraries" else {"validated": False})
    monkeypatch.setattr(output.helpers, "ensure_json_schema", lambda: None)
    monkeypatch.setattr(
        output.helpers,
        "check_for_update",
        lambda: {
            "kometa_branch": "develop",
            "branch": "develop",
            "local_version": "0.10.3-build2",
            "running_on": "Local-Windows",
        },
    )
    monkeypatch.setattr(output.helpers, "get_plex_summary", lambda: "Plex summary unavailable")
    monkeypatch.setattr(output.helpers, "get_quickstart_settings_summary", lambda: [])
    monkeypatch.setattr(output.helpers, "get_library_summaries", lambda _names: "Library summary unavailable")
    monkeypatch.setattr(output.jsonschema.Draft7Validator, "iter_errors", lambda self, parsed: [])
    monkeypatch.setitem(app.config, "QS_OPTIMIZE_DEFAULTS", True)

    with app.test_request_context("/step/900-kometa"):
        session["config_name"] = "pytest_ratings_optimized"
        _validated, _validation_error, config_data, yaml_content, _validation_errors = output.build_config(
            "single line",
            config_name="pytest_ratings_optimized",
        )

    overlays = config_data["libraries"]["Movies"]["overlay_files"]
    ratings_entry = next((entry for entry in overlays if entry.get("default") == "ratings"), None)
    assert ratings_entry is not None
    tv = ratings_entry.get("template_variables", {})
    assert "rating1_horizontal_offset" not in tv
    assert "rating2_horizontal_offset" not in tv
    assert "rating3_horizontal_offset" not in tv
    assert tv.get("rating1_vertical_offset") == -125
    assert "rating2_vertical_offset" not in tv
    assert tv.get("rating3_vertical_offset") == 125


def test_step_post_from_libraries_persists_metadata_files(client, isolated_config_dir, monkeypatch, qs_module):
    import json
    from pathlib import Path

    from modules import database

    config_name = "pytest_step_save_metadata_files"
    metadata_file = isolated_config_dir.parent / "metadata_source.yml"
    metadata_file.write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")
    metadata_value = json.dumps(
        [
            {"type": "file", "location": str(metadata_file), "validated": True},
            {"type": "url", "location": "https://example.com/movies_refresh.yml", "validated": True},
        ]
    )

    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))
    monkeypatch.setattr(qs_module.validations, "validate_metadata_file_payload", lambda _payload: (True, ""))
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

    resp = client.post(
        "/step/900-kometa",
        data={
            "configSelector": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-metadata_files": metadata_value,
        },
        headers={"Referer": "http://localhost/step/025-libraries"},
    )

    assert resp.status_code == 200

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    assert stored["libraries"]["mov-library_movies-library"] == "Movies"
    saved_entries = json.loads(stored["libraries"]["mov-library_movies-metadata_files"])
    assert saved_entries[0]["type"] == "file"
    assert saved_entries[0]["location"].startswith(f"config/{config_name}/metadata_files/mov-library_movies/")
    assert saved_entries[0]["validated"] is True
    assert saved_entries[1] == {"type": "url", "location": "https://example.com/movies_refresh.yml", "validated": True}
    managed_file = isolated_config_dir.parent / Path(saved_entries[0]["location"])
    assert managed_file.exists()
    assert managed_file.read_text(encoding="utf-8") == metadata_file.read_text(encoding="utf-8")


def test_step_post_from_libraries_persists_collection_files(client, isolated_config_dir, monkeypatch, qs_module):
    import json
    from pathlib import Path

    from modules import database

    config_name = "pytest_step_save_collection_files"
    collection_file = isolated_config_dir.parent / "collection_source.yml"
    collection_file.write_text("collections:\n  test:\n    plex_search:\n      any:\n        title: Example\n", encoding="utf-8")
    collection_value = json.dumps(
        [
            {"type": "file", "location": str(collection_file), "validated": True},
            {"type": "url", "location": "https://example.com/movies_refresh.yml", "validated": True},
        ]
    )

    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))
    monkeypatch.setattr(qs_module.validations, "validate_collection_file_payload", lambda _payload: (True, "", {}))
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

    resp = client.post(
        "/step/900-kometa",
        data={
            "configSelector": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-collection_files": collection_value,
        },
        headers={"Referer": "http://localhost/step/025-libraries"},
    )

    assert resp.status_code == 200

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    assert stored["libraries"]["mov-library_movies-library"] == "Movies"
    saved_entries = json.loads(stored["libraries"]["mov-library_movies-collection_files"])
    assert saved_entries[0]["type"] == "file"
    assert saved_entries[0]["location"].startswith(f"config/{config_name}/collection_files/mov-library_movies/")
    assert saved_entries[0]["validated"] is True
    assert saved_entries[1] == {"type": "url", "location": "https://example.com/movies_refresh.yml", "validated": True}
    managed_file = isolated_config_dir.parent / Path(saved_entries[0]["location"])
    assert managed_file.exists()
    assert managed_file.read_text(encoding="utf-8") == collection_file.read_text(encoding="utf-8")


def test_step_post_from_libraries_persists_library_arr_overrides(client, isolated_config_dir, monkeypatch, qs_module):
    from modules import database

    config_name = "pytest_step_save_library_arr_overrides"

    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))
    monkeypatch.setattr(
        qs_module.validations,
        "validate_radarr_payload",
        lambda _payload: ({"valid": True, "root_folders": [{"path": "/movies"}], "quality_profiles": [{"name": "HD-1080p"}]}, 200),
    )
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
    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "110-radarr":
            return {"radarr": {"url": "http://global-radarr:7878", "token": "global-token"}}
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.post(
        "/step/900-kometa",
        data={
            "configSelector": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-attribute_assets_for_all": "true",
            "mov-library_movies-attribute_radarr_root_folder_path": "/movies",
            "mov-library_movies-attribute_radarr_quality_profile": "HD-1080p",
            "mov-library_movies-attribute_radarr_search": "true",
            "mov-library_movies-attribute_radarr_add_existing": "false",
        },
        headers={"Referer": "http://localhost/step/025-libraries"},
    )

    assert resp.status_code == 200

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    assert stored["libraries"]["mov-library_movies-attribute_radarr_root_folder_path"] == "/movies"
    assert stored["libraries"]["mov-library_movies-attribute_radarr_quality_profile"] == "HD-1080p"
    assert stored["libraries"]["mov-library_movies-attribute_radarr_search"] is True
    assert stored["libraries"]["mov-library_movies-attribute_radarr_add_existing"] is False


def test_step_post_from_libraries_accepts_literal_none_arr_url_override(client, isolated_config_dir, monkeypatch, qs_module):
    config_name = "pytest_step_save_library_arr_none_url"

    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))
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

    resp = client.post(
        "/step/900-kometa",
        data={
            "configSelector": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-attribute_radarr_url": "None",
        },
        headers={"Referer": "http://localhost/step/025-libraries"},
    )

    assert resp.status_code == 200
    assert b"Invalid values:" not in resp.data


def test_step_post_from_libraries_rejects_invalid_metadata_files(client, isolated_config_dir, monkeypatch, qs_module):
    from modules import database

    class _Resp:
        status_code = 404
        reason = "Not Found"
        text = ""

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))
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

    config_name = "pytest_invalid_step_metadata_files"
    resp = client.post(
        "/step/900-kometa",
        data={
            "configSelector": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-metadata_files": '[{"type":"url","location":"https://example.com/missing.yml"}]',
        },
        headers={"Referer": "http://localhost/step/025-libraries"},
    )

    assert resp.status_code == 200
    assert b"Invalid values:" in resp.data

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert stored is None
    assert validated is False
    assert user_entered is False


def test_validate_library_service_overrides_endpoint_returns_options(client, monkeypatch, qs_module):
    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "110-radarr":
            return {"radarr": {"url": "http://global-radarr:7878", "token": "global-token"}}
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)
    monkeypatch.setattr(
        qs_module.validations,
        "validate_radarr_payload",
        lambda _payload: (
            {
                "valid": True,
                "root_folders": [{"path": "/movies"}],
                "quality_profiles": [{"name": "HD-1080p"}],
            },
            200,
        ),
    )

    resp = client.post(
        "/validate_library_service_overrides/mov-library_movies",
        json={
            "mov-library_movies-library": "Movies",
            "mov-library_movies-attribute_radarr_root_folder_path": "/movies",
            "mov-library_movies-attribute_radarr_quality_profile": "HD-1080p",
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is True
    assert payload["root_folders"][0]["path"] == "/movies"
    assert payload["quality_profiles"][0]["name"] == "HD-1080p"


def test_validate_library_service_overrides_endpoint_rejects_unknown_profile(client, monkeypatch, qs_module):
    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "120-sonarr":
            return {"sonarr": {"url": "http://global-sonarr:8989", "token": "global-token"}}
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)
    monkeypatch.setattr(
        qs_module.validations,
        "validate_sonarr_payload",
        lambda _payload: (
            {
                "valid": True,
                "root_folders": [{"path": "/shows"}],
                "quality_profiles": [{"name": "HD-TV"}],
                "language_profiles": [{"name": "English"}],
            },
            200,
        ),
    )

    resp = client.post(
        "/validate_library_service_overrides/sho-library_shows",
        json={
            "sho-library_shows-library": "Shows",
            "sho-library_shows-attribute_sonarr_quality_profile": "4K-UHD",
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert any("unknown quality profile" in error for error in payload["errors"])


def test_validate_all_services_flags_invalid_library_arr_overrides(client, monkeypatch, qs_module):
    import copy

    settings_map = {
        "010-plex": {"validated": True, "plex": {}},
        "025-libraries": {
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-attribute_assets_for_all": "true",
                "mov-library_movies-attribute_radarr_url": "http://alt-radarr:7878",
                "mov-library_movies-attribute_radarr_token": "alt-token",
                "mov-library_movies-attribute_radarr_root_folder_path": "/bad-root",
            }
        },
    }

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", lambda target: copy.deepcopy(settings_map.get(target, {})))
    monkeypatch.setattr(
        qs_module.validations,
        "validate_radarr_payload",
        lambda _payload: (
            {
                "valid": True,
                "root_folders": [{"path": "/movies"}],
                "quality_profiles": [{"name": "HD-1080p"}],
            },
            200,
        ),
    )

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_bulk_invalid_arr"

    resp = client.post("/validate_all_services")
    assert resp.status_code == 200
    payload = resp.get_json()
    libraries_result = payload["results"]["025-libraries"]
    assert libraries_result["status"] == "failed"
    assert libraries_result["reason"] == "invalid_arr_overrides"
    assert any("/bad-root" in detail for detail in libraries_result["details"])
    assert payload["progress"]["phase"] == "complete"
    assert payload["progress"]["completed"] == payload["progress"]["total"]
    assert payload["progress"]["results"]["025-libraries"]["reason"] == "invalid_arr_overrides"

    status = client.get(f"/validate_all_services/status?run_id={payload['run_id']}")
    assert status.status_code == 200
    status_payload = status.get_json()
    assert status_payload["progress"]["run_id"] == payload["run_id"]
    assert status_payload["progress"]["phase"] == "complete"


def test_validate_all_services_flags_invalid_external_kometa_paths(client, monkeypatch, qs_module, tmp_path):
    import copy
    from modules import database

    config_name = "pytest_bulk_invalid_external_kometa"
    missing_external = tmp_path / "missing-external-kometa-config"

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={
            "kometa": {
                "install_mode": "external",
                "external_config_root": str(missing_external),
            }
        },
    )

    settings_map = {
        "010-plex": {"validated": True, "plex": {}},
        "025-libraries": {
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-attribute_assets_for_all": "true",
            }
        },
    }

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", lambda target: copy.deepcopy(settings_map.get(target, {})))

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post("/validate_all_services")
    assert resp.status_code == 200
    payload = resp.get_json()
    start_result = payload["results"]["001-start"]
    assert start_result["status"] == "failed"
    assert start_result["reason"] == "invalid_paths"
    assert any(str(missing_external) in detail for detail in start_result["details"])
    assert payload["progress"]["phase"] == "complete"
    assert payload["progress"]["results"]["001-start"]["reason"] == "invalid_paths"


def test_step_post_from_libraries_rejects_invalid_collection_files(client, isolated_config_dir, monkeypatch, qs_module):
    from modules import database

    class _Resp:
        status_code = 404
        reason = "Not Found"
        text = ""

    monkeypatch.setattr(qs_module.validations.requests, "get", lambda *_args, **_kwargs: _Resp())
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (True, None, {}, "test: true\n", []))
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

    config_name = "pytest_invalid_step_collection_files"
    resp = client.post(
        "/step/900-kometa",
        data={
            "configSelector": config_name,
            "mov-library_movies-library": "Movies",
            "mov-library_movies-collection_files": '[{"type":"url","location":"https://example.com/missing.yml"}]',
        },
        headers={"Referer": "http://localhost/step/025-libraries"},
    )

    assert resp.status_code == 200
    assert b"Invalid values:" in resp.data

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert stored is None
    assert validated is False
    assert user_entered is False


def test_helpers_extract_library_name_supports_metadata_files():
    from modules import helpers

    assert helpers.extract_library_name("mov-library_movies-metadata_files") == "movies"
    assert helpers.extract_library_name("sho-library_tv_shows-metadata_files") == "tv_shows"


def test_migrate_library_keys_to_plex_ids_migrates_overlay_levels_and_preserves_legacy_values(monkeypatch):
    from modules import persistence

    stored = {
        "libraries": {
            "mov-library_blockbusta-library": "Blockbusta",
            "mov-library_blockbusta-movie-overlay_mediastinger": True,
            "mov-library_96-movie-overlay_mediastinger": False,
            "sho-library_tvshows-show-overlay_status": True,
            "sho-library_tvshows-season-overlay_status": True,
            "sho-library_tvshows-episode-overlay_status": True,
        }
    }
    saved = {}

    monkeypatch.setattr(persistence.database, "retrieve_section_data", lambda *_args: (True, False, stored))
    monkeypatch.setattr(persistence.database, "save_section_data", lambda **kwargs: saved.update(kwargs))

    count = persistence.migrate_library_keys_to_plex_ids(
        "config",
        [{"id": 96, "name": "Blockbusta"}, {"id": 12, "name": "TV Shows"}],
    )

    migrated = saved["data"]["libraries"]
    assert count == 5
    assert migrated["mov-library_96-library"] == "Blockbusta"
    assert migrated["mov-library_96-movie-overlay_mediastinger"] is True
    assert migrated["sho-library_12-show-overlay_status"] is True
    assert migrated["sho-library_12-season-overlay_status"] is True
    assert migrated["sho-library_12-episode-overlay_status"] is True
    assert not any("blockbusta" in key or "tvshows" in key for key in migrated)


def test_update_quickstart_settings_supports_independent_imagemaid_log_retention(client, qs_module, isolated_config_dir, monkeypatch):
    from modules import helpers

    writes = {}
    original_kometa_keep = qs_module.app.config.get("QS_KOMETA_LOG_KEEP", 0)
    original_imagemaid_keep = qs_module.app.config.get("QS_IMAGEMAID_LOG_KEEP", 0)

    def fake_update_env_variable(key, value):
        writes[key] = value

    monkeypatch.setattr(helpers, "update_env_variable", fake_update_env_variable)
    try:
        resp = client.post(
            "/update-quickstart-settings",
            json={"kometa_log_keep": 7, "imagemaid_log_keep": 3},
        )
        assert resp.status_code == 200
        payload = resp.get_json()
        assert payload["success"] is True
        assert payload["kometa_log_keep"] == 7
        assert payload["imagemaid_log_keep"] == 3
        assert qs_module.app.config["QS_KOMETA_LOG_KEEP"] == 7
        assert qs_module.app.config["QS_IMAGEMAID_LOG_KEEP"] == 3
        assert writes["QS_KOMETA_LOG_KEEP"] == "7"
        assert writes["QS_IMAGEMAID_LOG_KEEP"] == "3"
    finally:
        qs_module.app.config["QS_KOMETA_LOG_KEEP"] = original_kometa_keep
        qs_module.app.config["QS_IMAGEMAID_LOG_KEEP"] = original_imagemaid_keep


def test_kometa_page_defaults_header_style_to_single_line(client, isolated_config_dir, monkeypatch, qs_module):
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
            "config_valid": True,
        },
    )
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_, **__: (True, None, {}, "test: true\n", []))

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200
    assert b'name="header_style" value="single line"' in resp.data


def test_kometa_page_restores_header_style_from_kometa_section(client, isolated_config_dir, monkeypatch, qs_module):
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
            "config_valid": True,
        },
    )
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_, **__: (True, None, {}, "test: true\n", []))

    original_retrieve_settings = qs_module.persistence.retrieve_settings

    def fake_retrieve_settings(target):
        if target == "900-kometa":
            return {"kometa": {"header_style": "standard"}}
        return original_retrieve_settings(target)

    monkeypatch.setattr(qs_module.persistence, "retrieve_settings", fake_retrieve_settings)

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200
    assert b'name="header_style" value="standard"' in resp.data


def test_validate_plex_invalid_url(client):
    resp = client.post("/validate_plex", json={"plex_url": "not-a-url", "plex_token": "x"})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "Plex URL" in payload["error"]


def test_validate_plex_bad_token(client, monkeypatch, qs_module):
    def fake_validate(_data):
        return qs_module.jsonify({"valid": False, "error": "Invalid Plex URL or Token: bad token"})

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", fake_validate)

    resp = client.post("/validate_plex", json={"plex_url": "http://localhost:32400", "plex_token": "bad"})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["valid"] is False
    assert "bad token" in payload["error"]


def test_validate_plex_persists_telemetry_for_current_config(client, monkeypatch, qs_module):
    calls = {"save_settings": 0, "save_section": 0, "update_libraries": 0}
    captured = {}

    def fake_validate(_data):
        return qs_module.jsonify(
            {
                "validated": True,
                "db_cache": 2048,
                "user_list": ["User One"],
                "music_libraries": [],
                "movie_libraries": [{"id": 1, "name": "Movies"}],
                "show_libraries": [{"id": 2, "name": "Shows"}],
                "has_plex_pass": True,
            }
        )

    telemetry = {
        "plex_pass": False,
        "server_name": "Test Plex",
        "db_cache": "2048 MB",
        "maintenance_window": "02:00 – 05:00",
        "platform": "Windows",
    }

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", fake_validate)
    monkeypatch.setattr(qs_module.helpers, "get_plex_metadata", lambda **_kwargs: telemetry)

    def fake_save_settings(section_name, payload):
        calls["save_settings"] += 1
        captured["save_settings"] = {"section_name": section_name, "payload": payload}

    def fake_save_section_data(**kwargs):
        calls["save_section"] += 1
        captured["save_section"] = kwargs

    monkeypatch.setattr(qs_module.persistence, "save_settings", fake_save_settings)
    monkeypatch.setattr(qs_module.database, "save_section_data", fake_save_section_data)

    def fake_update_stored_plex_libraries(section_name, movie_libraries, show_libraries, music_libraries, user_list):
        calls["update_libraries"] += 1
        captured["update_libraries"] = {
            "section_name": section_name,
            "movie_libraries": movie_libraries,
            "show_libraries": show_libraries,
            "music_libraries": music_libraries,
            "user_list": user_list,
        }

    monkeypatch.setattr(qs_module.persistence, "update_stored_plex_libraries", fake_update_stored_plex_libraries)

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_validate_plex"

    resp = client.post("/validate_plex", json={"plex_url": "http://localhost:32400", "plex_token": "token"})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["validated"] is True
    assert payload["db_cache"] == 2048
    assert payload["plex_pass"] is True
    assert payload["maintenance_window"] == "02:00 – 05:00"
    assert calls == {"save_settings": 1, "save_section": 1, "update_libraries": 1}
    assert captured["save_settings"]["section_name"] == "plex_telemetry"
    assert captured["save_settings"]["payload"]["plex_pass"] is True
    assert captured["save_section"]["data"]["plex_telemetry"]["plex_pass"] is True
    assert captured["update_libraries"] == {
        "section_name": "010-plex",
        "movie_libraries": [{"id": 1, "name": "Movies"}],
        "show_libraries": [{"id": 2, "name": "Shows"}],
        "music_libraries": [],
        "user_list": ["User One"],
    }


def test_plex_page_normalizes_formatted_db_cache_on_load(client, isolated_config_dir):
    from modules import database

    config_name = "pytest_plex_formatted_db_cache"
    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    database.save_section_data(
        name=config_name,
        section="plex",
        validated=True,
        user_entered=True,
        data={
            "validated": True,
            "plex": {
                "url": "http://plex.local:32400",
                "token": "token",
                "db_cache": "2048 MB",
                "timeout": 60,
            },
        },
    )

    resp = client.get("/step/010-plex")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    match = re.search(r'id="plex_db_cache"[^>]+value="([^"]*)"', html)
    assert match is not None
    assert match.group(1) == "2048"


@pytest.mark.parametrize(
    ("movie_ids", "show_ids"),
    [("", ""), ("", "2"), ("1", ""), ("1", "2")],
    ids=["both-missing", "movies-missing", "shows-missing", "both-present"],
)
def test_libraries_picker_falls_back_to_plex_telemetry_when_tmp_library_ids_missing(client, isolated_config_dir, monkeypatch, qs_module, movie_ids, show_ids):
    from modules import database

    config_name = "pytest_telemetry_library_picker"
    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    database.save_section_data(
        name=config_name,
        section="plex",
        validated=True,
        user_entered=True,
        data={
            "validated": True,
            "plex": {
                "url": "http://localhost:32400",
                "token": "token",
                "tmp_movie_libraries": movie_ids,
                "tmp_show_libraries": show_ids,
                "tmp_music_libraries": "",
                "tmp_library_names": '{"1": "Movies", "2": "TV Shows"}',
            },
        },
    )
    database.save_section_data(
        name=config_name,
        section="plex_telemetry",
        validated=True,
        user_entered=False,
        data={
            "plex_telemetry": {
                "plex_pass": True,
                "server_name": "Test Plex",
                "version": "1.0",
                "platform": "Linux",
                "update_channel": "Public update channel",
                "libraries": {
                    "1": {
                        "name": "Movies",
                        "type": "movie",
                        "scanner": "Plex Movie",
                        "agent": "tv.plex.agents.movie",
                        "ratings_source": "Rotten Tomatoes",
                        "movie_count": 10,
                    },
                    "2": {
                        "name": "TV Shows",
                        "type": "show",
                        "scanner": "Plex TV Series",
                        "agent": "tv.plex.agents.series",
                        "ratings_source": "N/A",
                        "show_count": 3,
                        "episode_count": 12,
                    },
                },
            }
        },
    )
    monkeypatch.setattr(qs_module.helpers, "load_quickstart_config", lambda _filename: [])
    monkeypatch.setattr(qs_module.helpers, "load_quickstart_overlay_config", lambda: [])

    resp = client.get("/step/025-libraries")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert html.count('value="mov-library_1"') == 1
    assert "[Movies]" in html
    assert html.count('value="sho-library_2"') == 1
    assert "[TV Shows]" in html


def test_validate_plex_fetches_sections_once(app, monkeypatch, qs_module):
    qs_module.helpers.clear_plex_discovery_cache()
    calls = {"sections": 0}

    class FakeSetting:
        value = 2048

    class FakeSettings:
        def get(self, _name):
            return FakeSetting()

    class FakeUser:
        title = "User One"

    class FakeAccount:
        subscriptionActive = True

        def users(self):
            return [FakeUser()]

    class FakeSection:
        def __init__(self, title, section_type, key=1):
            self.title = title
            self.type = section_type
            self.key = key

    class FakeLibrary:
        def sections(self):
            calls["sections"] += 1
            return [
                FakeSection("Movies", "movie", key=1),
                FakeSection("Shows", "show", key=2),
                FakeSection("Music", "artist", key=3),
            ]

    class FakePlex:
        settings = FakeSettings()
        library = FakeLibrary()

        def __init__(self, *_args, **_kwargs):
            pass

        def myPlexAccount(self):
            return FakeAccount()

    # PlexServer is imported into modules.validations_services (extracted from
    # modules.validations in the Sprint 4 refactor).  Patch it there so the
    # validate_plex_server function actually sees FakePlex.
    from modules import validations_services

    monkeypatch.setattr(validations_services, "PlexServer", FakePlex)

    with app.app_context():
        resp = qs_module.validations.validate_plex_server({"plex_url": "http://localhost:32400", "plex_token": "token"})

    payload = resp.get_json()
    assert payload["validated"] is True
    assert payload["movie_libraries"] == [{"id": 1, "name": "Movies"}]
    assert payload["show_libraries"] == [{"id": 2, "name": "Shows"}]
    assert payload["music_libraries"] == [{"id": 3, "name": "Music"}]
    assert calls["sections"] == 1


def test_refresh_plex_libraries_reuses_short_lived_cache(client, monkeypatch, qs_module):
    qs_module.helpers.clear_plex_discovery_cache()
    calls = {"validate": 0, "metadata": 0, "update": 0, "save": 0}

    monkeypatch.setattr(qs_module.persistence, "get_stored_plex_credentials", lambda _name: ("http://localhost:32400", "token"))
    monkeypatch.setattr(qs_module.persistence, "get_dummy_data", lambda _name: {"url": "http://placeholder", "token": "placeholder"})

    def fake_validate(_data):
        calls["validate"] += 1
        return qs_module.jsonify(
            {
                "validated": True,
                "db_cache": 2048,
                "user_list": ["User One"],
                "music_libraries": [],
                "movie_libraries": ["Movies"],
                "show_libraries": ["Shows"],
                "has_plex_pass": True,
            }
        )

    def fake_metadata(**_kwargs):
        calls["metadata"] += 1
        return {
            "plex_pass": True,
            "server_name": "Test Plex",
            "version": "1.0",
            "platform": "Linux",
            "update_channel": "Public update channel",
            "libraries": {"Movies": {"type": "movie", "movie_count": 10}},
        }

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", fake_validate)
    monkeypatch.setattr(qs_module.helpers, "get_plex_metadata", fake_metadata)
    monkeypatch.setattr(qs_module.persistence, "update_stored_plex_libraries", lambda *_args, **_kwargs: calls.__setitem__("update", calls["update"] + 1))
    monkeypatch.setattr(qs_module.persistence, "save_settings", lambda *_args, **_kwargs: calls.__setitem__("save", calls["save"] + 1))

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_plex_cache"

    first = client.post("/refresh_plex_libraries")
    second = client.post("/refresh_plex_libraries")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.get_json() == second.get_json()
    assert calls == {"validate": 1, "metadata": 1, "update": 2, "save": 2}


def test_refresh_plex_libraries_cached_payload_uses_validation_plex_pass(client, monkeypatch, qs_module):
    cached_refresh = {
        "validated": True,
        "has_plex_pass": True,
        "plex_pass": False,
        "server_name": "Test Plex",
        "movie_libraries": [{"id": 1, "name": "Movies"}],
        "show_libraries": [],
        "music_libraries": [],
        "user_list": ["User One"],
        "libraries": {"1": {"name": "Movies", "type": "movie"}},
    }
    saved = {}

    monkeypatch.setattr(qs_module.persistence, "get_stored_plex_credentials", lambda _name: ("http://localhost:32400", "token"))
    monkeypatch.setattr(qs_module.persistence, "get_dummy_data", lambda _name: {"url": "http://placeholder", "token": "placeholder"})
    monkeypatch.setattr(qs_module.helpers, "get_cached_plex_refresh", lambda *_args, **_kwargs: cached_refresh)
    monkeypatch.setattr(qs_module.persistence, "migrate_library_keys_to_plex_ids", lambda *_args, **_kwargs: 0)
    monkeypatch.setattr(qs_module.persistence, "update_stored_plex_libraries", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(qs_module.persistence, "save_settings", lambda section_name, payload: saved.update({"section_name": section_name, "payload": payload}))
    monkeypatch.setattr(qs_module.database, "save_section_data", lambda **kwargs: saved.update({"section": kwargs}))

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_plex_cached_pass"

    resp = client.post("/refresh_plex_libraries")

    assert resp.status_code == 200
    assert resp.get_json()["plex_pass"] is True
    assert saved["section_name"] == "plex_telemetry"
    assert saved["payload"]["plex_pass"] is True
    assert saved["section"]["data"]["plex_telemetry"]["plex_pass"] is True


def test_yaml_generation_sets_session_and_redacts(client, isolated_config_dir, monkeypatch, qs_module):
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

    def fake_build_config(*_args, **_kwargs):
        return True, None, {"plex": {"token": "secret"}}, "plex:\n  token: secret\n", []

    monkeypatch.setattr(qs_module.output, "build_config", fake_build_config)

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_yaml"

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200

    with client.session_transaction() as sess:
        assert sess.get("yaml_content") == "plex:\n  token: secret\n"

    redacted = client.get("/download_redacted")
    assert redacted.status_code == 200
    assert b"(redacted)" in redacted.data
    assert b"secret" not in redacted.data


def test_download_redacted_bundles_managed_overlay_folder(client, isolated_config_dir):
    import io
    import zipfile

    config_name = "pytest_redacted_bundle"
    managed_dir = isolated_config_dir / config_name / "overlay_files" / "mov-library_movies" / "seasonal"
    managed_dir.mkdir(parents=True, exist_ok=True)
    managed_file = managed_dir / "awards.yml"
    managed_file.write_text(
        "overlays:\n  test:\n    template:\n      - name: ribbon\nurl: http://internal.example\ntoken: secret-value\n",
        encoding="utf-8",
    )

    with client.session_transaction() as sess:
        sess["config_name"] = config_name
        sess["yaml_content"] = "libraries:\n" "  Movies:\n" "    overlay_files:\n" f"      - folder: {config_name}/overlay_files/mov-library_movies/seasonal\n"

    resp = client.get("/download_redacted")
    assert resp.status_code == 200
    assert resp.mimetype == "application/zip"

    with zipfile.ZipFile(io.BytesIO(resp.data)) as archive:
        names = set(archive.namelist())
        assert "config_redacted.yml" in names
        bundled_name = f"{config_name}/overlay_files/mov-library_movies/seasonal/awards.yml"
        assert bundled_name in names
        bundled_text = archive.read(bundled_name).decode("utf-8")
        assert "(redacted)" in bundled_text
        assert "secret-value" not in bundled_text
        assert "internal.example" not in bundled_text


def test_download_redacted_bundles_managed_overlay_source_image(client, isolated_config_dir):
    import io
    import zipfile

    from PIL import Image

    config_name = "pytest_overlay_image_bundle"
    managed_dir = isolated_config_dir / config_name / "overlay_images" / "mov-library_movies" / "overlay_resolution"
    managed_dir.mkdir(parents=True, exist_ok=True)
    managed_file = managed_dir / "file_4k.png"
    Image.new("RGB", (2, 2), (0, 255, 0)).save(managed_file)

    with client.session_transaction() as sess:
        sess["config_name"] = config_name
        sess["yaml_content"] = (
            "libraries:\n"
            "  Movies:\n"
            "    overlay_files:\n"
            "      - default: resolution\n"
            "        template_variables:\n"
            f"          file_4k: config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/file_4k.png\n"
        )

    resp = client.get("/download_redacted")
    assert resp.status_code == 200
    assert resp.mimetype == "application/zip"

    with zipfile.ZipFile(io.BytesIO(resp.data)) as archive:
        names = set(archive.namelist())
        assert "config_redacted.yml" in names
        bundled_name = f"{config_name}/overlay_images/mov-library_movies/overlay_resolution/file_4k.png"
        assert bundled_name in names
        bundled_bytes = archive.read(bundled_name)
        assert bundled_bytes == managed_file.read_bytes()
        bundled_yaml = archive.read("config_redacted.yml").decode("utf-8")
        assert f"file_4k: config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/file_4k.png" in bundled_yaml


def test_upload_fonts_store_in_active_config_directory(client, isolated_config_dir):
    import io

    config_name = "pytest_font_upload"
    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/upload-fonts",
        data={"fonts": (io.BytesIO(b"font-bytes"), "Poster.ttf")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "success"
    assert "Poster.ttf" in payload["fonts"]
    assert (isolated_config_dir / config_name / "fonts" / "Poster.ttf").exists()
    assert not (isolated_config_dir / "fonts" / "Poster.ttf").exists()


def test_download_bundle_adopts_legacy_fonts_into_active_config(client, isolated_config_dir):
    import io
    import zipfile

    config_name = "pytest_font_migration"
    legacy_font_dir = isolated_config_dir / "fonts"
    legacy_font_dir.mkdir(parents=True, exist_ok=True)
    (legacy_font_dir / "Poster.ttf").write_bytes(b"legacy-font")

    with client.session_transaction() as sess:
        sess["config_name"] = config_name
        sess["yaml_content"] = "settings:\n  cache: true\n"

    resp = client.get("/download")
    assert resp.status_code == 200
    assert resp.mimetype == "application/zip"

    with zipfile.ZipFile(io.BytesIO(resp.data)) as archive:
        names = set(archive.namelist())
        assert f"{config_name}/fonts/Poster.ttf" in names

    migrated_font = isolated_config_dir / config_name / "fonts" / "Poster.ttf"
    assert migrated_font.exists()
    assert migrated_font.read_bytes() == b"legacy-font"


def test_download_bundle_places_fonts_under_config_name(client, isolated_config_dir):
    import io
    import zipfile

    config_name = "pytest_font_bundle"
    font_dir = isolated_config_dir / config_name / "fonts"
    font_dir.mkdir(parents=True, exist_ok=True)
    (font_dir / "Poster.ttf").write_bytes(b"font-bytes")

    with client.session_transaction() as sess:
        sess["config_name"] = config_name
        sess["yaml_content"] = "settings:\n  cache: true\n"

    resp = client.get("/download")
    assert resp.status_code == 200
    assert resp.mimetype == "application/zip"

    with zipfile.ZipFile(io.BytesIO(resp.data)) as archive:
        names = set(archive.namelist())
        assert "config.yml" in names
        assert f"{config_name}/fonts/Poster.ttf" in names


def test_list_overlay_fonts_does_not_create_config_scoped_font_dir_when_listing(client, isolated_config_dir, app):
    from flask import session
    from modules.assets import clear_font_cache, list_overlay_fonts

    config_name = "random_session_name"
    legacy_font_dir = isolated_config_dir / "fonts"
    legacy_font_dir.mkdir(parents=True, exist_ok=True)
    (legacy_font_dir / "Poster.ttf").write_bytes(b"legacy-font")

    with app.test_request_context("/"):
        session["config_name"] = config_name
        clear_font_cache()
        fonts = list_overlay_fonts()

    assert "Poster.ttf" in fonts
    assert not (isolated_config_dir / config_name).exists()


def test_import_config_preview_rejects_zip_with_unsupported_entries(client):
    import io
    import zipfile

    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("config.yml", "settings:\n  cache: true\n")
        archive.writestr("unexpected.exe", b"nope")
    bundle.seek(0)

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_bad_bundle", "file": (bundle, "bundle.zip")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "unsupported entries" in payload["message"].lower()
    assert "unexpected.exe" in payload["message"]


def test_import_config_preview_accepts_windows_wrapped_bundle_directories(client):
    import io
    import zipfile
    from pathlib import Path

    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("bullmoose20_prod9_config_bundle (test)/", b"")
        archive.writestr("bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/", b"")
        archive.writestr("bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/collection_files/", b"")
        archive.writestr("bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/collection_files/mov-library_movies/", b"")
        archive.writestr(
            "bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/collection_files/mov-library_movies/config_collection_files_a8a07b81df/",
            b"",
        )
        archive.writestr(
            "bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/collection_files/mov-library_movies/config_collection_files_a8a07b81df/movies_refresh.yml",
            "collections: {}\n# https://example.test/nightly/library.yml\n",
        )
        archive.writestr("bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/fonts/", b"")
        archive.writestr("bullmoose20_prod9_config_bundle (test)/bullmoose20_prod9/fonts/Poster.ttf", b"font")
        archive.writestr("bullmoose20_prod9_config_bundle (test)/config.yml", "settings:\n  cache: true\n")
        archive.writestr("bullmoose20_prod9_config_bundle (test)/README.txt", "Quickstart config bundle\n")
    bundle.seek(0)

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_wrapped_bundle", "file": (bundle, "bundle.zip")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 200, resp.get_data(as_text=True)
    payload = resp.get_json()
    assert payload["success"] is True

    with client.session_transaction() as sess:
        bundle_dir = Path(sess["import_preview_bundle_dir"])

    library_file = bundle_dir / "bullmoose20_prod9" / "collection_files" / "mov-library_movies" / "config_collection_files_a8a07b81df" / "movies_refresh.yml"
    assert library_file.exists()
    assert "nightly" not in library_file.read_text(encoding="utf-8").lower()
    assert "/develop/" in library_file.read_text(encoding="utf-8")


def test_import_config_preview_handles_yaml_date_scalars_in_cache(client):
    import io
    import json
    from pathlib import Path

    yaml_text = "settings:\n  cache: true\n  release_date: 2026-06-03\n"

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_import_dates", "file": (io.BytesIO(yaml_text.encode("utf-8")), "config.yml")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 200, resp.get_data(as_text=True)
    payload = resp.get_json()
    assert payload["success"] is True

    with client.session_transaction() as sess:
        cache_path = sess["import_preview_path"]

    cached = json.loads(Path(cache_path).read_text(encoding="utf-8"))
    assert cached["config_data"]["settings"]["release_date"] == "2026-06-03"


def test_import_config_preview_returns_json_on_unexpected_error(client, monkeypatch, qs_module):
    import io

    def _boom(*_args, **_kwargs):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(qs_module.importer, "prepare_import_payload", _boom)

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_import_boom", "file": (io.BytesIO(b"settings:\n  cache: true\n"), "config.yml")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 500
    payload = resp.get_json()
    assert payload["success"] is False
    assert "Import preview failed" in payload["message"]
    assert "kaboom" in payload["message"]


def test_import_config_preview_handles_tuple_validation_response(client, monkeypatch, qs_module):
    import io
    from flask import jsonify

    with qs_module.app.app_context():
        tuple_response = (
            jsonify({"valid": False, "validated": False, "error": "Bad Plex credentials from tuple response."}),
            400,
        )

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", lambda _payload: tuple_response)

    yaml_text = "plex:\n" "  url: http://plex.local\n" "  token: imported-token\n" "libraries:\n" "  Movies:\n" "    metadata_files:\n" "      - default: basic\n"

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_import_tuple", "file": (io.BytesIO(yaml_text.encode("utf-8")), "config.yml")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "Bad Plex credentials from tuple response." in payload["message"]


def test_import_config_preview_requests_all_missing_redacted_credentials(client, monkeypatch, qs_module):
    import io

    def _unexpected_plex_validation(_payload):
        raise AssertionError("redacted Plex credentials should be treated as missing")

    def _unexpected_tmdb_validation(_payload):
        raise AssertionError("redacted TMDb credentials should be treated as missing")

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", _unexpected_plex_validation)
    monkeypatch.setattr(qs_module.validations, "validate_tmdb_server", _unexpected_tmdb_validation)

    yaml_text = (
        "plex:\n" "  url: (redacted)\n" "  token: (redacted)\n" "tmdb:\n" "  apikey: (redacted)\n" "libraries:\n" "  Movies:\n" "    metadata_files:\n" "      - default: basic\n"
    )

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_import_redacted_creds", "file": (io.BytesIO(yaml_text.encode("utf-8")), "config.yml")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert payload["needs_plex_credentials"] is True
    assert payload["needs_tmdb_credentials"] is True
    assert payload["plex_url"] == ""
    assert payload["plex_token"] == ""
    assert payload["tmdb_apikey"] == ""


def test_import_config_preview_merge_uses_base_credentials_over_redacted_import(client, isolated_config_dir, monkeypatch, qs_module):
    import io
    import json

    from modules import database

    base_name = "pytest_import_base_creds"
    database.save_section_data(
        name=base_name,
        section="plex",
        validated=True,
        user_entered=True,
        data={
            "plex": {
                "url": "http://base-plex.local",
                "token": "base-plex-token",
                "tmp_movie_libraries": "1",
                "tmp_show_libraries": "",
                "tmp_library_names": json.dumps({"1": "Movies"}),
            }
        },
    )
    database.save_section_data(
        name=base_name,
        section="tmdb",
        validated=True,
        user_entered=True,
        data={"tmdb": {"apikey": "base-tmdb-key"}},
    )

    def _unexpected_plex_validation(_payload):
        raise AssertionError("base Plex library cache should avoid a Plex credential prompt")

    tmdb_payloads = []

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", _unexpected_plex_validation)
    monkeypatch.setattr(
        qs_module.validations,
        "validate_tmdb_server",
        lambda payload: tmdb_payloads.append(dict(payload)) or {"valid": True},
    )

    yaml_text = (
        "plex:\n" "  url: (redacted)\n" "  token: (redacted)\n" "tmdb:\n" "  apikey: (redacted)\n" "libraries:\n" "  Movies:\n" "    metadata_files:\n" "      - default: basic\n"
    )

    resp = client.post(
        "/import-config/preview",
        data={
            "config_name": "pytest_import_merge_redacted",
            "merge_mode": "merge",
            "base_config": base_name,
            "file": (io.BytesIO(yaml_text.encode("utf-8")), "config.yml"),
        },
        content_type="multipart/form-data",
    )

    assert resp.status_code == 200, resp.get_json()
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload.get("needs_plex_credentials") is None
    assert payload.get("needs_tmdb_credentials") is None
    assert tmdb_payloads == [{"tmdb_apikey": "base-tmdb-key"}]
    assert "plex" not in payload["importable_sections"]


def test_yaml_generation_missing_sections_shows_error(client, isolated_config_dir, monkeypatch, qs_module):
    monkeypatch.setattr(
        qs_module,
        "_build_final_gate",
        lambda *_args, **_kwargs: {
            "stage": "config",
            "todo_count": 0,
            "todo_blockers": [],
            "bulk_validation_fresh": True,
            "bulk_validation_at": qs_module.utc_now_iso(),
            "validation_ttl_hours": 12,
            "can_build_config": True,
            "config_valid": False,
        },
    )
    monkeypatch.setattr(
        qs_module.output,
        "build_config",
        lambda *_args, **_kwargs: (False, "Missing sections", {}, "", []),
    )

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_yaml_missing"

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200
    assert b"Missing sections" in resp.data


def test_final_page_todo_gate_skips_config_generation(client, isolated_config_dir, monkeypatch, qs_module):
    monkeypatch.setattr(
        qs_module,
        "_build_final_gate",
        lambda *_args, **_kwargs: {
            "stage": "todo",
            "todo_count": 1,
            "todo_blockers": [{"key": "010-plex", "label": "Plex", "state": "warn", "group": "required"}],
            "bulk_validation_fresh": False,
            "bulk_validation_at": "",
            "validation_ttl_hours": 12,
            "can_build_config": False,
            "config_valid": False,
        },
    )
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("build_config should not run")))

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_final_todo_gate"

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200
    assert b"Resolve setup tasks first" in resp.data
    assert b"Validation status" not in resp.data
    assert b"Section Style" not in resp.data
    assert b"Thank you for using Quickstart" not in resp.data


def test_final_page_stale_bulk_gate_skips_config_generation(client, isolated_config_dir, monkeypatch, qs_module):
    monkeypatch.setattr(
        qs_module,
        "_build_final_gate",
        lambda *_args, **_kwargs: {
            "stage": "freshness",
            "todo_count": 0,
            "todo_blockers": [],
            "bulk_validation_fresh": False,
            "bulk_validation_at": "",
            "validation_ttl_hours": 12,
            "can_build_config": False,
            "config_valid": False,
        },
    )
    monkeypatch.setattr(qs_module.output, "build_config", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("build_config should not run")))

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_final_stale_gate"

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200
    assert b"Validation is stale" in resp.data
    assert b'data-auto-validate="true"' in resp.data


def test_final_page_preserves_annotated_yaml_content(client, isolated_config_dir, monkeypatch, qs_module):
    annotated_yaml = (
        "# yaml-language-server: $schema=https://example.invalid/config-schema.json\n\n" "#==================== KOMETA ====================#\n\n" "plex:\n" "  token: secret\n"
    )
    captured = {}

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
            "config_valid": False,
        },
    )
    monkeypatch.setattr(
        qs_module.output,
        "build_config",
        lambda *_args, **_kwargs: (True, "", {"plex": {"token": "secret"}}, annotated_yaml, []),
    )
    monkeypatch.setattr(
        qs_module,
        "_normalize_generated_config_library_files",
        lambda config_data, _config_name: (config_data, False, []),
    )

    def fake_save_to_named_config(yaml_text, config_name, used_fonts):
        captured["yaml_text"] = yaml_text
        captured["config_name"] = config_name
        captured["used_fonts"] = used_fonts
        return f"{config_name}.yml"

    monkeypatch.setattr(qs_module.helpers, "save_to_named_config", fake_save_to_named_config)

    with client.session_transaction() as sess:
        sess["config_name"] = "pytest_final_annotated_yaml"

    resp = client.get("/step/900-kometa")
    assert resp.status_code == 200
    assert b"yaml-language-server" in resp.data

    with client.session_transaction() as sess:
        assert sess.get("yaml_content") == annotated_yaml

    assert captured["yaml_text"] == annotated_yaml
    assert captured["config_name"] == "pytest_final_annotated_yaml"


def test_switch_config_returns_new_workspace_status(client, isolated_config_dir, app, qs_module):
    from modules import database

    stale_config = "pytest_switch_stale"
    ready_config = "pytest_switch_ready"

    database.save_section_data(
        name=stale_config,
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": stale_config}, "validated_at": qs_module.utc_now_iso()},
    )

    for section in ("start", "plex", "tmdb", "libraries", "settings"):
        database.save_section_data(
            name=ready_config,
            section=section,
            validated=True,
            user_entered=True,
            data={section: {"configured": True}, "validated_at": qs_module.utc_now_iso()},
        )

    with client.session_transaction() as sess:
        sess["config_name"] = stale_config

    resp = client.post("/switch-config", json={"name": ready_config})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["name"] == ready_config
    assert payload["workspace_status"]["step_statuses"]["010-plex"] == "ok"

    with client.session_transaction() as sess:
        assert sess["config_name"] == ready_config


def test_clear_data_removes_config_artifacts(client, isolated_config_dir, app):
    from modules import database
    from pathlib import Path

    config_name = "pytest_delete_me"
    config_file = isolated_config_dir / f"{config_name}_config.yml"
    archive_dir = isolated_config_dir / "archives" / config_name
    archive_file = archive_dir / f"{config_name}_config_1.yml"
    kometa_config = app.config["KOMETA_ROOT"]

    config_file.write_text("test: true\n", encoding="utf-8")
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_file.write_text("archived: true\n", encoding="utf-8")
    kometa_path = Path(kometa_config) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)
    (kometa_path / f"{config_name}_config.yml").write_text("test: true\n", encoding="utf-8")

    database.save_section_data(
        name=config_name,
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": config_name}},
    )

    resp = client.get(f"/clear_data/{config_name}")
    assert resp.status_code == 302
    assert database.get_unique_config_names() == []
    assert not config_file.exists()
    assert not archive_dir.exists()
    assert not (kometa_path / f"{config_name}_config.yml").exists()


def test_bulk_delete_configs_removes_config_artifacts(client, isolated_config_dir, app):
    from modules import database
    from pathlib import Path

    first = "pytest_bulk_one"
    second = "pytest_bulk_two"
    kometa_path = Path(app.config["KOMETA_ROOT"]) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)

    for name in (first, second):
        (isolated_config_dir / f"{name}_config.yml").write_text("test: true\n", encoding="utf-8")
        archive_dir = isolated_config_dir / "archives" / name
        archive_dir.mkdir(parents=True, exist_ok=True)
        (archive_dir / f"{name}_config_1.yml").write_text("archived: true\n", encoding="utf-8")
        (isolated_config_dir / name / "metadata_files" / "mov-library_movies").mkdir(parents=True, exist_ok=True)
        (isolated_config_dir / name / "overlay_files" / "mov-library_movies").mkdir(parents=True, exist_ok=True)
        (kometa_path / f"{name}_config.yml").write_text("test: true\n", encoding="utf-8")
        database.save_section_data(
            name=name,
            section="start",
            validated=True,
            user_entered=True,
            data={"start": {"config_name": name}},
        )

    with client.session_transaction() as sess:
        sess["config_name"] = first

    resp = client.post("/bulk-delete-configs", json={"names": [first, second]})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert set(payload["deleted"]) == {first, second}
    assert database.get_unique_config_names() == []

    for name in (first, second):
        assert not (isolated_config_dir / f"{name}_config.yml").exists()
        assert not (isolated_config_dir / "archives" / name).exists()
        assert not (isolated_config_dir / name / "metadata_files").exists()
        assert not (isolated_config_dir / name / "overlay_files").exists()
        assert not (kometa_path / f"{name}_config.yml").exists()


def test_orphaned_config_artifacts_route_lists_disk_only_bundles(client, isolated_config_dir, app):
    from modules import database
    from pathlib import Path

    keep_name = "keep_me"
    orphan_name = "delete_me"
    archive_dir = isolated_config_dir / "archives" / orphan_name
    archive_dir.mkdir(parents=True, exist_ok=True)
    (archive_dir / f"{orphan_name}_config_1.yml").write_text("archive: true\n", encoding="utf-8")
    (isolated_config_dir / f"{orphan_name}_config.yml").write_text("current: true\n", encoding="utf-8")
    managed_dir = isolated_config_dir / orphan_name / "metadata_files" / "mov-library_movies"
    managed_dir.mkdir(parents=True, exist_ok=True)
    (managed_dir / "movies.yml").write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")

    kometa_path = Path(app.config["KOMETA_ROOT"]) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)
    (kometa_path / f"{orphan_name}_config.yml").write_text("kometa: true\n", encoding="utf-8")

    database.save_section_data(
        name=keep_name,
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": keep_name}},
    )

    resp = client.get("/orphaned-config-artifacts")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert len(payload["orphans"]) == 1
    orphan = payload["orphans"][0]
    assert orphan["name"] == orphan_name
    assert orphan["has_current_file"] is True, orphan
    assert orphan["has_kometa_copy"] is True
    assert orphan["has_archive_dir"] is True
    assert orphan["archive_count"] == 1
    assert any("metadata_files" in path for path in orphan["paths"])


def test_orphaned_config_artifacts_route_lists_font_only_default_bundle(client, isolated_config_dir):
    default_font_dir = isolated_config_dir / "default" / "fonts"
    default_font_dir.mkdir(parents=True, exist_ok=True)
    (default_font_dir / "Poster.ttf").write_bytes(b"default-font")

    resp = client.get("/orphaned-config-artifacts")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True

    orphan = next((item for item in payload["orphans"] if item["name"] == "default"), None)
    assert orphan is not None
    assert any(path.endswith("\\default") or path.endswith("/default") for path in orphan["paths"])


def test_orphaned_config_artifacts_route_skips_reserved_runtime_roots(client, isolated_config_dir):
    kometa_runtime_dir = isolated_config_dir / "kometa" / "metadata_files" / "mov-library_movies"
    imagemaid_runtime_dir = isolated_config_dir / "imagemaid" / "fonts"
    kometa_runtime_dir.mkdir(parents=True, exist_ok=True)
    imagemaid_runtime_dir.mkdir(parents=True, exist_ok=True)
    (kometa_runtime_dir / "movies.yml").write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")
    (imagemaid_runtime_dir / "Poster.ttf").write_bytes(b"font")

    resp = client.get("/orphaned-config-artifacts")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    orphan_names = {item["name"] for item in payload["orphans"]}
    assert "kometa" not in orphan_names
    assert "imagemaid" not in orphan_names


def test_delete_orphaned_config_artifacts_route_removes_selected_bundle(client, isolated_config_dir, app):
    from pathlib import Path

    orphan_name = "delete_me"
    archive_dir = isolated_config_dir / "archives" / orphan_name
    archive_dir.mkdir(parents=True, exist_ok=True)
    (archive_dir / f"{orphan_name}_config_1.yml").write_text("archive: true\n", encoding="utf-8")
    (isolated_config_dir / f"{orphan_name}_config.yml").write_text("current: true\n", encoding="utf-8")
    managed_dir = isolated_config_dir / orphan_name / "collection_files" / "mov-library_movies"
    managed_dir.mkdir(parents=True, exist_ok=True)
    (managed_dir / "collections.yml").write_text("collections:\n  test:\n    plex_search:\n      any:\n        title: Example\n", encoding="utf-8")

    kometa_path = Path(app.config["KOMETA_ROOT"]) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)
    (kometa_path / f"{orphan_name}_config.yml").write_text("kometa: true\n", encoding="utf-8")

    resp = client.post("/orphaned-config-artifacts/delete", json={"names": [orphan_name]})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["deleted"] == [orphan_name]
    assert not (isolated_config_dir / f"{orphan_name}_config.yml").exists(), payload
    assert not archive_dir.exists()
    assert not (isolated_config_dir / orphan_name / "collection_files").exists()
    assert not (kometa_path / f"{orphan_name}_config.yml").exists()


def test_delete_orphaned_config_artifacts_route_removes_font_only_default_bundle(client, isolated_config_dir):
    default_font_dir = isolated_config_dir / "default" / "fonts"
    default_font_dir.mkdir(parents=True, exist_ok=True)
    (default_font_dir / "Poster.ttf").write_bytes(b"default-font")

    resp = client.post("/orphaned-config-artifacts/delete", json={"names": ["default"]})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["deleted"] == ["default"]
    assert not (isolated_config_dir / "default").exists()


def test_prune_unrecoverable_orphaned_config_artifacts_removes_archive_backed_orphan_bundle(isolated_config_dir, app):
    from pathlib import Path
    from modules import helpers

    font_only_name = "font_only_orphan"
    archive_only_name = "archive_only_orphan"

    font_only_dir = isolated_config_dir / font_only_name / "fonts"
    font_only_dir.mkdir(parents=True, exist_ok=True)
    (font_only_dir / "Poster.ttf").write_bytes(b"font-only")

    archive_dir = isolated_config_dir / "archives" / archive_only_name
    archive_dir.mkdir(parents=True, exist_ok=True)
    (archive_dir / f"{archive_only_name}_config_1.yml").write_text("archive: true\n", encoding="utf-8")
    kometa_path = Path(app.config["KOMETA_ROOT"]) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)

    result = helpers.prune_unrecoverable_orphaned_config_artifacts(active_config_names=[], kometa_root=app.config.get("KOMETA_ROOT", "."))

    assert result["errors"] == []
    assert set(result["removed"]) == {font_only_name, archive_only_name}
    assert result["skipped"] == []
    assert not (isolated_config_dir / font_only_name).exists()
    assert not (isolated_config_dir / archive_only_name).exists()
    assert not (isolated_config_dir / "archives" / archive_only_name).exists()


def test_prune_unrecoverable_orphaned_config_artifacts_skips_reserved_runtime_roots(isolated_config_dir, app):
    from modules import helpers

    kometa_runtime_dir = isolated_config_dir / "kometa" / "metadata_files" / "mov-library_movies"
    imagemaid_runtime_dir = isolated_config_dir / "imagemaid" / "fonts"
    kometa_runtime_dir.mkdir(parents=True, exist_ok=True)
    imagemaid_runtime_dir.mkdir(parents=True, exist_ok=True)
    (kometa_runtime_dir / "movies.yml").write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")
    (imagemaid_runtime_dir / "Poster.ttf").write_bytes(b"font")

    result = helpers.prune_unrecoverable_orphaned_config_artifacts(
        active_config_names=[],
        kometa_root=app.config.get("KOMETA_ROOT", "."),
    )

    assert result["errors"] == []
    assert result["removed"] == []
    assert result["skipped"] == []
    assert (isolated_config_dir / "kometa").exists()
    assert (isolated_config_dir / "imagemaid").exists()


def test_delete_orphaned_config_artifacts_route_removes_copy_named_yaml(client, isolated_config_dir):
    copied_path = isolated_config_dir / "qs_copy_cleanup_probe - Copy (10)_config.yml"
    copied_name = "qs_copy_cleanup_probe_-_copy_(10)"
    copied_path.write_text("current: true\n", encoding="utf-8")

    resp = client.post("/orphaned-config-artifacts/delete", json={"names": [copied_name]})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["deleted"] == [copied_name.lower().replace(" ", "_")]
    assert not copied_path.exists()


def test_orphaned_config_artifact_versions_returns_newest_first(client, isolated_config_dir):
    import os
    import time

    orphan_name = "delete_me"
    current_file = isolated_config_dir / f"{orphan_name}_config.yml"
    archive_dir = isolated_config_dir / "archives" / orphan_name
    archive_dir.mkdir(parents=True, exist_ok=True)
    older = archive_dir / f"{orphan_name}_config_1.yml"
    newer = archive_dir / f"{orphan_name}_config_2.yml"

    current_file.write_text("settings:\n  cache: false\n", encoding="utf-8")
    older.write_text("settings:\n  cache: false\n", encoding="utf-8")
    newer.write_text("settings:\n  cache: true\n", encoding="utf-8")

    now = time.time()
    os.utime(older, (now - 100, now - 100))
    os.utime(current_file, (now - 50, now - 50))
    os.utime(newer, (now, now))

    resp = client.get(f"/orphaned-config-artifacts/versions?name={orphan_name}")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert [item["filename"] for item in payload["versions"]] == [newer.name, current_file.name, older.name]


def test_restore_orphaned_config_artifact_restores_selected_version(client, isolated_config_dir, app):
    from modules import database

    orphan_name = "delete_me"
    current_file = isolated_config_dir / f"{orphan_name}_config.yml"
    archive_dir = isolated_config_dir / "archives" / orphan_name
    archive_dir.mkdir(parents=True, exist_ok=True)
    selected_version = archive_dir / f"{orphan_name}_config_1.yml"

    current_file.write_text("settings:\n  cache: false\n", encoding="utf-8")
    selected_version.write_text("settings:\n  cache: true\n", encoding="utf-8")

    resp = client.post(
        "/orphaned-config-artifacts/restore",
        json={"name": orphan_name, "path": str(selected_version.resolve())},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["config_name"] == orphan_name
    assert "settings" in payload["imported_sections"]

    validated, user_entered, data = database.retrieve_section_data(orphan_name, "settings")
    assert validated is False
    assert user_entered is True
    assert data["settings"]["cache"] is True

    restored_text = current_file.read_text(encoding="utf-8")
    assert "cache: true" in restored_text


def test_rename_config_moves_managed_library_file_directories(client, isolated_config_dir, app):
    from modules import database
    from pathlib import Path

    old_name = "rename_source"
    new_name = "rename_target"
    kometa_path = Path(app.config["KOMETA_ROOT"]) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)

    (isolated_config_dir / f"{old_name}_config.yml").write_text("test: true\n", encoding="utf-8")
    (kometa_path / f"{old_name}_config.yml").write_text("test: true\n", encoding="utf-8")
    metadata_dir = isolated_config_dir / old_name / "metadata_files" / "mov-library_movies"
    overlay_dir = isolated_config_dir / old_name / "overlay_files" / "mov-library_movies"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    (metadata_dir / "movies.yml").write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")
    (overlay_dir / "awards.yml").write_text("overlays:\n  test:\n    template:\n      - name: ribbon\n", encoding="utf-8")
    database.save_section_data(
        name=old_name,
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": old_name}},
    )

    with client.session_transaction() as sess:
        sess["config_name"] = old_name

    resp = client.post("/rename-config", json={"old_name": old_name, "new_name": new_name})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True

    assert not (isolated_config_dir / old_name / "metadata_files").exists()
    assert not (isolated_config_dir / old_name / "overlay_files").exists()
    assert (isolated_config_dir / new_name / "metadata_files" / "mov-library_movies" / "movies.yml").exists()
    assert (isolated_config_dir / new_name / "overlay_files" / "mov-library_movies" / "awards.yml").exists()
    assert f"{new_name}_config.yml" in "".join(payload["files"]["renamed"])

    with client.session_transaction() as sess:
        assert sess["config_name"] == new_name

    assert new_name in database.get_unique_config_names()
    assert old_name not in database.get_unique_config_names()


def test_duplicate_config_copies_database_and_managed_artifacts(client, isolated_config_dir, app):
    from modules import database
    from pathlib import Path

    source_name = "duplicate_source"
    new_name = "duplicate_target"
    kometa_path = Path(app.config["KOMETA_ROOT"]) / "config"
    kometa_path.mkdir(parents=True, exist_ok=True)

    (isolated_config_dir / f"{source_name}_config.yml").write_text(
        f"libraries:\n  Movies:\n    collection_files:\n      - file: config/{source_name}/collection_files/mov-library_movies/movies.yml\n",
        encoding="utf-8",
    )
    (kometa_path / f"{source_name}_config.yml").write_text(
        f"metadata_path: config/{source_name}/metadata_files/mov-library_movies/movies.yml\n",
        encoding="utf-8",
    )
    metadata_dir = isolated_config_dir / source_name / "metadata_files" / "mov-library_movies"
    collection_dir = isolated_config_dir / source_name / "collection_files" / "mov-library_movies"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    collection_dir.mkdir(parents=True, exist_ok=True)
    (metadata_dir / "movies.yml").write_text(
        f"metadata:\n  Test:\n    file: config/{source_name}/metadata_files/mov-library_movies/movies.yml\n",
        encoding="utf-8",
    )
    (collection_dir / "movies.yml").write_text("collections:\n  Test:\n    sort_title: Test\n", encoding="utf-8")

    database.save_section_data(
        name=source_name,
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": source_name}},
    )
    database.save_section_data(
        name=source_name,
        section="025-libraries",
        validated=True,
        user_entered=True,
        data={
            "libraries": {
                "mov-library_movies": {
                    "metadata_files": [f"config/{source_name}/metadata_files/mov-library_movies/movies.yml"],
                    "collection_files": [f"config/{source_name}/collection_files/mov-library_movies/movies.yml"],
                }
            }
        },
    )
    database.save_analytics_preferences(source_name, {"panels": {"summary": False}, "issues": {}})

    with client.session_transaction() as sess:
        sess["config_name"] = source_name

    resp = client.post("/duplicate-config", json={"source_name": source_name, "new_name": new_name})
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["source_name"] == source_name
    assert payload["new_name"] == new_name

    assert source_name in database.get_unique_config_names()
    assert new_name in database.get_unique_config_names()

    source_validated, _source_user_entered, source_data = database.retrieve_section_data(source_name, "025-libraries")
    target_validated, target_user_entered, target_data = database.retrieve_section_data(new_name, "025-libraries")
    assert source_validated is True
    assert target_validated is True
    assert target_user_entered is True
    assert f"config/{source_name}/" in source_data["libraries"]["mov-library_movies"]["metadata_files"][0]
    assert f"config/{new_name}/" in target_data["libraries"]["mov-library_movies"]["metadata_files"][0]
    assert f"config/{new_name}/" in target_data["libraries"]["mov-library_movies"]["collection_files"][0]

    _validated, _user_entered, start_data = database.retrieve_section_data(new_name, "start")
    assert isinstance(start_data.get("start"), dict)

    copied_metadata = isolated_config_dir / new_name / "metadata_files" / "mov-library_movies" / "movies.yml"
    copied_collection = isolated_config_dir / new_name / "collection_files" / "mov-library_movies" / "movies.yml"
    assert copied_metadata.exists()
    assert copied_collection.exists()
    assert f"config/{new_name}/metadata_files" in copied_metadata.read_text(encoding="utf-8")
    assert f"config/{new_name}/collection_files" in (isolated_config_dir / f"{new_name}_config.yml").read_text(encoding="utf-8")
    assert f"config/{new_name}/metadata_files" in (kometa_path / f"{new_name}_config.yml").read_text(encoding="utf-8")

    with client.session_transaction() as sess:
        assert sess["config_name"] == new_name


def test_duplicate_config_rejects_existing_target(client, isolated_config_dir):
    from modules import database

    database.save_section_data(
        name="duplicate_source",
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": "duplicate_source"}},
    )
    database.save_section_data(
        name="duplicate_target",
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": "duplicate_target"}},
    )

    resp = client.post("/duplicate-config", json={"source_name": "duplicate_source", "new_name": "duplicate_target"})
    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "already exists" in payload["message"]


def test_duplicate_config_form_post_redirects_and_activates_config(client, isolated_config_dir):
    from modules import database

    database.save_section_data(
        name="duplicate_source",
        section="start",
        validated=True,
        user_entered=True,
        data={"start": {"config_name": "duplicate_source"}},
    )

    with client.session_transaction() as sess:
        sess["config_name"] = "duplicate_source"

    resp = client.post(
        "/duplicate-config",
        data={"source_name": "duplicate_source", "new_name": "duplicate_source_copy"},
    )

    assert resp.status_code == 303
    assert resp.headers["Location"].endswith("/")
    assert "duplicate_source_copy" in database.get_unique_config_names()

    with client.session_transaction() as sess:
        assert sess["config_name"] == "duplicate_source_copy"


def test_prune_invalid_section_rows_removes_blank_config_entries(isolated_config_dir):
    import sqlite3
    from modules import database

    with sqlite3.connect(database.get_database_path()) as connection:
        cursor = connection.cursor()
        cursor.execute(database.persisted_section_table_create())
        cursor.execute(
            "INSERT OR REPLACE INTO section_data(name, section, validated, user_entered, data) VALUES (?, ?, ?, ?, ?)",
            ("", "", False, False, None),
        )

    removed = database.prune_invalid_section_rows()

    assert removed == 1
    assert "" not in database.get_unique_config_names()


def test_list_uploaded_images_includes_builtin_guides(client):
    expected_by_type = {
        "movie": {"overlay_alignment_guide.png"},
        "show": {"overlay_alignment_guide.png"},
        "season": {"overlay_alignment_guide.png"},
        "episode": {"overlay_alignment_guide_episodes.png"},
    }

    for image_type, expected in expected_by_type.items():
        resp = client.get(f"/list_uploaded_images?type={image_type}")
        assert resp.status_code == 200
        payload = resp.get_json()
        assert payload["status"] == "success"
        assert expected.issubset(set(payload["images"]))
        assert not ({"overlay_alignment_guide.png", "overlay_alignment_guide_episodes.png"} - expected).intersection(payload["images"])


def test_clone_test_libraries_start_returns_job_payload_immediately(client, tmp_path, monkeypatch, qs_module):
    target_path = tmp_path / "plex_test_libraries"
    temp_path = tmp_path / "tmp"
    temp_path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(
        qs_module,
        "_resolve_test_libraries_paths",
        lambda _root: (str(tmp_path), str(target_path), str(temp_path), str(temp_path), str(target_path)),
    )
    monkeypatch.setattr(qs_module, "_paths_overlap", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(qs_module, "_safe_to_replace_test_libraries", lambda *_args, **_kwargs: True)

    started = {}

    class DummyThread:
        def __init__(self, target=None, daemon=None):
            started["target"] = target
            started["daemon"] = daemon

        def start(self):
            started["started"] = True

    monkeypatch.setattr(qs_module.threading, "Thread", DummyThread)

    resp = client.post(
        "/clone-test-libraries-start",
        json={"quickstart_root": str(tmp_path), "use_config_dir": True},
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["job_id"]
    assert payload["started_at"]
    assert started["started"] is True
    assert started["daemon"] is True


def test_step_post_ignores_global_config_manager_fields_in_saved_section(client, isolated_config_dir):
    from modules import database

    config_name = "pytest_leak_guard"
    resp = client.post(
        "/step/100-anidb",
        data={
            "configSelector": config_name,
            "newConfigName": "should_not_persist",
            "importMode": "new",
            "language": "en",
            "cache_expiration": "60",
            "enable_mature": "true",
        },
        headers={"Referer": "http://localhost/step/100-anidb"},
    )

    assert resp.status_code in (200, 302)

    validated, user_entered, data = database.retrieve_section_data(config_name, "anidb")
    assert validated is False
    assert user_entered is True
    assert data["anidb"]["language"] == "en"
    assert data["anidb"]["cache_expiration"] == 60
    assert data["anidb"]["enable_mature"] is True
    assert "configSelector" not in data["anidb"]
    assert "newConfigName" not in data["anidb"]
    assert "importMode" not in data["anidb"]


def test_retrieve_settings_sanitizes_already_persisted_transient_fields(client, isolated_config_dir, app):
    from modules import database, persistence
    from flask import session

    config_name = "pytest_existing_leak_guard"
    database.save_section_data(
        section="anidb",
        validated=True,
        user_entered=True,
        name=config_name,
        data={
            "anidb": {
                "configSelector": config_name,
                "newConfigName": "should_not_persist",
                "importMode": "new",
                "language": "en",
                "cache_expiration": 60,
                "enable_mature": True,
            },
            "validated_at": "2026-05-03T00:00:00Z",
        },
    )

    with app.test_request_context("/step/100-anidb"):
        session["config_name"] = config_name
        settings = persistence.retrieve_settings("100-anidb")
        assert settings["anidb"]["language"] == "en"
        assert settings["anidb"]["cache_expiration"] == 60
        assert settings["anidb"]["enable_mature"] is True
        assert "configSelector" not in settings["anidb"]
        assert "newConfigName" not in settings["anidb"]
        assert "importMode" not in settings["anidb"]

    validated, user_entered, stored = database.retrieve_section_data(config_name, "anidb")
    assert validated is True
    assert user_entered is True
    assert "configSelector" not in stored["anidb"]
    assert "newConfigName" not in stored["anidb"]
    assert "importMode" not in stored["anidb"]


def test_copy_library_settings_mirrors_metadata_files(client, isolated_config_dir, monkeypatch, app, qs_module, library_routes_module):
    import json
    from pathlib import Path

    from modules import database
    from flask import session

    config_name = "pytest_copy_metadata_files"
    managed_dir = isolated_config_dir / config_name / "metadata_files" / "mov-library_movies"
    managed_dir.mkdir(parents=True, exist_ok=True)
    managed_file = managed_dir / "movies.yml"
    managed_file.write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")
    managed_location = managed_file.relative_to(isolated_config_dir).as_posix()
    source_metadata_files = json.dumps(
        [
            {"type": "file", "location": managed_location},
            {"type": "url", "location": "https://example.com/movie-metadata.yml"},
        ]
    )

    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-metadata_files": source_metadata_files,
                "mov-library_target-library": "Other Movies",
                "libraries": "Movies,Other Movies",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: (
            [
                {"id": "mov-library_movies", "name": "Movies"},
                {"id": "mov-library_target", "name": "Other Movies"},
            ],
            [],
            {},
        ),
    )
    monkeypatch.setattr(qs_module.validations, "validate_metadata_file_payload", lambda _payload: (True, ""))

    with app.test_request_context("/copy_library_settings"):
        session["config_name"] = config_name

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/copy_library_settings",
        json={
            "source_library_id": "mov-library_movies",
            "target_library_ids": ["mov-library_target"],
            "source_payload": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-metadata_files": source_metadata_files,
            },
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    libraries = stored["libraries"]
    source_entries = json.loads(libraries["mov-library_movies-metadata_files"])
    target_entries = json.loads(libraries["mov-library_target-metadata_files"])
    assert source_entries[0]["location"] == f"config/{managed_location}"
    assert target_entries[0]["location"].startswith(f"config/{config_name}/metadata_files/mov-library_target/")
    assert target_entries[0]["location"] != source_entries[0]["location"]
    assert source_entries[1] == {"type": "url", "location": "https://example.com/movie-metadata.yml"}
    assert target_entries[1] == {"type": "url", "location": "https://example.com/movie-metadata.yml"}
    target_file = isolated_config_dir.parent / Path(target_entries[0]["location"])
    assert target_file.exists()
    assert target_file.read_text(encoding="utf-8") == managed_file.read_text(encoding="utf-8")


def test_copy_library_settings_keeps_target_excluded_when_source_is_excluded(client, isolated_config_dir, monkeypatch, app, library_routes_module):
    from modules import database
    from flask import session

    config_name = "pytest_copy_playlist_content_rating"
    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-playlist": "true",
                "mov-library_movies-collection_content_rating_us": True,
                "mov-library_movies-template_collection_content_rating_us_limit": "40",
                "mov-library_movies-movie-overlay_content_rating": "uk",
                "mov-library_movies-movie-template_overlay_content_rating_uk[color]": "white",
                "mov-library_target-library": "Other Movies",
                "mov-library_target-collection_collectionless": True,
                "libraries": "Movies,Other Movies",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: (
            [
                {"id": "mov-library_movies", "name": "Movies"},
                {"id": "mov-library_target", "name": "Other Movies"},
            ],
            [],
            {},
        ),
    )

    with app.test_request_context("/copy_library_settings"):
        session["config_name"] = config_name

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/copy_library_settings",
        json={
            "source_library_id": "mov-library_movies",
            "target_library_ids": ["mov-library_target"],
            "source_payload": {
                "mov-library_movies-library": "false",
                "mov-library_movies-playlist": "true",
                "mov-library_movies-collection_content_rating_us": True,
                "mov-library_movies-template_collection_content_rating_us_limit": "40",
                "mov-library_movies-movie-overlay_content_rating": "uk",
                "mov-library_movies-movie-template_overlay_content_rating_uk[color]": "white",
            },
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["source_included"] is False
    assert payload["included_targets"] == []
    assert payload["review_targets"] == []
    assert payload["mirror_report"][0]["status"] == "source_excluded"

    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    libraries = stored["libraries"]
    assert libraries["mov-library_target-library"] == ""
    assert libraries["mov-library_target-playlist"] is True
    assert libraries["mov-library_target-collection_content_rating_us"] is True
    assert libraries["mov-library_target-template_collection_content_rating_us_limit"] == 40
    assert libraries["mov-library_target-movie-overlay_content_rating"] == "uk"
    assert libraries["mov-library_target-movie-template_overlay_content_rating_uk[color]"] == "white"


def test_copy_library_settings_auto_includes_safe_targets_when_source_is_included(client, isolated_config_dir, monkeypatch, app, library_routes_module):
    from modules import database
    from flask import session

    config_name = "pytest_copy_auto_include"
    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-collection_content_rating_us": True,
                "mov-library_target-library": "",
                "libraries": "Movies",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: (
            [
                {"id": "mov-library_movies", "name": "Movies"},
                {"id": "mov-library_target", "name": "Other Movies"},
            ],
            [],
            {},
        ),
    )

    with app.test_request_context("/copy_library_settings"):
        session["config_name"] = config_name

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/copy_library_settings",
        json={
            "source_library_id": "mov-library_movies",
            "target_library_ids": ["mov-library_target"],
            "source_payload": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-collection_content_rating_us": True,
            },
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["source_included"] is True
    assert payload["included_targets"] == ["mov-library_target"]
    assert payload["review_targets"] == []
    assert payload["mirror_report"][0]["status"] == "included"

    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    libraries = stored["libraries"]
    assert libraries["mov-library_target-library"] == "Other Movies"
    assert "Other Movies" in libraries["libraries"]


def test_copy_library_settings_preserves_explicit_blank_runtime_text(client, isolated_config_dir, monkeypatch, app, library_routes_module):
    from modules import database
    from flask import session

    config_name = "pytest_copy_runtime_blank_text"
    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_target-library": "",
                "libraries": "Movies",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: (
            [
                {"id": "mov-library_movies", "name": "Movies"},
                {"id": "mov-library_target", "name": "Other Movies"},
            ],
            [],
            {},
        ),
    )

    with app.test_request_context("/copy_library_settings"):
        session["config_name"] = config_name

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/copy_library_settings",
        json={
            "source_library_id": "mov-library_movies",
            "target_library_ids": ["mov-library_target"],
            "source_payload": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-movie-overlay_runtimes": "true",
                "mov-library_movies-movie-template_overlay_runtimes[text]": None,
            },
        },
    )

    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    libraries = stored["libraries"]
    assert libraries["mov-library_movies-movie-template_overlay_runtimes[text]"] == ""
    assert libraries["mov-library_target-movie-template_overlay_runtimes[text]"] == ""


def test_copy_library_settings_reports_placeholder_missing_from_target(client, isolated_config_dir, monkeypatch, app, qs_module, library_routes_module):
    from modules import database
    from flask import session

    config_name = "pytest_copy_placeholder_report"
    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-attribute_use_separator": "gray",
                "mov-library_movies-attribute_template_variables[placeholder_tmdb_movie]": "603",
                "libraries": "Movies",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: (
            [
                {"id": "mov-library_movies", "name": "Movies"},
                {"id": "mov-library_target", "name": "Movies 4K"},
            ],
            [],
            {},
        ),
    )
    monkeypatch.setattr(
        qs_module,
        "_lookup_tmdb_numeric_id",
        lambda value, media_type="": {"valid": True, "verified": True, "label": "The Matrix", "result_type": "movie"},
    )
    monkeypatch.setattr(qs_module.helpers, "find_item_by_title", lambda library_name, title: None)

    with app.test_request_context("/copy_library_settings"):
        session["config_name"] = config_name

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/copy_library_settings",
        json={
            "source_library_id": "mov-library_movies",
            "target_library_ids": ["mov-library_target"],
            "source_payload": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-attribute_use_separator": "gray",
                "mov-library_movies-attribute_template_variables[placeholder_tmdb_movie]": "603",
            },
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["included_targets"] == []
    assert payload["review_targets"] == ["mov-library_target"]
    assert payload["mirror_report"][0]["status"] == "needs_review"
    assert "The Matrix" in payload["mirror_report"][0]["issues"][0]

    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert stored["libraries"]["mov-library_target-library"] == ""


def test_copy_library_settings_preserves_unloaded_lazy_source_sections(client, isolated_config_dir, monkeypatch, app, library_routes_module):
    from modules import database
    from flask import session

    config_name = "pytest_copy_lazy_source_sections"
    database.save_section_data(
        section="libraries",
        validated=False,
        user_entered=True,
        name=config_name,
        data={
            "libraries": {
                "mov-library_movies-library": "Movies",
                "mov-library_movies-playlist": "true",
                "mov-library_movies-attribute_language": "en",
                "mov-library_movies-collection_award": True,
                "mov-library_movies-template_collection_award_style": "signature",
                "mov-library_movies-movie-overlay_resolution": "true",
                "mov-library_movies-movie-template_overlay_resolution[horizontal_align]": "right",
                "mov-library_target-library": "Other Movies",
                "libraries": "Movies,Other Movies",
            },
            "validated": False,
        },
    )
    monkeypatch.setattr(
        library_routes_module,
        "_build_library_lists",
        lambda: (
            [
                {"id": "mov-library_movies", "name": "Movies"},
                {"id": "mov-library_target", "name": "Other Movies"},
            ],
            [],
            {},
        ),
    )

    with app.test_request_context("/copy_library_settings"):
        session["config_name"] = config_name

    with client.session_transaction() as sess:
        sess["config_name"] = config_name

    resp = client.post(
        "/copy_library_settings",
        json={
            "source_library_id": "mov-library_movies",
            "target_library_ids": ["mov-library_target"],
            "source_payload": {
                "__loaded_sections": [],
                "mov-library_movies-library": "Movies",
                "mov-library_movies-playlist": "true",
                "mov-library_movies-attribute_language": "fr",
            },
        },
    )

    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    libraries = stored["libraries"]
    assert libraries["mov-library_movies-attribute_language"] == "fr"
    assert libraries["mov-library_movies-template_collection_award_style"] == "signature"
    assert libraries["mov-library_movies-movie-template_overlay_resolution[horizontal_align]"] == "right"
    assert libraries["mov-library_target-library"] == "Other Movies"
    assert libraries["mov-library_target-playlist"] is True
    assert libraries["mov-library_target-attribute_language"] == "fr"
    assert libraries["mov-library_target-collection_award"] is True
    assert libraries["mov-library_target-template_collection_award_style"] == "signature"
    assert libraries["mov-library_target-movie-overlay_resolution"] in {True, "true"}
    assert libraries["mov-library_target-movie-template_overlay_resolution[horizontal_align]"] == "right"


def test_sync_managed_library_artifacts_to_kometa_copies_and_prunes(isolated_config_dir, app):
    from pathlib import Path

    from modules import helpers

    config_name = "pytest_kometa_artifacts"
    metadata_dir = isolated_config_dir / config_name / "metadata_files" / "mov-library_movies"
    overlay_dir = isolated_config_dir / config_name / "overlay_files" / "mov-library_movies"
    overlay_image_dir = isolated_config_dir / config_name / "overlay_images" / "mov-library_movies" / "overlay_resolution"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    overlay_image_dir.mkdir(parents=True, exist_ok=True)
    (metadata_dir / "movies.yml").write_text("metadata:\n  test:\n    title: Example\n", encoding="utf-8")
    (overlay_dir / "awards.yml").write_text("overlays:\n  test:\n    template:\n      - name: ribbon\n", encoding="utf-8")
    (overlay_image_dir / "file_4k.png").write_bytes(b"png-bytes")

    kometa_root = Path(app.config["KOMETA_ROOT"])
    stale_dir = kometa_root / "config" / config_name / "collection_files" / "mov-library_movies"
    stale_dir.mkdir(parents=True, exist_ok=True)
    (stale_dir / "stale.yml").write_text("collections:\n  stale:\n    plex_search:\n      any:\n        title: Stale\n", encoding="utf-8")

    result = helpers.sync_managed_library_artifacts_to_kometa(config_name, kometa_root=kometa_root)

    assert (kometa_root / "config" / config_name / "metadata_files" / "mov-library_movies" / "movies.yml").exists()
    assert (kometa_root / "config" / config_name / "overlay_files" / "mov-library_movies" / "awards.yml").exists()
    assert (kometa_root / "config" / config_name / "overlay_images" / "mov-library_movies" / "overlay_resolution" / "file_4k.png").exists()
    assert not stale_dir.exists()
    assert any(path.endswith(f"{config_name}\\metadata_files") or path.endswith(f"{config_name}/metadata_files") for path in result["synced"])
    assert any(path.endswith(f"{config_name}\\overlay_files") or path.endswith(f"{config_name}/overlay_files") for path in result["synced"])
    assert any(path.endswith(f"{config_name}\\overlay_images") or path.endswith(f"{config_name}/overlay_images") for path in result["synced"])
    assert any(path.endswith(f"{config_name}\\collection_files") or path.endswith(f"{config_name}/collection_files") for path in result["removed"])
    assert result["errors"] == []


def test_copy_fonts_to_kometa_prefers_config_scoped_fonts(isolated_config_dir, app):
    from pathlib import Path

    from modules import helpers

    config_name = "pytest_font_sync"
    config_font_dir = isolated_config_dir / config_name / "fonts"
    legacy_font_dir = isolated_config_dir / "fonts"
    config_font_dir.mkdir(parents=True, exist_ok=True)
    legacy_font_dir.mkdir(parents=True, exist_ok=True)
    (config_font_dir / "Poster.ttf").write_bytes(b"config-font")
    (legacy_font_dir / "Poster.ttf").write_bytes(b"legacy-font")

    result = helpers.copy_fonts_to_kometa(["Poster.ttf"], kometa_root=app.config["KOMETA_ROOT"], config_name=config_name)

    assert result["copied"] == ["Poster.ttf"]
    copied_font = Path(app.config["KOMETA_ROOT"]) / "config" / "fonts" / "Poster.ttf"
    assert copied_font.exists()
    assert copied_font.read_bytes() == b"config-font"


def test_copy_fonts_to_kometa_adopts_legacy_font_into_config_scope(isolated_config_dir, app):
    from pathlib import Path

    from modules import helpers

    config_name = "pytest_font_adopt"
    legacy_font_dir = isolated_config_dir / "fonts"
    legacy_font_dir.mkdir(parents=True, exist_ok=True)
    (legacy_font_dir / "Poster.ttf").write_bytes(b"legacy-font")

    result = helpers.copy_fonts_to_kometa(["Poster.ttf"], kometa_root=app.config["KOMETA_ROOT"], config_name=config_name)

    assert result["copied"] == ["Poster.ttf"]
    adopted_font = isolated_config_dir / config_name / "fonts" / "Poster.ttf"
    assert adopted_font.exists()
    assert adopted_font.read_bytes() == b"legacy-font"
    copied_font = Path(app.config["KOMETA_ROOT"]) / "config" / "fonts" / "Poster.ttf"
    assert copied_font.exists()
    assert copied_font.read_bytes() == b"legacy-font"


def test_save_to_named_config_syncs_managed_library_artifacts_to_kometa(isolated_config_dir, app):
    from pathlib import Path

    from modules import helpers

    config_name = "pytest_save_sync"
    collection_dir = isolated_config_dir / config_name / "collection_files" / "mov-library_movies"
    collection_dir.mkdir(parents=True, exist_ok=True)
    collection_file = collection_dir / "collections.yml"
    collection_file.write_text("collections:\n  test:\n    plex_search:\n      any:\n        title: Example\n", encoding="utf-8")

    with app.app_context():
        latest_filename = helpers.save_to_named_config("settings:\n  cache: true\n", config_name)

    kometa_root = Path(app.config["KOMETA_ROOT"])
    assert latest_filename == f"{config_name}_config.yml"
    assert (kometa_root / "config" / latest_filename).exists()
    synced_file = kometa_root / "config" / config_name / "collection_files" / "mov-library_movies" / "collections.yml"
    assert synced_file.exists()
    assert synced_file.read_text(encoding="utf-8") == collection_file.read_text(encoding="utf-8")


def test_save_to_named_config_writes_to_external_kometa_config_dir(isolated_config_dir, app, tmp_path):
    from modules import helpers

    config_name = "pytest_external_save_sync"
    external_config = tmp_path / "external-kometa-config"
    external_logs = external_config / "logs"
    external_logs.mkdir(parents=True, exist_ok=True)
    collection_dir = isolated_config_dir / config_name / "collection_files" / "mov-library_movies"
    collection_dir.mkdir(parents=True, exist_ok=True)
    collection_file = collection_dir / "collections.yml"
    collection_file.write_text("collections:\n  test:\n    plex_search:\n      any:\n        title: Example\n", encoding="utf-8")

    with app.app_context():
        app.config["KOMETA_INSTALL_MODE"] = "external"
        app.config["KOMETA_CONFIG_DIR"] = str(external_config)
        app.config["KOMETA_LOG_DIR"] = str(external_logs)
        latest_filename = helpers.save_to_named_config("settings:\n  cache: true\n", config_name)

    assert latest_filename == f"{config_name}_config.yml"
    assert (external_config / latest_filename).exists()
    synced_file = external_config / config_name / "collection_files" / "mov-library_movies" / "collections.yml"
    assert synced_file.exists()
    assert synced_file.read_text(encoding="utf-8") == collection_file.read_text(encoding="utf-8")


def test_save_to_named_config_rejects_blank_config_name(isolated_config_dir, app):
    from modules import helpers

    with app.app_context():
        with pytest.raises(ValueError, match="requires an explicit config name"):
            helpers.save_to_named_config("settings:\n  cache: true\n", "   ")

    assert not (isolated_config_dir / "default_config.yml").exists()
    assert not (isolated_config_dir / "default").exists()


def test_sync_managed_library_artifacts_to_kometa_rejects_blank_config_name(isolated_config_dir, app):
    from modules import helpers

    with pytest.raises(ValueError, match="requires an explicit config name"):
        helpers.sync_managed_library_artifacts_to_kometa("   ", kometa_root=app.config["KOMETA_ROOT"])


def test_import_config_confirm_rehomes_bundled_library_files(client, isolated_config_dir, monkeypatch, qs_module):
    import io
    import json
    import zipfile

    from modules import database

    class _Report:
        def __init__(self, lines=None):
            self.lines = list(lines or [])

        def summary(self):
            return {"imported": len(self.lines), "unmapped": 0, "skipped": 0}

    def _fake_prepare_import_payload(config_data, *_args, **_kwargs):
        location = config_data["libraries"]["Movies"]["metadata_files"][0]["file"]
        payload = {
            "libraries": {
                "libraries": {
                    "mov-library_movies-library": "Movies",
                    "mov-library_movies-metadata_files": json.dumps([{"type": "file", "location": location}], ensure_ascii=True),
                }
            }
        }
        return payload, _Report(
            [
                "imported: libraries.Movies.library",
                "imported: libraries.Movies.metadata_files[0].file",
                "imported: libraries.Movies.metadata_files",
            ]
        )

    monkeypatch.setattr(qs_module.importer, "prepare_import_payload", _fake_prepare_import_payload)
    monkeypatch.setattr(
        qs_module.validations,
        "validate_plex_server",
        lambda _payload: {"validated": True, "movie_libraries": ["Movies"], "show_libraries": []},
    )
    monkeypatch.setattr(qs_module.validations, "validate_tmdb_server", lambda _payload: {"valid": True})

    config_name = "pytest_import_bundle"
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "config.yml",
            "plex:\n  url: http://plex.local\n  token: test-token\ntmdb:\n  apikey: test-key\nlibraries:\n  Movies:\n    metadata_files:\n      - file: original/metadata_files/movies/source.yml\n",
        )
        archive.writestr(
            "original/metadata_files/movies/source.yml",
            "metadata:\n  imported:\n    title: Imported Example\n",
        )
        archive.writestr(
            f"{config_name}/fonts/Poster.ttf",
            b"font-bytes",
        )
    bundle.seek(0)

    preview = client.post(
        "/import-config/preview",
        data={"config_name": config_name, "file": (bundle, "bundle.zip")},
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200, preview.get_json()
    preview_payload = preview.get_json()
    assert preview_payload["success"] is True

    confirm = client.post("/import-config/confirm", json={"token": preview_payload["token"]})
    assert confirm.status_code == 200, confirm.get_json()
    confirm_payload = confirm.get_json()
    assert confirm_payload["success"] is True

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    metadata_entries = json.loads(stored["libraries"]["mov-library_movies-metadata_files"])
    assert len(metadata_entries) == 1
    normalized_location = metadata_entries[0]["location"]
    assert normalized_location.startswith(f"config/{config_name}/metadata_files/mov-library_movies/")
    managed_file = isolated_config_dir.parent / normalized_location
    assert managed_file.exists()
    assert "Imported Example" in managed_file.read_text(encoding="utf-8")
    bundled_font = isolated_config_dir / config_name / "fonts" / "Poster.ttf"
    assert bundled_font.exists()
    assert bundled_font.read_bytes() == b"font-bytes"


def test_import_config_confirm_rehomes_bundled_overlay_source_images(client, isolated_config_dir, monkeypatch, qs_module):
    import io
    import zipfile
    from pathlib import Path

    from modules import database

    class _Report:
        def __init__(self, lines=None):
            self.lines = list(lines or [])

        def summary(self):
            return {"imported": len(self.lines), "unmapped": 0, "skipped": 0}

    def _fake_prepare_import_payload(config_data, *_args, **_kwargs):
        location = config_data["libraries"]["Movies"]["overlay_files"][0]["template_variables"]["file_4k"]
        payload = {
            "libraries": {
                "libraries": {
                    "mov-library_movies-library": "Movies",
                    "mov-library_movies-movie-overlay_resolution": True,
                    "mov-library_movies-movie-template_overlay_resolution[file_4k]": location,
                }
            }
        }
        return payload, _Report(
            [
                "imported: libraries.Movies.library",
                "imported: libraries.Movies.overlay_files[0].default",
                "imported: libraries.Movies.overlay_files[0].template_variables.file_4k",
                "imported: libraries.Movies.overlay_files",
            ]
        )

    monkeypatch.setattr(qs_module.importer, "prepare_import_payload", _fake_prepare_import_payload)
    monkeypatch.setattr(
        qs_module.validations,
        "validate_plex_server",
        lambda _payload: {"validated": True, "movie_libraries": ["Movies"], "show_libraries": []},
    )
    monkeypatch.setattr(qs_module.validations, "validate_tmdb_server", lambda _payload: {"valid": True})

    config_name = "pytest_import_overlay_bundle"
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "config.yml",
            "plex:\n  url: http://plex.local\n  token: test-token\ntmdb:\n  apikey: test-key\nlibraries:\n  Movies:\n    overlay_files:\n      - default: resolution\n        template_variables:\n          file_4k: pytest_import_overlay_bundle/overlay_images/mov-library_movies/overlay_resolution/file_4k.png\n",
        )
        archive.writestr(
            f"{config_name}/overlay_images/mov-library_movies/overlay_resolution/file_4k.png",
            b"\x89PNG\r\n\x1a\nimported-overlay",
        )
    bundle.seek(0)

    preview = client.post(
        "/import-config/preview",
        data={"config_name": config_name, "file": (bundle, "bundle.zip")},
        content_type="multipart/form-data",
    )
    assert preview.status_code == 200, preview.get_json()
    preview_payload = preview.get_json()
    assert preview_payload["success"] is True

    confirm = client.post("/import-config/confirm", json={"token": preview_payload["token"]})
    assert confirm.status_code == 200, confirm.get_json()
    confirm_payload = confirm.get_json()
    assert confirm_payload["success"] is True

    validated, user_entered, stored = database.retrieve_section_data(config_name, "libraries")
    assert validated is False
    assert user_entered is True
    normalized_location = stored["libraries"]["mov-library_movies-movie-template_overlay_resolution[file_4k]"]
    assert normalized_location.startswith(f"config/{config_name}/overlay_images/mov-library_movies/overlay_resolution/")
    bundled_image = isolated_config_dir.parent / Path(normalized_location)
    assert bundled_image.exists()
    assert bundled_image.read_bytes() == b"\x89PNG\r\n\x1a\nimported-overlay"


def test_parse_csv_or_list_to_id_map_handles_all_shapes():
    from blueprints.import_config_helpers import _parse_csv_or_list_to_id_map

    # list of dicts (fresh Plex validation response)
    assert _parse_csv_or_list_to_id_map([{"id": 10, "name": "Movies"}, {"id": 11, "name": " Shows "}]) == {
        "10": "Movies",
        "11": " Shows ",
    }
    # list of plain strings (legacy stored data / mocked tests) -- self-mapped
    assert _parse_csv_or_list_to_id_map(["Movies", "Shows"]) == {"Movies": "Movies", "Shows": "Shows"}
    # JSON string of dicts
    assert _parse_csv_or_list_to_id_map(json.dumps([{"id": 5, "name": "Movies"}])) == {"5": "Movies"}
    # CSV string (legacy stored format)
    assert _parse_csv_or_list_to_id_map("Movies, Shows") == {"Movies": "Movies", "Shows": "Shows"}
    # empty / unrecognized input
    assert _parse_csv_or_list_to_id_map([]) == {}
    assert _parse_csv_or_list_to_id_map("") == {}


def test_import_config_preview_plex_libraries_include_ids(client, monkeypatch, qs_module):
    import io

    monkeypatch.setattr(
        qs_module.validations,
        "validate_plex_server",
        lambda _payload: {"validated": True, "movie_libraries": [{"id": 1, "name": "Movies"}], "show_libraries": [{"id": 2, "name": "Shows"}]},
    )
    monkeypatch.setattr(qs_module.validations, "validate_tmdb_server", lambda _payload: {"valid": True})

    yaml_text = "plex:\n  url: http://plex.local\n  token: test-token\ntmdb:\n  apikey: test-key\n" "libraries:\n  Movies:\n    metadata_files:\n      - default: basic\n"
    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_import_plex_ids", "file": (io.BytesIO(yaml_text.encode("utf-8")), "config.yml")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200, resp.get_json()
    payload = resp.get_json()
    assert payload["plex_libraries"] == {
        "movie": [{"id": "1", "name": "Movies"}],
        "show": [{"id": "2", "name": "Shows"}],
    }


def _mock_import_id_mapping_deps(monkeypatch, qs_module, captured):
    def _fake_prepare_import_payload(config_data, *_args, **_kwargs):
        captured["libraries"] = config_data.get("libraries")

        class _Report:
            lines = ["imported: libraries.Movies.library"]

            def summary(self):
                return {"imported": 1, "unmapped": 0, "skipped": 0}

        payload = {"libraries": {"libraries": {"mov-library_movies-library": "Movies"}}}
        return payload, _Report()

    monkeypatch.setattr(qs_module.importer, "prepare_import_payload", _fake_prepare_import_payload)
    monkeypatch.setattr(
        qs_module.validations,
        "validate_plex_server",
        lambda _payload: {"validated": True, "movie_libraries": [{"id": 1, "name": "Movies"}], "show_libraries": []},
    )
    monkeypatch.setattr(qs_module.validations, "validate_tmdb_server", lambda _payload: {"valid": True})


def _post_import_id_mapping_preview(client, config_name):
    import io

    yaml_text = "plex:\n  url: http://plex.local\n  token: test-token\n" "tmdb:\n  apikey: test-key\n" "libraries:\n  My Movies:\n    metadata_files:\n      - default: basic\n"
    return client.post(
        "/import-config/preview",
        data={"config_name": config_name, "file": (io.BytesIO(yaml_text.encode("utf-8")), "config.yml")},
        content_type="multipart/form-data",
    )


def test_import_config_confirm_resolves_library_id_mapping(client, isolated_config_dir, monkeypatch, qs_module):
    captured = {}
    _mock_import_id_mapping_deps(monkeypatch, qs_module, captured)

    config_name = "pytest_import_id_mapping_confirm"
    preview = _post_import_id_mapping_preview(client, config_name)
    assert preview.status_code == 200, preview.get_json()
    token = preview.get_json()["token"]

    # "My Movies" doesn't match the live Plex library "Movies" -- the user
    # picks it from the dropdown, which posts its Plex section ID ("1"),
    # not its name.
    confirm = client.post("/import-config/confirm", json={"token": token, "library_mapping": {"My Movies": "1"}})
    assert confirm.status_code == 200, confirm.get_json()
    assert confirm.get_json()["success"] is True

    # The ID must have been resolved to the current Plex display name
    # before the library config was handed off for saving.
    assert captured["libraries"] == {"Movies": {"metadata_files": [{"default": "basic"}]}}


def test_import_config_preview_mapped_resolves_library_id_mapping(client, monkeypatch, qs_module):
    captured = {}
    _mock_import_id_mapping_deps(monkeypatch, qs_module, captured)

    config_name = "pytest_import_id_mapping_preview_mapped"
    preview = _post_import_id_mapping_preview(client, config_name)
    assert preview.status_code == 200, preview.get_json()
    token = preview.get_json()["token"]

    resp = client.post("/import-config/preview-mapped", json={"token": token, "library_mapping": {"My Movies": "1"}})
    assert resp.status_code == 200, resp.get_json()
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["mapping_summary"]["mapped"] == 1
    assert payload["mapping_summary"].get("missing", 0) == 0
    assert payload["mapping_summary"].get("invalid", 0) == 0


def test_import_config_confirm_rejects_unknown_library_mapping_id(client, monkeypatch, qs_module):
    captured = {}
    _mock_import_id_mapping_deps(monkeypatch, qs_module, captured)

    config_name = "pytest_import_id_mapping_invalid"
    preview = _post_import_id_mapping_preview(client, config_name)
    assert preview.status_code == 200, preview.get_json()
    token = preview.get_json()["token"]

    confirm = client.post("/import-config/confirm", json={"token": token, "library_mapping": {"My Movies": "999"}})
    assert confirm.status_code == 400
    payload = confirm.get_json()
    assert payload["success"] is False
    assert "Invalid Plex libraries selected" in payload["message"]


def test_import_config_confirm_resolves_legacy_name_only_library_mapping(client, isolated_config_dir, monkeypatch, qs_module):
    """A mapping value that's a raw name (not an ID) still resolves.

    Covers stored Plex settings predating the ID-keyed format (no
    ``tmp_library_names``), where the id-map degrades to a name self-map,
    and any stale client still posting name-valued mappings.
    """
    captured = {}
    _mock_import_id_mapping_deps(monkeypatch, qs_module, captured)

    config_name = "pytest_import_legacy_name_mapping"
    preview = _post_import_id_mapping_preview(client, config_name)
    assert preview.status_code == 200, preview.get_json()
    token = preview.get_json()["token"]

    confirm = client.post("/import-config/confirm", json={"token": token, "library_mapping": {"My Movies": "Movies"}})
    assert confirm.status_code == 200, confirm.get_json()
    assert confirm.get_json()["success"] is True
    assert captured["libraries"] == {"Movies": {"metadata_files": [{"default": "basic"}]}}


def test_build_libraries_section_emits_schedule_overlays(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_top_level={"movies": {"mov-library_movies-top_level_schedule_overlays": "weekly(saturday)"}},
        )

    movies = libraries_section["libraries"]["Movies"]
    assert movies["schedule_overlays"] == "weekly(saturday)"
    assert list(movies.keys())[:2] == ["schedule_overlays", "template_variables"]


def test_build_libraries_section_emits_auto_sort_hubs(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_top_level={"movies": {"mov-library_movies-top_level_auto_sort_hubs": "configured.desc"}},
        )

    movies = libraries_section["libraries"]["Movies"]
    assert movies["auto_sort_hubs"] == "configured.desc"
    assert list(movies.keys())[:2] == ["auto_sort_hubs", "template_variables"]


def test_build_libraries_section_keeps_default_ratings_overlay_when_overlay_files_exist(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_ratings": True,
                    "mov-library_movies-movie-template_overlay_ratings[rating1]": "critic",
                    "mov-library_movies-movie-template_overlay_ratings[rating1_image]": "imdb",
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    ratings_entry = next((entry for entry in overlay_entries if entry.get("default") == "ratings"), None)
    assert ratings_entry is not None
    assert ratings_entry["template_variables"]["rating1"] == "critic"
    assert ratings_entry["template_variables"]["rating1_image"] == "imdb"


def test_build_libraries_section_emits_languages_overlay_language_list(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_languages": True,
                    "mov-library_movies-movie-template_overlay_languages[languages]": ["en", "ja"],
                    "mov-library_movies-movie-template_overlay_languages[style]": "square",
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    languages_entry = next((entry for entry in overlay_entries if entry.get("default") == "languages"), None)
    assert languages_entry is not None
    assert languages_entry["template_variables"]["languages"] == ["en", "ja"]
    assert languages_entry["template_variables"]["style"] == "square"
    assert "use_subtitles" not in languages_entry["template_variables"]


def test_build_libraries_section_emits_subtitle_languages_overlay_language_list(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_languages_subtitles": True,
                    "mov-library_movies-movie-template_overlay_languages_subtitles[languages]": ["en", "ja"],
                    "mov-library_movies-movie-template_overlay_languages_subtitles[style]": "square",
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    subtitle_entry = next(
        (entry for entry in overlay_entries if entry.get("default") == "languages" and entry.get("template_variables", {}).get("use_subtitles") is True),
        None,
    )
    assert subtitle_entry is not None
    assert subtitle_entry["template_variables"]["languages"] == ["en", "ja"]
    assert subtitle_entry["template_variables"]["style"] == "square"


def test_build_libraries_section_emits_languages_overlay_alignment_template_variables(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_languages": True,
                    "mov-library_movies-movie-template_overlay_languages[flag_alignment]": "right",
                    "mov-library_movies-movie-template_overlay_languages[back_align]": "center",
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    languages_entry = next((entry for entry in overlay_entries if entry.get("default") == "languages"), None)
    assert languages_entry is not None
    assert languages_entry["template_variables"]["flag_alignment"] == "right"
    assert languages_entry["template_variables"]["back_align"] == "center"
    assert "use_subtitles" not in languages_entry["template_variables"]


def test_build_libraries_section_emits_subtitle_languages_overlay_alignment_template_variables(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_languages_subtitles": True,
                    "mov-library_movies-movie-template_overlay_languages_subtitles[flag_alignment]": "left",
                    "mov-library_movies-movie-template_overlay_languages_subtitles[back_align]": "right",
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    subtitle_entry = next(
        (entry for entry in overlay_entries if entry.get("default") == "languages" and entry.get("template_variables", {}).get("use_subtitles") is True),
        None,
    )
    assert subtitle_entry is not None
    assert subtitle_entry["template_variables"]["flag_alignment"] == "left"
    assert subtitle_entry["template_variables"]["back_align"] == "right"


def test_build_libraries_section_emits_streaming_overlay_region_originals_and_discover_overrides(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_streaming": True,
                    "mov-library_movies-movie-template_overlay_streaming[region]": "CA",
                    "mov-library_movies-movie-template_overlay_streaming[originals_only]": True,
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    streaming_entry = next((entry for entry in overlay_entries if entry.get("default") == "streaming"), None)
    assert streaming_entry is not None
    assert streaming_entry["template_variables"]["region"] == "CA"
    assert streaming_entry["template_variables"]["originals_only"] is True


def test_build_libraries_section_emits_only_non_default_language_weight_overrides(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_overlays={
                "movies": {
                    "mov-library_movies-movie-overlay_languages": True,
                    "mov-library_movies-movie-template_overlay_languages[weight_en]": "610",
                    "mov-library_movies-movie-template_overlay_languages[weight_ja]": "700",
                }
            },
        )

    overlay_entries = libraries_section["libraries"]["Movies"]["overlay_files"]
    languages_entry = next((entry for entry in overlay_entries if entry.get("default") == "languages"), None)
    assert languages_entry is not None
    template_variables = languages_entry.get("template_variables", {})
    assert "weight_en" not in template_variables
    assert template_variables["weight_ja"] == 700


def test_prepare_import_payload_accepts_language_weight_override():
    from modules import importer

    config_data = {
        "libraries": {
            "Movies": {
                "overlay_files": [
                    {
                        "default": "languages",
                        "template_variables": {
                            "languages": ["en", "ja"],
                            "weight_ja": 700,
                            "use_subtitles": True,
                        },
                    }
                ]
            }
        }
    }

    payload, report = importer.prepare_import_payload(
        config_data,
        plex_movie_names={"Movies"},
        plex_show_names=set(),
    )

    libraries_payload = payload["libraries"]["libraries"]
    assert libraries_payload["mov-library_movies-movie-overlay_languages_subtitles"] is True
    assert libraries_payload["mov-library_movies-movie-template_overlay_languages_subtitles[languages]"] == ["en", "ja"]
    assert libraries_payload["mov-library_movies-movie-template_overlay_languages_subtitles[weight_ja]"] == 700
    assert report.summary()["imported"] > 0


def test_prepare_import_payload_preserves_overlay_file_template_variables():
    import json

    from modules import importer

    config_data = {
        "libraries": {
            "Movies": {
                "overlay_files": [
                    {
                        "file": "config/overlays/media_info.yml",
                        "template_variables": {
                            "use_edition": False,
                            "horizontal_align": "right",
                            "vertical_align": "top",
                        },
                    }
                ]
            }
        }
    }

    payload, report = importer.prepare_import_payload(
        config_data,
        plex_movie_names={"Movies"},
        plex_show_names=set(),
    )

    raw_entries = payload["libraries"]["libraries"]["mov-library_movies-overlay_files"]
    entries = json.loads(raw_entries)
    assert entries == [
        {
            "type": "file",
            "location": "config/overlays/media_info.yml",
            "template_variables": {
                "use_edition": False,
                "horizontal_align": "right",
                "vertical_align": "top",
            },
        }
    ]
    assert "imported: libraries.Movies.overlay_files[0].template_variables" in report.lines


def test_prepare_import_payload_preserves_metadata_file_template_variables():
    import json

    from modules import importer

    config_data = {
        "libraries": {
            "Movies": {
                "metadata_files": [
                    {
                        "file": "config/metadata/custom_metadata.yml",
                        "template_variables": {
                            "include_extras": True,
                            "label": "Imported",
                        },
                    }
                ]
            }
        }
    }

    payload, report = importer.prepare_import_payload(
        config_data,
        plex_movie_names={"Movies"},
        plex_show_names=set(),
    )

    raw_entries = payload["libraries"]["libraries"]["mov-library_movies-metadata_files"]
    entries = json.loads(raw_entries)
    assert entries == [
        {
            "type": "file",
            "location": "config/metadata/custom_metadata.yml",
            "template_variables": {
                "include_extras": True,
                "label": "Imported",
            },
        }
    ]
    assert "imported: libraries.Movies.metadata_files[0].template_variables" in report.lines


def test_prepare_import_payload_preserves_collection_file_template_variables():
    import json

    from modules import importer

    config_data = {
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "file": "config/collections/custom_collection.yml",
                        "template_variables": {
                            "radarr_add_missing": True,
                            "schedule_christmas": "range(12/01-12/31)",
                        },
                    }
                ]
            }
        }
    }

    payload, report = importer.prepare_import_payload(
        config_data,
        plex_movie_names={"Movies"},
        plex_show_names=set(),
    )

    raw_entries = payload["libraries"]["libraries"]["mov-library_movies-collection_files"]
    entries = json.loads(raw_entries)
    assert entries == [
        {
            "type": "file",
            "location": "config/collections/custom_collection.yml",
            "template_variables": {
                "radarr_add_missing": True,
                "schedule_christmas": "range(12/01-12/31)",
            },
        }
    ]
    assert "imported: libraries.Movies.collection_files[0].template_variables" in report.lines


def test_prepare_import_payload_accepts_collection_include_and_exclude_with_warning():
    from modules import importer

    config_data = {
        "libraries": {
            "Movies": {
                "collection_files": [
                    {
                        "default": "actor",
                        "template_variables": {
                            "include": ["Tom Hanks"],
                            "exclude": ["Morgan Freeman"],
                        },
                    }
                ]
            }
        }
    }

    payload, report = importer.prepare_import_payload(
        config_data,
        plex_movie_names={"Movies"},
        plex_show_names=set(),
    )

    libraries_payload = payload["libraries"]["libraries"]
    assert libraries_payload["mov-library_movies-collection_actor"] is True
    assert libraries_payload["mov-library_movies-template_collection_actor_include"] == '["Tom Hanks"]'
    assert libraries_payload["mov-library_movies-template_collection_actor_exclude"] == '["Morgan Freeman"]'
    assert any("template_variables.include_exclude_warning" in line and "include and exclude were both imported" in line for line in report.lines)


def test_build_libraries_section_includes_separator_placeholder_imdb_id(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_templates={
                "movies": {
                    "mov-library_movies-template_variables[use_separator]": "gray",
                    "mov-library_movies-attribute_template_variables[placeholder_imdb_id]": "tt0108052",
                    "mov-library_movies-template_variables[language]": "en",
                    "mov-library_movies-template_variables[collection_mode]": "hide",
                }
            },
        )

    template_variables = libraries_section["libraries"]["Movies"]["template_variables"]
    assert template_variables["sep_style"] == "gray"
    assert template_variables["placeholder_imdb_id"] == "tt0108052"
    assert template_variables["language"] == "en"
    assert template_variables["collection_mode"] == "hide"


def test_build_libraries_section_includes_separator_placeholder_tmdb_movie(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_templates={
                "movies": {
                    "mov-library_movies-template_variables[use_separator]": "gray",
                    "mov-library_movies-attribute_template_variables[placeholder_tmdb_movie]": "603",
                    "mov-library_movies-template_variables[language]": "en",
                }
            },
        )

    template_variables = libraries_section["libraries"]["Movies"]["template_variables"]
    assert template_variables["sep_style"] == "gray"
    assert template_variables["placeholder_tmdb_movie"] == "603"
    assert "placeholder_imdb_id" not in template_variables


def test_build_libraries_section_includes_separator_placeholder_tvdb_show(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            show_libraries={"sho-library_shows-library": "Shows"},
            show_templates={
                "shows": {
                    "sho-library_shows-template_variables[use_separator]": "gray",
                    "sho-library_shows-attribute_template_variables[placeholder_tvdb_show]": "121361",
                    "sho-library_shows-template_variables[language]": "en",
                }
            },
        )

    template_variables = libraries_section["libraries"]["Shows"]["template_variables"]
    assert template_variables["sep_style"] == "gray"
    assert template_variables["placeholder_tvdb_show"] == "121361"
    assert "placeholder_imdb_id" not in template_variables


def test_reorder_library_section_keeps_settings_and_operations_before_library_files():
    from modules import output

    reordered = output.reorder_library_section(
        {
            "report_path": "config/Movies_Report.yml",
            "schedule": "weekly(mon)",
            "auto_sort_hubs": "configured.desc",
            "schedule_overlays": "weekly(wed)",
            "template_variables": {"sep_style": "gray"},
            "metadata_files": [{"folder": "config/example/metadata"}],
            "collection_files": [{"folder": "config/example/collections"}],
            "overlay_files": [{"folder": "config/example/overlays"}],
            "settings": {"asset_directory": ["C:\\Assets\\Movies"]},
            "radarr": {"url": "http://radarr.local"},
            "operations": {"assets_for_all": True},
        }
    )

    assert list(reordered.keys()) == [
        "report_path",
        "schedule",
        "auto_sort_hubs",
        "schedule_overlays",
        "template_variables",
        "settings",
        "radarr",
        "operations",
        "metadata_files",
        "collection_files",
        "overlay_files",
    ]


def test_build_libraries_section_omits_empty_collectionless_exclude_prefix(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_collections={
                "movies": {
                    "mov-library_movies-collection_collectionless": True,
                    "mov-library_movies-template_collection_collectionless_exclude_prefix": "[]",
                }
            },
        )

    collection_entries = libraries_section["libraries"]["Movies"]["collection_files"]
    collectionless_entry = next((entry for entry in collection_entries if entry.get("default") == "collectionless"), None)

    assert collectionless_entry is not None
    assert "template_variables" not in collectionless_entry


def test_build_libraries_section_emits_schedule(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_top_level={"movies": {"mov-library_movies-top_level_schedule": "weekly(saturday)"}},
        )

    movies = libraries_section["libraries"]["Movies"]
    assert movies["schedule"] == "weekly(saturday)"
    assert list(movies.keys())[:2] == ["schedule", "template_variables"]


def test_build_libraries_section_omits_blank_top_level_schedules(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_top_level={
                "movies": {
                    "mov-library_movies-top_level_schedule": "",
                    "mov-library_movies-top_level_schedule_overlays": "",
                }
            },
            movie_templates={"movies": {"mov-library_movies-template_variables[use_separator]": "gray"}},
        )

    movies = libraries_section["libraries"]["Movies"]
    assert "schedule" not in movies
    assert "schedule_overlays" not in movies
    assert movies["template_variables"]["sep_style"] == "gray"


def test_save_kometa_install_mode_persists_existing_root(client, tmp_path):
    from modules import database

    config_name = "pytest_kometa_existing_mode"
    existing_root = tmp_path / "kometa-existing"
    existing_root.mkdir(parents=True, exist_ok=True)
    (existing_root / "config").mkdir(parents=True, exist_ok=True)
    (existing_root / "kometa.py").write_text("print('kometa')\n", encoding="utf-8")
    (existing_root / "requirements.txt").write_text("requests\n", encoding="utf-8")

    resp = client.post(
        "/save-kometa-install-mode",
        json={
            "config_name": config_name,
            "install_mode": "existing",
            "existing_root": str(existing_root),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["install_mode"] == "existing"
    assert payload["can_update"] is False

    validated, user_entered, stored = database.retrieve_section_data(config_name, "kometa")
    assert validated is True
    assert user_entered is True
    assert stored["kometa"]["install_mode"] == "existing"
    assert stored["kometa"]["existing_root"] == str(existing_root)
    assert stored["validation_status"] == "validated"
    assert stored["validated"] is True
    assert stored["validated_at"]
    assert stored["validation_updated_at"] == stored["validated_at"]


def test_validate_kometa_root_existing_mode_does_not_create_missing_root(client, tmp_path):
    missing_root = tmp_path / "missing-existing-kometa"

    resp = client.post(
        "/validate-kometa-root",
        json={
            "config_name": "pytest_missing_existing_root",
            "install_mode": "existing",
            "path": str(missing_root),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is False
    assert "does not exist in this Quickstart environment" in payload["error"]
    assert not missing_root.exists()


def test_validate_kometa_root_external_missing_generated_yaml_returns_json_error(client, tmp_path):
    external_config = tmp_path / "kometa-config"
    external_config.mkdir(parents=True, exist_ok=True)

    resp = client.post(
        "/validate-kometa-root",
        json={
            "config_name": "pytest_missing_generated_config",
            "install_mode": "external",
            "external_config_root": str(external_config),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is False
    assert payload["error"] == "Generated YAML not found."


def test_validate_kometa_root_external_sync_exception_returns_json_error(client, tmp_path, monkeypatch):
    from blueprints import kometa_updates

    external_config = tmp_path / "kometa-config"
    external_config.mkdir(parents=True, exist_ok=True)

    def fail_sync(*args, **kwargs):
        raise RuntimeError("sync failed")

    monkeypatch.setattr(
        kometa_updates.kometa_install,
        "sync_generated_yaml_and_assets_to_kometa_config",
        fail_sync,
    )

    resp = client.post(
        "/validate-kometa-root",
        json={
            "config_name": "pytest_external_sync_failure",
            "install_mode": "external",
            "external_config_root": str(external_config),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is False
    assert payload["error"] == "Failed to sync generated config to the external Kometa config path."
    assert any("sync failed" in line for line in payload["log"])


def test_validate_kometa_root_target_resolution_exception_returns_json_error(client, monkeypatch):
    from blueprints import kometa_updates

    def fail_resolution(*args, **kwargs):
        raise ValueError("bad target")

    monkeypatch.setattr(kometa_updates.kometa_install, "resolve_kometa_request_target", fail_resolution)

    resp = client.post("/validate-kometa-root", json={"config_name": "pytest_bad_kometa_target"})

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is False
    assert payload["error"] == "Unable to validate Kometa path."
    assert any("bad target" in line for line in payload["log"])


def test_save_kometa_install_mode_rejects_non_kometa_folder(client, tmp_path):
    unrelated_root = tmp_path / "not-kometa"
    unrelated_root.mkdir(parents=True, exist_ok=True)

    resp = client.post(
        "/save-kometa-install-mode",
        json={
            "config_name": "pytest_non_kometa_existing_root",
            "install_mode": "existing",
            "existing_root": str(unrelated_root),
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "kometa.py" in payload["error"]


def test_save_kometa_install_mode_persists_external_paths(client, tmp_path):
    from modules import database

    config_name = "pytest_kometa_external_mode"
    external_config = tmp_path / "kometa-config"
    external_logs = external_config / "logs"
    external_logs.mkdir(parents=True, exist_ok=True)

    resp = client.post(
        "/save-kometa-install-mode",
        json={
            "config_name": config_name,
            "install_mode": "external",
            "external_config_root": str(external_config),
            "external_log_root": str(external_logs),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["install_mode"] == "external"
    assert payload["can_launch"] is False
    assert payload["can_update"] is False
    assert payload["kometa_config_dir_display"] == str(external_config.resolve())
    assert payload["kometa_log_dir_display"] == str(external_logs.resolve())

    validated, user_entered, stored = database.retrieve_section_data(config_name, "kometa")
    assert validated is True
    assert user_entered is True
    assert stored["kometa"]["install_mode"] == "external"
    assert stored["kometa"]["external_config_root"] == str(external_config)
    assert stored["kometa"]["external_log_root"] == str(external_logs)
    assert stored["validation_status"] == "validated"
    assert stored["validated"] is True
    assert stored["validated_at"]
    assert stored["validation_updated_at"] == stored["validated_at"]


def test_build_workspace_status_context_marks_start_error_for_missing_existing_kometa_root(app, tmp_path, qs_module):
    from modules import database

    config_name = "pytest_missing_existing_root_status"
    missing_root = tmp_path / "missing-existing-root"

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={"kometa": {"install_mode": "existing", "existing_root": str(missing_root)}},
    )

    template_list = [
        ("001-start.html", "Start"),
        ("900-kometa.html", "Kometa"),
    ]

    context = qs_module._build_workspace_status_context(config_name, template_list, available_configs=[config_name])

    assert context["step_statuses"]["001-start"] == "error"


def test_build_kometa_install_context_restores_existing_mode_after_restart(app, tmp_path, qs_module):
    from pathlib import Path
    from flask import session
    from modules import database, helpers

    config_name = "pytest_restart_existing_mode"
    existing_root = tmp_path / "restart-existing-kometa"
    existing_root.mkdir(parents=True, exist_ok=True)
    (existing_root / "config").mkdir(parents=True, exist_ok=True)
    (existing_root / "kometa.py").write_text("print('kometa')\n", encoding="utf-8")
    (existing_root / "requirements.txt").write_text("requests\n", encoding="utf-8")

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={"kometa": {"install_mode": "existing", "existing_root": str(existing_root)}},
    )

    with app.test_request_context("/step/001-start"):
        session.clear()
        session["config_name"] = config_name
        app.config["KOMETA_INSTALL_MODE"] = "managed"
        app.config["KOMETA_ROOT"] = str((Path(helpers.CONFIG_DIR) / "kometa").resolve())
        app.config["KOMETA_CONFIG_DIR"] = ""
        app.config["KOMETA_LOG_DIR"] = ""

        page_info = qs_module._build_kometa_install_context(config_name)

        assert page_info["kometa_install_mode"] == "existing"
        assert page_info["kometa_is_managed_install"] is False
        assert page_info["kometa_primary_path_display"] == str(existing_root.resolve())


def test_build_kometa_install_context_restores_external_mode_after_restart(app, tmp_path, qs_module):
    from pathlib import Path
    from flask import session
    from modules import database, helpers

    config_name = "pytest_restart_external_mode"
    external_config = tmp_path / "restart-external-config"
    external_logs = external_config / "logs"
    external_logs.mkdir(parents=True, exist_ok=True)

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={
            "kometa": {
                "install_mode": "external",
                "external_config_root": str(external_config),
                "external_log_root": str(external_logs),
            }
        },
    )

    with app.test_request_context("/step/001-start"):
        session.clear()
        session["config_name"] = config_name
        app.config["KOMETA_INSTALL_MODE"] = "managed"
        app.config["KOMETA_ROOT"] = str((Path(helpers.CONFIG_DIR) / "kometa").resolve())
        app.config["KOMETA_CONFIG_DIR"] = ""
        app.config["KOMETA_LOG_DIR"] = ""

        page_info = qs_module._build_kometa_install_context(config_name)

        assert page_info["kometa_install_mode"] == "external"
        assert page_info["kometa_is_external_install"] is True
        assert page_info["kometa_active_config_dir_display"] == str(external_config.resolve())
        assert page_info["kometa_active_log_dir_display"] == str(external_logs.resolve())


def test_update_kometa_existing_mode_requires_manual_update(client, tmp_path, monkeypatch, qs_module):
    existing_root = tmp_path / "kometa-existing-update"
    existing_root.mkdir(parents=True, exist_ok=True)
    (existing_root / "config").mkdir(parents=True, exist_ok=True)
    (existing_root / "kometa.py").write_text("print('kometa')\n", encoding="utf-8")
    (existing_root / "requirements.txt").write_text("requests\n", encoding="utf-8")

    resp = client.post(
        "/update-kometa",
        json={
            "config_name": "pytest_update_existing_root",
            "install_mode": "existing",
            "path": str(existing_root),
            "background": False,
        },
    )

    assert resp.status_code == 400
    payload = resp.get_json()
    assert payload["success"] is False
    assert "manually outside Quickstart" in payload["error"]


def test_check_kometa_update_existing_mode_allows_status_check(client, tmp_path, monkeypatch, qs_module):
    existing_root = tmp_path / "kometa-existing-check"
    existing_root.mkdir(parents=True, exist_ok=True)
    (existing_root / "config").mkdir(parents=True, exist_ok=True)
    (existing_root / "kometa.py").write_text("print('kometa')\n", encoding="utf-8")
    (existing_root / "requirements.txt").write_text("requests\n", encoding="utf-8")

    monkeypatch.setattr(
        qs_module,
        "_probe_kometa_root_state",
        lambda _path: {
            "kometa_installed": True,
            "kometa_version": "1.0.0",
            "kometa_running": False,
            "kometa_root": str(existing_root.resolve()),
            "kometa_root_display": str(existing_root.resolve()),
            "venv_python_exists": True,
            "venv_python": "",
            "venv_python_display": "",
            "kometa_config_dir": str((existing_root / "config").resolve()),
            "kometa_config_dir_display": str((existing_root / "config").resolve()),
            "kometa_log_dir": str((existing_root / "config" / "logs").resolve()),
            "kometa_log_dir_display": str((existing_root / "config" / "logs").resolve()),
        },
    )
    monkeypatch.setattr(
        qs_module.helpers,
        "get_cached_kometa_update",
        lambda *_args, **_kwargs: {
            "local_version": "1.0.0",
            "remote_version": "1.1.0",
            "branch": "develop",
            "cached": False,
            "update_available": True,
            "local_branch": "develop",
            "local_sha": "abc123",
            "remote_sha": "def456",
            "comparison_basis": "version",
            "branch_mismatch": False,
        },
    )

    resp = client.post(
        "/check-kometa-update",
        json={
            "config_name": "pytest_check_existing_root",
            "install_mode": "existing",
            "path": str(existing_root),
        },
    )

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True
    assert payload["kometa_update_available"] is True
    assert payload["local_version"] == "1.0.0"
    assert payload["remote_version"] == "1.1.0"


def test_get_kometa_config_dir_prefers_persisted_external_selection(app, tmp_path):
    from pathlib import Path
    from flask import session
    from modules import database, helpers

    config_name = "pytest_persisted_external_config"
    external_config = tmp_path / "persisted-external-config"
    external_logs = external_config / "logs"
    external_logs.mkdir(parents=True, exist_ok=True)

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={
            "kometa": {
                "install_mode": "external",
                "external_config_root": str(external_config),
                "external_log_root": str(external_logs),
            }
        },
    )

    with app.test_request_context("/step/900-kometa"):
        managed_root = (Path(helpers.CONFIG_DIR) / "kometa").resolve()
        app.config["KOMETA_INSTALL_MODE"] = "managed"
        app.config["KOMETA_CONFIG_DIR"] = str(managed_root / "config")
        app.config["KOMETA_LOG_DIR"] = str(managed_root / "config" / "logs")
        session["config_name"] = config_name
        session["kometa_install_mode"] = "managed"
        session["kometa_config_dir"] = str(managed_root / "config")
        session["kometa_log_dir"] = str(managed_root / "config" / "logs")
        assert helpers.get_kometa_config_dir() == external_config.resolve()
        assert helpers.get_kometa_log_dir() == external_logs.resolve()


def test_get_kometa_root_path_prefers_persisted_existing_selection(app, tmp_path):
    from flask import session
    from modules import database, helpers

    config_name = "pytest_persisted_existing_root"
    existing_root = tmp_path / "persisted-kometa"
    existing_root.mkdir(parents=True, exist_ok=True)

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={"kometa": {"install_mode": "existing", "existing_root": str(existing_root)}},
    )

    from pathlib import Path

    managed_default = str((Path(helpers.CONFIG_DIR) / "kometa").resolve())
    with app.test_request_context("/step/900-kometa"):
        app.config["KOMETA_ROOT"] = managed_default
        session["config_name"] = config_name
        session["kometa_root"] = managed_default
        assert helpers.get_kometa_root_path() == existing_root.resolve()


def test_get_kometa_install_mode_prefers_persisted_selection(app, tmp_path):
    from flask import session
    from modules import database, helpers

    config_name = "pytest_persisted_existing_mode"
    existing_root = tmp_path / "persisted-existing-mode"
    existing_root.mkdir(parents=True, exist_ok=True)

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=False,
        user_entered=True,
        data={"kometa": {"install_mode": "existing", "existing_root": str(existing_root)}},
    )

    with app.test_request_context("/step/900-kometa"):
        app.config["KOMETA_INSTALL_MODE"] = "managed"
        session["config_name"] = config_name
        session["kometa_install_mode"] = "managed"
        assert helpers.get_kometa_install_mode() == "existing"


def test_save_kometa_page_preserves_existing_install_selection(app, tmp_path):
    from flask import session
    from modules import database, persistence

    config_name = "pytest_save_kometa_preserve_existing"
    existing_root = tmp_path / "preserve-existing-kometa"
    existing_root.mkdir(parents=True, exist_ok=True)

    database.save_section_data(
        name=config_name,
        section="kometa",
        validated=True,
        user_entered=True,
        data={"kometa": {"install_mode": "existing", "existing_root": str(existing_root)}},
    )

    with app.test_request_context("/step/900-kometa"):
        session["config_name"] = config_name
        persistence.save_settings("900-kometa", {"header_style": "single line"})

    _validated, _user_entered, stored = database.retrieve_section_data(config_name, "kometa")
    kometa = stored["kometa"]
    assert kometa["install_mode"] == "existing"
    assert kometa["existing_root"] == str(existing_root)
    assert kometa["header_style"] == "single line"


def test_normalize_config_name_for_storage_strips_yaml_filename_suffix():
    from modules import helpers

    assert helpers.normalize_config_name_for_storage("bullmoose20_prod9_config.yml") == "bullmoose20_prod9"
    assert helpers.normalize_config_name_for_storage(r"C:\tmp\bullmoose20_prod9_config.yml") == "bullmoose20_prod9"


def test_build_validation_summary_accepts_string_errors(qs_module):
    summary = qs_module.build_validation_summary(["kometa.py not found."])

    assert summary == [
        {
            "title": "kometa.py not found.",
            "details": "",
            "doc_url": qs_module.VALIDATION_DOC_FALLBACK,
            "section": "config",
            "suggestions": [],
        }
    ]


def test_build_validation_summary_routes_library_file_string_errors_to_libraries(qs_module):
    summary = qs_module.build_validation_summary(["Movies metadata_files[1]: Metadata folder path: Path does not exist."])

    assert summary == [
        {
            "title": "Movies metadata_files[1]: Metadata folder path: Path does not exist.",
            "details": "",
            "doc_url": "/step/025-libraries",
            "section": "libraries",
            "suggestions": [],
        }
    ]


def test_validate_library_metadata_files_includes_failing_path(qs_module):
    errors = qs_module._validate_library_metadata_files(
        {
            "mov-library_movies-metadata_files": [
                {
                    "type": "folder",
                    "location": r"C:\does-not-exist\metadata",
                }
            ]
        },
        ["mov-library_movies"],
    )

    assert len(errors) == 1
    assert r"Path: C:\does-not-exist\metadata" in errors[0]


def test_normalize_generated_config_library_files_includes_failing_path(qs_module):
    config_data = {"libraries": {"Movies": {"metadata_files": [{"folder": r"C:\does-not-exist\metadata"}]}}}

    _config_data, _changed, errors = qs_module._normalize_generated_config_library_files(config_data, "pytest_config")

    assert len(errors) == 1
    assert r"Path: C:\does-not-exist\metadata" in errors[0]


def test_logscan_trends_status_reports_active_request_phase(client, qs_module):
    qs_module._update_logscan_trends_request_state(
        "pytest-analytics-request",
        reset=True,
        status="running",
        phase="loading_runs",
        detail="Loading saved run rows from the Analytics database.",
        total_runs=12,
        loaded_runs=5,
        limit="500",
        lightweight=True,
    )

    resp = client.get("/logscan/trends/status?request_id=pytest-analytics-request")

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "running"
    assert data["phase"] == "loading_runs"
    assert data["total_runs"] == 12
    assert data["loaded_runs"] == 5
    assert data["elapsed_seconds"] >= 0
    assert "started_monotonic" not in data

    stale = client.get("/logscan/trends/status?request_id=other-request").get_json()
    assert stale["status"] == "unknown"


def test_import_config_migrates_nightly_references():
    from blueprints.import_config_bundle import extract_bundle_upload

    result = extract_bundle_upload(
        b"# yaml-language-server: $schema=https://example.test/nightly/schema.json\nbranch: NIGHTLY\n",
        "config.yml",
    )

    assert "nightly" not in result.config_text.lower()
    assert result.config_text.count("develop") == 2


def test_probe_kometa_root_reports_legacy_nightly_branch(tmp_path, monkeypatch):
    from modules.kometa_install import probe_kometa_root_state

    kometa_root = tmp_path / "kometa"
    kometa_root.mkdir()
    (kometa_root / ".kometa_branch").write_text("nightly", encoding="utf-8")
    monkeypatch.setattr("modules.kometa_install.helpers.is_kometa_running", lambda: False)

    state = probe_kometa_root_state(kometa_root)

    assert state["kometa_detected_branch"] == "nightly"
    assert state["kometa_effective_branch"] == "develop"
    assert state["kometa_legacy_nightly_branch"] is True


def test_save_existing_nightly_install_returns_start_page_warning_state(client, tmp_path):
    kometa_root = tmp_path / "kometa"
    (kometa_root / "config").mkdir(parents=True)
    (kometa_root / "kometa.py").write_text("", encoding="utf-8")
    (kometa_root / "requirements.txt").write_text("requests\n", encoding="utf-8")
    (kometa_root / ".kometa_branch").write_text("nightly", encoding="utf-8")

    response = client.post(
        "/save-kometa-install-mode",
        json={
            "config_name": "pytest_existing_nightly",
            "install_mode": "existing",
            "existing_root": str(kometa_root),
        },
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["kometa_detected_branch"] == "nightly"
    assert payload["kometa_effective_branch"] == "develop"
    assert payload["kometa_legacy_nightly_branch"] is True
    assert "switch it to develop or master" in payload["message"].lower()


@pytest.mark.parametrize(
    "yaml_text,key",
    [
        ("media_servers:\n  main:\n    type: jellyfin\n", "media_servers"),
        ("libraries:\n  Films:\n    server: main\n", "libraries.Films.server"),
        ("libraries:\n  Films:\n    servers:\n      main: {}\n", "libraries.Films.servers"),
        ("libraries:\n  Films:\n    library_name: Movies\n", "libraries.Films.library_name"),
        ("libraries:\n  Films:\n    plex:\n      url: http://other\n", "libraries.Films.plex"),
    ],
)
def test_import_config_preview_refuses_media_server_settings(client, yaml_text, key):
    import io

    resp = client.post(
        "/import-config/preview",
        data={"config_name": "pytest_import_servers", "file": (io.BytesIO(yaml_text.encode()), "config.yml")},
        content_type="multipart/form-data",
    )

    assert resp.status_code == 400
    assert key in resp.get_json()["message"]


def test_update_kometa_major_upgrade_needs_confirmation(client, tmp_path, monkeypatch, qs_module):
    root = tmp_path / "kometa"
    root.mkdir()
    (root / "kometa.py").write_text("print('kometa')\n", encoding="utf-8")
    (root / "VERSION").write_text("2.5.5\n", encoding="utf-8")
    monkeypatch.setattr("modules.kometa_install.resolve_kometa_request_target", lambda *_args, **_kwargs: {"path_obj": root, "install_mode": "managed"})
    monkeypatch.setattr(qs_module.helpers, "get_kometa_remote_version", lambda *_args: "3.0.0")
    monkeypatch.setattr(qs_module.helpers, "perform_kometa_update_zip_only_at_root", lambda *_args, **_kwargs: pytest.fail("updated without confirmation"))

    data = client.post("/update-kometa", json={"branch": "master", "background": True}).get_json()

    assert data["needs_confirmation"] is True
    assert (data["local_version"], data["remote_version"]) == ("2.5.5", "3.0.0")
