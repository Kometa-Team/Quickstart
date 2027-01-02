import json
import re
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from modules import helpers, persistence

# Language codes recognized as `weight_<code>` overlay-source ordering keys.
# Hoisted out of prepare_import_payload's ~95-line nested comprehension --
# this is data, not logic, and belongs at module scope where it's easy to
# review and doesn't rebuild on every import call.
LANGUAGE_WEIGHT_TEMPLATE_KEYS: frozenset[str] = frozenset(
    f"weight_{key}"
    for key in (
        "en",
        "de",
        "fr",
        "es",
        "pt",
        "ja",
        "ko",
        "zh",
        "da",
        "ru",
        "it",
        "hi",
        "te",
        "fa",
        "th",
        "nl",
        "no",
        "is",
        "sv",
        "tr",
        "pl",
        "cs",
        "uk",
        "hu",
        "ar",
        "bg",
        "bn",
        "bs",
        "ca",
        "cy",
        "el",
        "et",
        "eu",
        "fi",
        "tl",
        "fil",
        "gl",
        "he",
        "hr",
        "id",
        "ka",
        "kk",
        "kn",
        "la",
        "lt",
        "lv",
        "mk",
        "ml",
        "mr",
        "ms",
        "nb",
        "nn",
        "pa",
        "ro",
        "sk",
        "sl",
        "sq",
        "sr",
        "so",
        "sw",
        "ta",
        "ur",
        "ay",
        "ga",
        "li",
        "kh",
        "vi",
        "mn",
        "af",
        "bm",
        "ln",
        "wo",
        "lo",
        "myn",
        "iu",
        "rom",
        "am",
        "su",
        "zu",
        "lb",
        "mos",
    )
)


def sanitize_config_name(raw_name: str | None) -> str:
    if not isinstance(raw_name, str):
        return ""
    return re.sub(r"[^a-z0-9_]", "", raw_name.strip().lower())


def _dealias_yaml_value(value: Any, active_ids: set[int] | None = None) -> Any:
    """Clone parsed YAML values so aliases cannot share mutable objects.

    ruamel resolves anchors and merge keys for us, but plain aliases can still
    point at the same Python dict/list.  Import normalization mutates nested
    values in a few places, so each occurrence needs an independent object.
    """
    if active_ids is None:
        active_ids = set()
    if isinstance(value, dict):
        value_id = id(value)
        if value_id in active_ids:
            raise ValueError("Recursive YAML aliases are not supported.")
        active_ids.add(value_id)
        try:
            return {_dealias_yaml_value(key, active_ids): _dealias_yaml_value(item, active_ids) for key, item in value.items()}
        finally:
            active_ids.remove(value_id)
    if isinstance(value, list):
        value_id = id(value)
        if value_id in active_ids:
            raise ValueError("Recursive YAML aliases are not supported.")
        active_ids.add(value_id)
        try:
            return [_dealias_yaml_value(item, active_ids) for item in value]
        finally:
            active_ids.remove(value_id)
    if isinstance(value, tuple):
        value_id = id(value)
        if value_id in active_ids:
            raise ValueError("Recursive YAML aliases are not supported.")
        active_ids.add(value_id)
        try:
            return tuple(_dealias_yaml_value(item, active_ids) for item in value)
        finally:
            active_ids.remove(value_id)
    return value


