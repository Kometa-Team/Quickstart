"""Delete Collections: form, save, YAML and import, per library type.

Kometa reads `managed` / `configured` as three states: `true`, `false`, or no
key (no filter). The UI shows each as a dropdown behind an enable toggle.

The movie and show contracts below are written out separately on purpose.
Kometa may give one type an option the other lacks, so neither contract is
derived from the other. Values go through the real save route: it stores "" as
None, and the browser leaves default-valued fields out of the payload.
"""

import itertools
import json
from html.parser import HTMLParser
from pathlib import Path

import pytest

from modules import database, importer, output
from modules.helpers import load_quickstart_config
from modules.output_libraries_data import extract_libraries_bundle

# Each option maps the submitted form value to the YAML it writes.
MOVIE = {
    "prefix": "mov-library_test",
    "name": "Movies",
    "media_type": "movie",
    "template": "partials/_movie_attributes.html",
    "fields": {
        "managed": {"": {}, "managed": {"managed": True}, "unmanaged": {"managed": False}},
        "configured": {"": {}, "configured": {"configured": True}, "unconfigured": {"configured": False}},
        "less": {"": {}, "5": {"less": 5}, "all": {"less": "all"}},
        "ignore_empty_smart_collections": {"false": {}, "true": {"ignore_empty_smart_collections": True}},
    },
    "controls": {"enabled": "checkbox", "managed": "select", "configured": "select", "less": "text", "ignore_empty_smart_collections": "checkbox"},
    # YAML values accepted on import, and the YAML written back. ABSENT leaves the key out.
    "yaml": {
        "managed": [None, True, False],
        "configured": [None, True, False],
        "less": [2],
        "ignore_empty_smart_collections": [True, False],
    },
}

SHOW = {
    "prefix": "sho-library_test",
    "name": "TV Shows",
    "media_type": "show",
    "template": "partials/_show_attributes.html",
    "fields": {
        "managed": {"": {}, "managed": {"managed": True}, "unmanaged": {"managed": False}},
        "configured": {"": {}, "configured": {"configured": True}, "unconfigured": {"configured": False}},
        "less": {"": {}, "5": {"less": 5}, "all": {"less": "all"}},
        "ignore_empty_smart_collections": {"false": {}, "true": {"ignore_empty_smart_collections": True}},
    },
    "controls": {"enabled": "checkbox", "managed": "select", "configured": "select", "less": "text", "ignore_empty_smart_collections": "checkbox"},
    "yaml": {
        "managed": [None, True, False],
        "configured": [None, True, False],
        "less": [2],
        "ignore_empty_smart_collections": [True, False],
    },
}

ABSENT = object()

both_types = pytest.mark.parametrize("contract", [MOVIE, SHOW], ids=["movie", "show"])


def _key(contract, field):
    return f"{contract['prefix']}-attribute_delete_collections_{field}"


def _combinations(options):
    names = list(options)
    return [dict(zip(names, values)) for values in itertools.product(*options.values())]


def _form_combinations(contract):
    return _combinations({field: list(values) for field, values in contract["fields"].items()})


def _expected_yaml(contract, values):
    expected = {}
    for field, value in values.items():
        expected.update(contract["fields"][field][value])
    if expected:
        expected["ignore_empty_smart_collections"] = values["ignore_empty_smart_collections"] == "true"
    return expected


def _operation(app, contract, stored):
    """Build YAML from stored values the way the final config does."""
    with app.test_request_context():
        bundle = extract_libraries_bundle({f"{contract['prefix']}-library": contract["name"], **stored})
        section = output.build_libraries_section(**bundle.to_section_kwargs())
    operations = section["libraries"][contract["name"]].get("operations") or {}
    operation = operations.get("delete_collections")
    return None if operation is None else dict(operation)


def _payload(contract, enabled, values, transport):
    """Form values as the browser sends them.

    Autosave (json) omits fields at their default, except the enable toggle;
    tests/js/sectionEnable.test.js covers that rule. The full page form sends
    every field.
    """
    defaults = {"managed": "", "configured": "", "less": "", "ignore_empty_smart_collections": "false"}
    payload = {f"{contract['prefix']}-library": contract["name"], _key(contract, "enabled"): "true" if enabled else "false"}
    for field, value in values.items():
        if transport == "form" or value != defaults[field]:
            payload[_key(contract, field)] = value
    return payload


def _save(client, contract, payload, transport):
    config_name = f"delete_collections_{contract['media_type']}_{transport}"
    with client.session_transaction() as session:
        session["config_name"] = config_name
    response = client.post(f"/autosave_library/{contract['prefix']}", **({"json": payload} if transport == "json" else {"data": payload}))
    assert response.status_code == 200, response.json
    assert response.json["success"] is True
    return database.retrieve_section_data(config_name, "libraries")[2]["libraries"]


