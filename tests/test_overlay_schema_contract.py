import json
from pathlib import Path

import jsonschema
import pytest
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = ROOT / "tests" / "fixtures"

# `config/.schema` and `config/kometa/defaults` are gitignored local caches that the app
# populates at runtime (schema downloads, a real Kometa install). On a fresh checkout
# neither exists, so fall back to the checked-in fixtures to keep this test reproducible.
SCHEMA_PATH = ROOT / "config" / ".schema" / "overlay-schema.json"
if not SCHEMA_PATH.exists():
    SCHEMA_PATH = FIXTURES_ROOT / "schema" / "overlay-schema.json"

OVERLAYS_ROOT = ROOT / "config" / "kometa" / "defaults" / "overlays"
if not OVERLAYS_ROOT.exists():
    OVERLAYS_ROOT = FIXTURES_ROOT / "kometa" / "defaults" / "overlays"


def test_overlay_schema_validates_all_top_level_overlay_defaults():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = jsonschema.Draft7Validator(schema)
    yaml = YAML(typ="safe", pure=True)

    overlay_paths = sorted(OVERLAYS_ROOT.glob("*.yml"))
    assert overlay_paths, f"No top-level overlay defaults found in {OVERLAYS_ROOT}"

    failures = []
    for path in overlay_paths:
        parsed = yaml.load(path.read_text(encoding="utf-8"))
        errors = sorted(
            validator.iter_errors(parsed),
            key=lambda err: (".".join(str(part) for part in err.absolute_path), err.validator, err.message),
        )
        if errors:
            formatted = [f"{'.'.join(str(part) for part in err.absolute_path) or '<root>'}: {err.message}" for err in errors[:10]]
            failures.append(f"{path.name}: " + " | ".join(formatted))

    assert not failures, "\n".join(failures)


@pytest.fixture(scope="module")
def overlay_fixture_validator():
    # Exercise the checked-in schema even when a local download cache exists.
    schema = json.loads((FIXTURES_ROOT / "schema" / "overlay-schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft7Validator.check_schema(schema)
    return jsonschema.Draft7Validator(schema)


@pytest.mark.parametrize("builder", ["library_all", "plex_all"])
@pytest.mark.parametrize("value", [True, False])
def test_overlay_schema_accepts_current_and_legacy_all_builders(overlay_fixture_validator, builder, value):
    document = {"overlays": {"Example": {"overlay": {"name": "Example"}, builder: value}}}
    assert not list(overlay_fixture_validator.iter_errors(document))


@pytest.mark.parametrize("builder", ["library_search", "plex_search"])
@pytest.mark.parametrize(
    "value",
    [
        {"any": {"resolution.regex": "(?i)2160|4k"}, "sort_by": "title.asc", "limit": "all"},
        [{"all": {"year.gte": 2024}, "validate": False}, {"any": {"resolution": "1080"}, "limit": 10}],
    ],
)
def test_overlay_schema_accepts_current_and_legacy_search_builders(overlay_fixture_validator, builder, value):
    document = {"overlays": {"Example": {"overlay": {"name": "Example"}, builder: value}}}
    assert not list(overlay_fixture_validator.iter_errors(document))


@pytest.mark.parametrize("builder", ["library_all", "plex_all"])
@pytest.mark.parametrize("value", ["true", 1, None])
def test_overlay_schema_rejects_nonboolean_all_builders(overlay_fixture_validator, builder, value):
    document = {"overlays": {"Example": {builder: value}}}
    assert list(overlay_fixture_validator.iter_errors(document))


@pytest.mark.parametrize("builder", ["library_search", "plex_search"])
@pytest.mark.parametrize("value", [True, "all", [False], {"all": []}, {"limit": 0}, {"unknown_filter": "value"}])
def test_overlay_schema_rejects_malformed_search_builders(overlay_fixture_validator, builder, value):
    document = {"overlays": {"Example": {builder: value}}}
    assert list(overlay_fixture_validator.iter_errors(document))


@pytest.mark.parametrize("builder", ["library_everything", "library_serach"])
def test_overlay_schema_still_rejects_unknown_overlay_builders(overlay_fixture_validator, builder):
    errors = list(overlay_fixture_validator.iter_errors({"overlays": {"Example": {builder: True}}}))
    assert any(error.validator == "additionalProperties" for error in errors)
