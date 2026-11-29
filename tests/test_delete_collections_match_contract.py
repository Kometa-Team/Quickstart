"""Delete Collections `managed` / `configured` are three-state in Kometa.

Kometa reads `true` as "must be managed / configured", `false` as "must
be unmanaged / unconfigured", and an unset key as no filter. The UI shows
each one as a dropdown ("Not set (default)" writes no key), and older
saves (toggle values) keep the YAML they produced before.
"""

import pytest

from modules import importer
from modules.output_library_ops import resolve_delete_collections_matches


def _delete_collections(app, attributes):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_attributes={"movies": {f"mov-library_movies-attribute_{key}": value for key, value in attributes.items()}},
        )
    operations = libraries_section["libraries"]["Movies"].get("operations") or {}
    return operations.get("delete_collections")


@pytest.mark.parametrize(
    ("managed", "configured", "expected"),
    [
        ("", "", {"less": 5}),
        ("managed", "", {"managed": True, "less": 5}),
        ("unmanaged", "", {"managed": False, "less": 5}),
        ("", "configured", {"configured": True, "less": 5}),
        ("", "unconfigured", {"configured": False, "less": 5}),
        ("managed", "unconfigured", {"configured": False, "managed": True, "less": 5}),
    ],
)
def test_dropdown_values_map_to_kometa_states(app, managed, configured, expected):
    result = _delete_collections(
        app,
        {
            "delete_collections_enabled": True,
            "delete_collections_managed": managed,
            "delete_collections_configured": configured,
            "delete_collections_less": "5",
        },
    )

    assert dict(result) == expected


def test_enabled_with_one_match_writes_the_operation(app):
    result = _delete_collections(app, {"delete_collections_enabled": True, "delete_collections_managed": "managed", "delete_collections_configured": ""})

    assert dict(result) == {"managed": True}


@pytest.mark.parametrize(
    "filters",
    [
        {"delete_collections_managed": "managed"},
        {"delete_collections_less": "5"},
        {"delete_collections_configured": "unconfigured", "delete_collections_ignore_empty_smart_collections": True},
    ],
)
def test_disabled_writes_no_operation_whatever_the_filters(app, filters):
    attributes = {"delete_collections_enabled": "false", "delete_collections_managed": "", "delete_collections_configured": "", **filters}

    assert _delete_collections(app, attributes) is None


def test_enabled_with_nothing_set_writes_no_operation(app):
    attributes = {"delete_collections_enabled": True, "delete_collections_managed": "", "delete_collections_configured": ""}

    assert _delete_collections(app, attributes) is None


def test_nothing_set_writes_no_operation(app):
    assert _delete_collections(app, {"delete_collections_managed": "", "delete_collections_configured": ""}) is None


def test_older_saves_keep_the_yaml_they_produced(app):
    # Older saves stored switch values; both off with `less` set wrote false/false.
    result = _delete_collections(
        app,
        {"delete_collections_managed": False, "delete_collections_configured": "false", "delete_collections_less": "3"},
    )

    assert dict(result) == {"configured": False, "managed": False, "less": 3}


def test_older_saves_with_a_switch_on_keep_the_yaml_they_produced(app):
    result = _delete_collections(app, {"delete_collections_managed": True, "delete_collections_configured": False})

    assert dict(result) == {"configured": False, "managed": True}


def test_older_saves_with_everything_off_stay_disabled(app):
    # The switch's hidden input stored false on every saved library.
    assert _delete_collections(app, {"delete_collections_managed": "false", "delete_collections_configured": False}) is None


def test_resolver_returns_dropdown_values_for_older_saves():
    stored = {"delete_collections_managed": "true", "delete_collections_configured": False, "delete_collections_less": None}

    assert resolve_delete_collections_matches(stored.get) == {"enabled": "enabled", "configured": "unconfigured", "managed": "managed"}


@pytest.mark.parametrize(
    ("raw", "expected_managed", "expected_configured"),
    [
        ({"managed": True, "configured": False}, "managed", "unconfigured"),
        ({"managed": False, "configured": True}, "unmanaged", "configured"),
        ({"managed": None, "configured": None}, "", ""),
    ],
)
def test_import_maps_kometa_values_to_dropdown_values(raw, expected_managed, expected_configured):
    payload, report = importer.prepare_import_payload(
        {"libraries": {"Movies": {"operations": {"delete_collections": {**raw, "less": 2}}}}},
        {"Movies"},
        set(),
    )

    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_delete_collections_managed"] == expected_managed
    assert libraries["mov-library_movies-attribute_delete_collections_configured"] == expected_configured
    assert libraries["mov-library_movies-attribute_delete_collections_less"] == 2
    assert libraries["mov-library_movies-attribute_delete_collections_enabled"] is True