class _Form(HTMLParser):
    """Delete Collections controls: field -> kind, options, selected value, order."""

    def __init__(self, contract, html):
        super().__init__()
        self._prefix = _key(contract, "")
        self._select = None
        self.controls = {}
        self.options = {}
        self.values = {}
        self.filters = None
        self.warning = None
        self.feed(html)

    def _field(self, attrs):
        name = attrs.get("name") or ""
        return name[len(self._prefix) :] if name.startswith(self._prefix) else None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-section-enable-filters" in attrs:
            self.filters = attrs
        if "data-section-enable-warning" in attrs:
            self.warning = attrs
        field = self._field(attrs)
        if tag == "select" and field:
            self._select = field
            self.controls[field] = "select"
            self.options[field] = []
            self.values[field] = ""
        elif tag == "option" and self._select:
            self.options[self._select].append(attrs.get("value"))
            if "selected" in attrs:
                self.values[self._select] = attrs.get("value")
        elif tag == "input" and field and attrs.get("type") != "hidden":
            self.controls[field] = attrs["type"]
            self.values[field] = ("true" if "checked" in attrs else "false") if attrs["type"] == "checkbox" else attrs.get("value", "")

    def handle_endtag(self, tag):
        if tag == "select":
            self._select = None

    @property
    def greyed_out(self):
        return "inert" in self.filters and "opacity-50" in (self.filters.get("class") or "")

    @property
    def warns(self):
        return "d-none" not in self.warning["class"]


def _render(app, contract, stored):
    sections = [s for s in load_quickstart_config("quickstart_attributes.json")["sections"] if s["prefix"] == "delete_collections"]
    with app.test_request_context():
        return app.jinja_env.get_template(contract["template"]).render(
            library={"id": contract["prefix"], "name": contract["name"], "type": contract["media_type"]},
            data={"libraries": stored},
            attribute_config={"sections": sections},
            version_info={},
            telemetry={},
        )


# --- every option, through the real save ------------------------------------


@both_types
@pytest.mark.parametrize("transport", ["json", "form"])
@pytest.mark.parametrize("enabled", [True, False], ids=["on", "off"])
def test_every_combination_saves_writes_yaml_and_reloads(client, app, isolated_config_dir, contract, transport, enabled):
    for values in _form_combinations(contract):
        stored = _save(client, contract, _payload(contract, enabled, values, transport), transport)

        expected = _expected_yaml(contract, values) if enabled else {}
        assert _operation(app, contract, stored) == (expected or None), values

        form = _Form(contract, _render(app, contract, stored))
        assert form.values == {"enabled": "true" if enabled else "false", **values}, values
        assert form.greyed_out is not enabled, values
        has_filter = any(values[field] for field in ("managed", "configured", "less"))
        assert form.warns is (enabled and not has_filter), values


@both_types
def test_turning_the_toggle_off_keeps_the_filters_for_later(client, app, isolated_config_dir, contract):
    values = {"managed": "managed", "configured": "unconfigured", "less": "5", "ignore_empty_smart_collections": "true"}

    off = _save(client, contract, _payload(contract, False, values, "json"), "json")
    assert _operation(app, contract, off) is None
    assert _Form(contract, _render(app, contract, off)).values == {"enabled": "false", **values}

    on = _save(client, contract, _payload(contract, True, values, "json"), "json")
    assert _operation(app, contract, on) == _expected_yaml(contract, values)


@both_types
def test_saving_an_older_record_unchanged_keeps_its_yaml(client, app, isolated_config_dir, contract):
    older = {_key(contract, "managed"): False, _key(contract, "configured"): False, _key(contract, "less"): "3"}
    before = _operation(app, contract, older)
    shown = dict(_Form(contract, _render(app, contract, older)).values)
    assert shown.pop("enabled") == "true"

    stored = _save(client, contract, _payload(contract, True, shown, "json"), "json")

    assert _operation(app, contract, stored) == before == {"configured": False, "managed": False, "less": 3, "ignore_empty_smart_collections": False}


# --- form -------------------------------------------------------------------


@both_types
def test_form_shows_exactly_the_contract_controls_and_options(app, contract):
    form = _Form(contract, _render(app, contract, {}))

    assert form.controls == contract["controls"]
    assert list(form.controls)[0] == "enabled"
    assert form.options == {field: list(contract["fields"][field]) for field, kind in contract["controls"].items() if kind == "select"}
    assert set(form.controls) == {"enabled", *contract["fields"]}