def load_yaml_config(raw_text: str) -> dict:
    yaml = YAML(typ="safe", pure=True)
    try:
        loaded = yaml.load(raw_text)
        loaded = _dealias_yaml_value(loaded)
    except (ValueError, YAMLError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


class ImportReport:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.counts = {"imported": 0, "unmapped": 0, "skipped": 0}

    def add(self, status: str, path: str, reason: str | None = None) -> None:
        if status not in self.counts:
            status = "skipped"
        suffix = f" :: {reason}" if reason else ""
        self.lines.append(f"{status}: {path}{suffix}")
        self.counts[status] += 1

    def summary(self) -> dict[str, int]:
        return dict(self.counts)


# YAML report-annotation helpers moved to modules/importer_yaml_annotation.py.
# Re-exported here because external callers (import_config_routes,
# tests/test_importer_edge_cases) reach them through `importer.X`, and
# tests/test_template_gap_analyzer monkeypatches `importer._parse_report_details`.
from modules.importer_yaml_annotation import (  # noqa: E402
    _append_status_annotation,  # noqa: F401 (kept for test monkeypatch surface)
    _build_prefix_flags,  # noqa: F401 (kept for test monkeypatch surface)
    _format_report_status,  # noqa: F401 (kept for test monkeypatch surface)
    _lookup_report_reason,  # noqa: F401 (kept for test monkeypatch surface)
    _parse_mapping_key,  # noqa: F401 (kept for test monkeypatch surface)
    _parse_report_details,  # noqa: F401 (monkeypatched by tests/test_template_gap_analyzer)
    _parse_report_statuses,  # noqa: F401 (kept for test monkeypatch surface)
    _split_inline_comment,  # noqa: F401 (kept for test monkeypatch surface)
    _status_from_flags,  # noqa: F401 (kept for test monkeypatch surface)
    annotate_yaml_with_report,  # noqa: F401 (public API, called as importer.annotate_yaml_with_report)
)

# Library-type inference + collection/overlay index builders moved to
# modules/importer_library_types.py.  Re-exported here because
# blueprints/import_config_routes.py calls `importer.build_library_type_plan`
# and the mega prepare_import_payload (which stayed in this module)
# still calls `_build_collection_index` / `_build_overlay_index`.
from modules.importer_library_types import (  # noqa: E402
    _build_collection_index,  # noqa: F401 (used below by prepare_import_payload)
    _build_overlay_index,  # noqa: F401 (used below by prepare_import_payload)
    _normalize_library_type,  # noqa: F401 (kept accessible via importer._normalize_library_type)
    _resolve_collection_id,  # noqa: F401 (kept accessible via importer._resolve_collection_id)
    _resolve_overlay_id,  # noqa: F401 (kept accessible via importer._resolve_overlay_id)
    build_library_type_plan,  # noqa: F401 (public API, called as importer.build_library_type_plan)
    infer_library_types,  # noqa: F401 (public API, called as importer.infer_library_types)
    normalize_library_type,  # noqa: F401 (public API, called as importer.normalize_library_type)
)

# Value-coercion and serialization helpers moved to
# modules/importer_value_coercion.py.  Re-exported here because
# prepare_import_payload (which stayed in this module) calls all of them,
# and tests/test_importer_edge_cases monkeypatches importer._coerce_import_bool.
from modules.importer_value_coercion import (  # noqa: E402
    _coerce_import_bool,  # noqa: F401 (regression-guarded by tests/test_importer_edge_cases)
    _coerce_import_bool_text,  # noqa: F401 (kept accessible via importer._coerce_import_bool_text)
    _coerce_import_int,  # noqa: F401 (kept accessible via importer._coerce_import_int)
    _coerce_import_string_list,  # noqa: F401 (kept accessible via importer._coerce_import_string_list)
    _collect_dynamic_child_field_specs,  # noqa: F401 (kept accessible via importer._collect_dynamic_child_field_specs)
    _collect_overlay_source_override_keys,  # noqa: F401 (kept accessible via importer._collect_overlay_source_override_keys)
    _collect_template_keys,  # noqa: F401 (kept accessible via importer._collect_template_keys)
    _has_template_string_list_values,  # noqa: F401 (kept accessible via importer._has_template_string_list_values)
    _serialize_dynamic_child_mapping_value,  # noqa: F401 (kept accessible via importer._serialize_dynamic_child_mapping_value)
    _serialize_playlist_import_value,  # noqa: F401 (kept accessible via importer._serialize_playlist_import_value)
)

# Library-operation dispatch handlers moved to modules/importer_operations.py.
# Imported as a module (not name-by-name) because the call sites inside
# prepare_import_payload pass kwargs and the `importer_operations.` prefix
# makes it obvious these are the operation-handler cluster.
from modules import importer_operations  # noqa: E402

# Playlist section parser moved to modules/importer_playlists.py.
# Both PLAYLIST_*_IMPORT_FIELDS constants are re-exported here because:
#   * scripts/analyze_uploaded_template_gaps.py reads them as
#     importer.PLAYLIST_SHARED_IMPORT_FIELDS / importer.PLAYLIST_KEYED_IMPORT_FIELDS
#     (guarded by tests/test_template_gap_analyzer)
#   * The libraries block downstream still uses PLAYLIST_SHARED_IMPORT_FIELDS
#     for one type-check on playlist template values.
from modules import importer_playlists  # noqa: E402
from modules.importer_playlists import (  # noqa: E402
    PLAYLIST_KEYED_IMPORT_FIELDS,  # noqa: F401 (scripts/analyze_uploaded_template_gaps.py)
    PLAYLIST_SHARED_IMPORT_FIELDS,  # noqa: F401 (used by libraries block below + scripts)
)

# Top-level "simple section" handling (apprise, plex, tmdb, ...) moved to
# modules/importer_simple_sections.py.  SIMPLE_SECTIONS is re-imported here
# because the end-of-function unknown-key sweep still uses it to decide
# which config keys count as "handled" vs. "not supported".
from modules import importer_simple_sections  # noqa: E402
from modules.importer_simple_sections import (  # noqa: E402
    SIMPLE_SECTIONS,  # noqa: F401 (used by tail unknown-key sweep in prepare_import_payload)
)

# Per-library collection_files handling moved to modules/importer_collections.py.
# Imported as a module (not name-by-name) because the call site inside
# prepare_import_payload passes kwargs and the `importer_collections.` prefix
# makes it obvious this is the collection-processing pipeline.
from modules import importer_collections  # noqa: E402

# Per-library overlay_files handling moved to modules/importer_overlays.py.
# Same import pattern as importer_collections -- module-level import so the
# call site inside prepare_import_payload reads as importer_overlays.process_*.
from modules import importer_overlays  # noqa: E402

# Per-library metadata_files handling moved to modules/importer_metadata.py.
# Same module-level import pattern as importer_collections.
from modules import importer_metadata  # noqa: E402

# Per-library settings block handling moved to modules/importer_library_settings.py.
# Handles asset_directory (list/multiline-string -> stripped list) and
# prioritize_assets (restricted bool coercion) -- everything else in
# settings: is currently marked unmapped.
from modules import importer_library_settings  # noqa: E402

# Per-library service-override (radarr / sonarr) handling moved to
# modules/importer_services.py.  The two field-map dicts are the canonical
# definitions and re-exported here so external tooling that imports them
# by name (importer.LIBRARY_RADARR_IMPORT_FIELDS etc.) keeps working.
from modules import importer_services  # noqa: E402
from modules.importer_services import (  # noqa: E402
    LIBRARY_RADARR_IMPORT_FIELDS,  # noqa: F401 (re-export for backward compat)
    LIBRARY_SONARR_IMPORT_FIELDS,  # noqa: F401 (re-export for backward compat)
)


def _build_attribute_sets(
    attribute_config: dict,
) -> tuple[set[str], set[str], dict[str, str], set[str], dict[str, dict], dict[str, dict]]:
    template_var_keys = set()
    simple_attribute_keys = set()
    top_level_map: dict[str, str] = {}
    special_template_vars = {
        "placeholder_imdb_id",
        "placeholder_tmdb_movie",
        "placeholder_tvdb_show",
        "sep_style",
        "collection_mode",
        "use_separator",
    }
    simple_types = {"boolean_toggle", "select", "text_input", "number"}
    mass_update_defs: dict[str, dict] = {}
    toggle_select_defs: dict[str, dict] = {}

    for section in attribute_config.get("sections", []) if isinstance(attribute_config, dict) else []:
        if not isinstance(section, dict):
            continue
        prefix = section.get("prefix")
        if not prefix:
            continue
        yml_location = section.get("yml_location")
        if yml_location == "template_variables":
            template_var_keys.add(str(prefix))
        elif yml_location == "top_level":
            alias = str(prefix).replace("top_level_", "", 1)
            top_level_map[alias] = str(prefix)
        elif yml_location == "attribute":
            section_type = section.get("type")
            if section_type in simple_types:
                simple_attribute_keys.add(str(prefix))
            elif section_type == "mass_update":
                sources = set()
                raw_sources = section.get("sources")
                if isinstance(raw_sources, list):
                    for source in raw_sources:
                        if isinstance(source, list) and source:
                            sources.add(str(source[0]))
                existing = mass_update_defs.setdefault(
                    str(prefix),
                    {
                        "sources": set(),
                        "has_custom_string": bool(section.get("has_custom_string")),
                        "custom_string_behavior": section.get("custom_string_behavior") or "string",
                    },
                )
                existing["sources"].update(sources)
            elif section_type == "toggle_with_select":
                select_input = section.get("select_input") or {}
                select_key = select_input.get("key")
                select_options = set()
                raw_options = select_input.get("options")
                if isinstance(raw_options, list):
                    for option in raw_options:
                        if isinstance(option, list) and option:
                            value = str(option[0]).strip()
                            if value:
                                select_options.add(value)
                toggle_keys = {str(toggle.get("key")) for toggle in section.get("toggles", []) if isinstance(toggle, dict) and toggle.get("key")}
                existing = toggle_select_defs.setdefault(
                    str(prefix),
                    {"select_key": select_key, "toggle_keys": set(), "select_options": set()},
                )
                if select_key:
                    existing["select_key"] = select_key
                existing["toggle_keys"].update(toggle_keys)
                existing["select_options"].update(select_options)
    return (
        template_var_keys,
        simple_attribute_keys,
        top_level_map,
        special_template_vars,
        mass_update_defs,
        toggle_select_defs,
    )


def media_server_keys(config_data: dict) -> list[str]:
    """Return the media server settings Quickstart cannot keep; importing them would retarget libraries to Plex."""
    found = ["media_servers"] if "media_servers" in config_data else []
    libraries = config_data.get("libraries")
    if isinstance(libraries, dict):
        for name, library in libraries.items():
            if isinstance(library, dict):
                found += [f"libraries.{name}.{key}" for key in ("server", "servers", "library_name", "plex") if key in library]
    return found


def media_server_refusal(keys: list[str]) -> str:
    shown = ", ".join(keys[:5]) + (f" and {len(keys) - 5} more" if len(keys) > 5 else "")
    return f"Nothing was imported. Quickstart supports one Plex server only, and this config uses settings it would lose: {shown}."


def prepare_import_payload(
    config_data: dict,
    plex_movie_names: set[str],
    plex_show_names: set[str],
    library_type_overrides: dict | None = None,
) -> tuple[dict[str, dict], ImportReport]:
    report = ImportReport()
    payload: dict[str, dict] = {}

    collection_config = helpers.load_quickstart_config("quickstart_collections.json") or []
    overlay_config = helpers.load_quickstart_overlay_config() or []
    attribute_config = helpers.load_quickstart_config("quickstart_attributes.json") or {}
    inferred_types, _ = infer_library_types(config_data)

    collection_by_id, collection_by_alias = _build_collection_index(collection_config)
    overlay_by_id, overlay_by_alias, overlay_radio = _build_overlay_index(overlay_config)
    (
        template_vars,
        simple_attrs,
        top_level_map,
        special_template_vars,
        mass_update_defs,
        toggle_select_defs,
    ) = _build_attribute_sets(attribute_config)

    _playlist_state = importer_playlists.parse_playlist_config(config_data, report)
    playlist_libraries = _playlist_state.libraries
    playlist_file_entries = _playlist_state.file_entries
    playlist_template_field_values = _playlist_state.template_field_values
    playlist_keyed_template_field_values = _playlist_state.keyed_template_field_values

    importer_simple_sections.process_simple_sections(config_data, payload=payload, report=report)

    # Build a name→Plex-ID reverse map from stored data so imported library
    # keys use the real Plex section ID rather than a normalised name slug.
    try:
        _id_map = persistence.get_library_names()  # {plex_id_str: display_name}
    except Exception:
        _id_map = {}
    _name_to_plex_id = {v: k for k, v in _id_map.items()}  # {display_name: plex_id_str}

    libraries_payload = config_data.get("libraries")
    if isinstance(libraries_payload, dict):
        libraries_data: dict[str, Any] = {}
        existing_ids: set[str] = set()
        matched_playlist_libraries: set[str] = set()

        for lib_name, lib_cfg in libraries_payload.items():
            if not isinstance(lib_cfg, dict):
                report.add("unmapped", f"libraries.{lib_name}", "Unsupported library entry.")
                continue

            override = None
            if library_type_overrides and str(lib_name) in library_type_overrides:
                override = library_type_overrides.get(str(lib_name))
            override_prefix, override_default = _normalize_library_type(override)

            name = str(lib_name)
            resolved_name = name
            if name in plex_movie_names:
                lib_type = "mov"
                builder_default = "movie"
            elif name in plex_show_names:
                lib_type = "sho"
                builder_default = "show"
            elif override_prefix and override_default:
                lib_type = override_prefix
                builder_default = override_default
            else:
                inferred = inferred_types.get(name)
                if inferred == "movie":
                    lib_type = "mov"
                    builder_default = "movie"
                elif inferred == "show":
                    lib_type = "sho"
                    builder_default = "show"
                else:
                    report.add("unmapped", f"libraries.{lib_name}", "Library type could not be determined.")
                    continue

            plex_id = _name_to_plex_id.get(name) or _name_to_plex_id.get(resolved_name)
            lib_id = f"{lib_type}-library_{plex_id}" if plex_id else f"{lib_type}-library_{helpers.normalize_id(name, existing_ids)}"
            libraries_data[f"{lib_id}-library"] = resolved_name
            report.add("imported", f"libraries.{lib_name}.library")
            playlist_names_for_library = {name, resolved_name}
            matched_names = playlist_libraries.intersection(playlist_names_for_library)
            if matched_names:
                libraries_data[f"{lib_id}-playlist"] = "true"
                matched_playlist_libraries.update(matched_names)
                report.add("imported", f"libraries.{lib_name}.playlist_files")

            # Top-level values
            for yaml_key, field_prefix in top_level_map.items():
                if yaml_key in lib_cfg:
                    value = lib_cfg.get(yaml_key)
                    if yaml_key in ("reset_overlays", "replace_overlaid_posters") and value is not None:
                        # The select stores one string; "plex" is Kometa's alias for "server".
                        sources = value if isinstance(value, list) else [value]
                        value = ",".join("server" if source == "plex" else str(source) for source in sources)
                    libraries_data[f"{lib_id}-{field_prefix}"] = value
                    report.add("imported", f"libraries.{lib_name}.{yaml_key}")

            # Library template variables
            lib_template_vars = lib_cfg.get("template_variables")
            if isinstance(lib_template_vars, dict):
                for key, value in lib_template_vars.items():
                    if key in template_vars or key in special_template_vars or key.startswith("seerr_"):
                        if key in {"placeholder_imdb_id", "placeholder_tmdb_movie", "placeholder_tvdb_show"}:
                            name = f"{lib_id}-attribute_template_variables[{key}]"
                            libraries_data[name] = value
                        elif key == "sep_style":
                            name = f"{lib_id}-template_variables[{key}]"
                            libraries_data[name] = value
                            libraries_data[f"{lib_id}-template_variables[use_separator]"] = value
                        else:
                            name = f"{lib_id}-template_variables[{key}]"
                            libraries_data[name] = value
                        report.add("imported", f"libraries.{lib_name}.template_variables.{key}")
                    else:
                        report.add(
                            "unmapped",
                            f"libraries.{lib_name}.template_variables.{key}",
                            "Template variable not available in Quickstart.",
                        )
            elif lib_template_vars is not None:
                report.add("unmapped", f"libraries.{lib_name}.template_variables", "Unsupported template_variables format.")

            importer_collections.process_collection_files(
                lib_id,
                str(lib_name),
                lib_cfg,
                libraries_data=libraries_data,
                report=report,
                collection_by_id=collection_by_id,
                collection_by_alias=collection_by_alias,
            )

            importer_overlays.process_overlay_files(
                lib_id,
                str(lib_name),
                lib_cfg,
                builder_default,
                libraries_data=libraries_data,
                report=report,
                overlay_by_id=overlay_by_id,
                overlay_by_alias=overlay_by_alias,
                overlay_radio=overlay_radio,
                language_weight_template_keys=LANGUAGE_WEIGHT_TEMPLATE_KEYS,
            )

            importer_metadata.process_metadata_files(
                lib_id,
                str(lib_name),
                lib_cfg,
                libraries_data=libraries_data,
                report=report,
            )

            importer_library_settings.process_library_settings(
                lib_id,
                str(lib_name),
                lib_cfg,
                libraries_data=libraries_data,
                report=report,
            )

            importer_services.process_service_overrides(
                lib_id,
                str(lib_name),
                lib_cfg,
                libraries_data=libraries_data,
                report=report,
            )

            importer_operations.process_operations_block(
                lib_id,
                str(lib_name),
                lib_cfg,
                libraries_data=libraries_data,
                report=report,
                simple_attrs=simple_attrs,
                mass_update_defs=mass_update_defs,
                toggle_select_defs=toggle_select_defs,
            )

            handled_keys = {"collection_files", "overlay_files", "metadata_files", "template_variables", "settings", "operations", "radarr", "sonarr", "seerr"}
            handled_keys.update(top_level_map.keys())
            for key in lib_cfg.keys():
                if key in handled_keys:
                    continue
                report.add(
                    "unmapped",
                    f"libraries.{lib_name}.{key}",
                    "Field not supported for import.",
                )

        for key, value in playlist_template_field_values.items():
            hidden_name = f"playlist-template_variables[{key}]"
            if key in {"sync_to_users", "exclude_users"}:
                libraries_data[hidden_name] = ", ".join(str(item).strip() for item in value if str(item).strip())
            elif PLAYLIST_SHARED_IMPORT_FIELDS.get(key) == "string_list":
                libraries_data[hidden_name] = json.dumps(value, ensure_ascii=True)
            else:
                libraries_data[hidden_name] = value
        for prefix, mapping in playlist_keyed_template_field_values.items():
            canonical_prefix = "exclude_users_" if prefix == "exclude_user_" else prefix
            if mapping:
                libraries_data[f"playlist-template_variables[{canonical_prefix}]"] = json.dumps(mapping, ensure_ascii=True)
        if playlist_file_entries:
            libraries_data["playlist_files_entries"] = json.dumps(playlist_file_entries, ensure_ascii=True)

        if libraries_data:
            payload["libraries"] = {"libraries": libraries_data}
            for playlist_library in sorted(playlist_libraries - matched_playlist_libraries):
                report.add(
                    "unmapped",
                    f"playlist_files.libraries.{playlist_library}",
                    "No matching imported library found.",
                )
        else:
            report.add("unmapped", "libraries", "No importable libraries found.")

    elif libraries_payload is not None:
        report.add("unmapped", "libraries", "Unsupported libraries format.")
    elif playlist_libraries:
        report.add("unmapped", "playlist_files", "Playlist selections are imported through Libraries; no importable libraries were found.")

    for key in config_data.keys():
        if key in SIMPLE_SECTIONS or key == "libraries":
            continue
        report.add("unmapped", str(key), "Section not supported in Quickstart.")

    return payload, report