def _render_section(app, libraries_data):
    from modules import helpers

    section = next(s for s in helpers.load_quickstart_config("quickstart_attributes.json")["sections"] if s["prefix"] == "delete_collections")
    with app.test_request_context():
        macros = app.jinja_env.get_template("partials/_macros.html").module
        return str(
            macros.toggle_with_number_section(
                {"id": "mov-library_movies"},
                {"libraries": libraries_data},
                section["prefix"],
                section["title"],
                section["wiki"],
                section["description"],
                section["toggles"],
                section["number_input"],
                selects=section["selects"],
                enable_toggle=section["enable_toggle"],
                tip=section["tip"],
                tooltip_variant=section["tooltip_variant"],
                container_class=section["container_class"],
            )
        )


def test_form_renders_dropdowns_with_the_unset_option_selected_by_default(app):
    html = _render_section(app, {})

    assert '<select class="form-select" id="mov-library_movies-attribute_delete_collections_managed"' in html
    assert '<select class="form-select" id="mov-library_movies-attribute_delete_collections_configured"' in html
    assert 'type="checkbox"\n                                    id="mov-library_movies-attribute_delete_collections_managed"' not in html
    assert html.count('<option value="" selected>Not set') == 2
    assert ">Managed\n" in html and ">Unmanaged\n" in html
    assert ">Configured\n" in html and ">Unconfigured\n" in html


def test_form_ends_with_the_match_all_tip(app):
    html = _render_section(app, {})

    tip = html.index("<b>Read this Tip:</b>")
    assert tip > html.index('id="mov-library_movies-attribute_delete_collections_ignore_empty_smart_collections"')
    assert "Collections must match all attributes to be deleted." in html[tip:]
    assert "inert" not in html[html.rindex("<p", 0, tip) : tip]
    assert 'id="mov-library_movies-attribute_delete_collections_ignore_empty_smart_collections"' in html


def _filters_tag(html):
    start = html.index("<div data-section-enable-filters")
    return html[start : html.index(">", start) + 1]


def _warning_tag(html):
    start = html.index('<div class="alert alert-warning')
    return html[start : html.index(">", start) + 1]


def _enable_toggle_tag(html):
    start = html.index('id="mov-library_movies-attribute_delete_collections_enabled"')
    start = html.rindex("<input", 0, start)
    return html[start : html.index(">", start) + 1]


def test_form_puts_the_enable_toggle_first_and_off_by_default(app):
    html = _render_section(app, {})

    enable = html.index('id="mov-library_movies-attribute_delete_collections_enabled"')
    assert enable < html.index('id="mov-library_movies-attribute_delete_collections_managed"')
    assert 'type="checkbox"' in _enable_toggle_tag(html)
    assert "checked" not in _enable_toggle_tag(html)
    assert "Enable Delete Collections" in html
    assert "inert" in _filters_tag(html)
    assert "opacity-50" in _filters_tag(html)
    assert "d-none" in _warning_tag(html)


def test_form_warns_when_enabled_with_no_filter(app):
    html = _render_section(app, {"mov-library_movies-attribute_delete_collections_enabled": "true"})

    assert "checked" in _enable_toggle_tag(html)
    assert "inert" not in _filters_tag(html)
    assert "d-none" not in _warning_tag(html)


def test_form_hides_the_warning_when_a_filter_is_set(app):
    html = _render_section(
        app,
        {"mov-library_movies-attribute_delete_collections_enabled": "true", "mov-library_movies-attribute_delete_collections_less": 3},
    )

    assert "d-none" in _warning_tag(html)


def test_form_shows_older_saves_as_the_matching_dropdown_value(app):
    html = _render_section(
        app,
        {
            "mov-library_movies-attribute_delete_collections_managed": "false",
            "mov-library_movies-attribute_delete_collections_configured": True,
            "mov-library_movies-attribute_delete_collections_less": 4,
        },
    )

    assert '<option value="unmanaged" selected>' in html
    assert '<option value="configured" selected>' in html
    assert "checked" in _enable_toggle_tag(html)
    assert "inert" not in _filters_tag(html)


def test_older_imports_with_one_match_field_missing_keep_the_yaml_they_produced(app):
    # The old importer stored only the keys in the YAML, and the old builder
    # wrote a missing match field as false.
    result = _delete_collections(app, {"delete_collections_managed": True})

    assert dict(result) == {"configured": False, "managed": True}


def test_older_imports_with_only_less_keep_the_yaml_they_produced(app):
    result = _delete_collections(app, {"delete_collections_less": 2})

    assert dict(result) == {"configured": False, "managed": False, "less": 2}


def test_import_stores_any_collection_for_a_match_field_absent_from_the_yaml(app):
    payload, report = importer.prepare_import_payload(
        {"libraries": {"Movies": {"operations": {"delete_collections": {"managed": True, "less": 2}}}}},
        {"Movies"},
        set(),
    )
    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_delete_collections_configured"] == ""

    attributes = {key.removeprefix("mov-library_movies-attribute_"): value for key, value in libraries.items() if key.startswith("mov-library_movies-attribute_")}
    assert dict(_delete_collections(app, attributes)) == {"managed": True, "less": 2}