@both_types
def test_new_library_starts_off_with_nothing_set(app, contract):
    form = _Form(contract, _render(app, contract, {}))

    assert form.values == {"enabled": "false", "managed": "", "configured": "", "less": "", "ignore_empty_smart_collections": "false"}
    assert form.greyed_out
    assert not form.warns
    assert _operation(app, contract, {}) is None


@both_types
def test_form_ends_with_the_match_all_tip_outside_the_greyed_out_filters(app, contract):
    html = _render(app, contract, {})

    tip = html.index("<b>Read this Tip:</b>", html.index(_key(contract, "ignore_empty_smart_collections")))
    assert "Collections must match all attributes to be deleted." in html[tip:]
    filters = html[html.index("data-section-enable-filters") : tip]
    assert filters.count("</div>") > filters.count("<div")


@both_types
def test_enable_toggle_carries_the_marker_that_keeps_it_in_the_save(app, contract):
    html = _render(app, contract, {})
    start = html.rindex("<input", 0, html.index(f'id="{_key(contract, "enabled")}"'))

    assert "data-section-enable-toggle" in html[start : html.index(">", start)]


# --- import -----------------------------------------------------------------


def _import(contract, operation):
    names = {"movie": set(), "show": set()}
    names[contract["media_type"]].add(contract["name"])
    payload, report = importer.prepare_import_payload(
        {"libraries": {contract["name"]: {"operations": {"delete_collections": operation}}}},
        names["movie"],
        names["show"],
    )
    libraries = payload.get("libraries", {}).get("libraries", {})
    marker = "-attribute_delete_collections_"
    return {f"{contract['prefix']}{marker}{key.split(marker)[1]}": value for key, value in libraries.items() if marker in key}


@both_types
def test_every_yaml_combination_imports_and_round_trips(app, contract):
    for choice in _combinations({key: [ABSENT, *values] for key, values in contract["yaml"].items()}):
        operation = {key: value for key, value in choice.items() if value is not ABSENT}
        stored = _import(contract, operation)
        if not operation:
            assert stored == {}
            continue

        assert stored[_key(contract, "enabled")] is True, operation
        expected = {key: value for key, value in operation.items() if value is not None}
        ignore = expected.pop("ignore_empty_smart_collections", False)
        if expected or ignore:
            expected["ignore_empty_smart_collections"] = ignore
        assert _operation(app, contract, stored) == (expected or None), operation


# --- records saved before the enable toggle -----------------------------------


def _old_builder(stored):
    """The YAML the previous release wrote for a stored record."""
    configured, managed, ignore = (stored.get(key) in (True, "true") for key in ("configured", "managed", "ignore_empty_smart_collections"))
    less = int(stored["less"]) if stored.get("less") not in (None, "") else None
    if not (configured or managed or ignore or less is not None):
        return None
    result = {"configured": configured, "managed": managed}
    if less is not None:
        result["less"] = less
    result["ignore_empty_smart_collections"] = ignore
    return result


@both_types
def test_every_older_record_keeps_the_yaml_it_produced(app, contract):
    flags = [ABSENT, None, False, True, "false", "true"]
    for choice in _combinations({"managed": flags, "configured": flags, "ignore_empty_smart_collections": flags, "less": [ABSENT, None, "", "3", 3]}):
        record = {key: value for key, value in choice.items() if value is not ABSENT}
        # "" is not a stored match value in older records, so only `less` uses it.
        stored = {_key(contract, key): value for key, value in record.items()}

        expected = _old_builder(record)
        assert _operation(app, contract, stored) == expected, record


@both_types
def test_form_shows_an_older_record_as_what_its_yaml_does(app, contract):
    older = {_key(contract, "managed"): "false", _key(contract, "configured"): True, _key(contract, "less"): 4}
    form = _Form(contract, _render(app, contract, older))

    assert form.values == {"enabled": "true", "managed": "unmanaged", "configured": "configured", "less": "4", "ignore_empty_smart_collections": "false"}
    assert not form.greyed_out


# --- guards against Kometa changes ---------------------------------------------


@both_types
def test_contract_covers_every_option_in_the_kometa_schema(contract):
    schema = json.loads((Path(__file__).parent / "fixtures/schema/config-schema.json").read_text(encoding="utf-8"))
    properties = schema["definitions"]["operations"]["oneOf"][0]["properties"]["delete_collections"]["properties"]

    assert set(contract["fields"]) == set(contract["yaml"]) == set(properties)


@both_types
def test_section_is_defined_once_for_the_library_type(contract):
    sections = load_quickstart_config("quickstart_attributes.json")["sections"]
    matches = [s for s in sections if s["prefix"] == "delete_collections" and contract["media_type"] in s["media_types"]]

    assert len(matches) == 1
