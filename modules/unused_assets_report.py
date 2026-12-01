"""Runtime compatibility for Kometa's unused-assets report operation."""

from flask import has_request_context

from modules import helpers, persistence


def runtime_support():
    if helpers.get_kometa_install_mode() == "external":
        return {"supported": None, "message": "Quickstart cannot inspect an external Kometa runtime. Confirm it supports Unused Assets Report."}
    root = helpers.get_kometa_root_path()
    if not (root / "kometa.py").is_file():
        return {"supported": None, "message": "Install or select a Kometa build with Unused Assets Report support."}
    try:
        config = (root / "modules" / "config.py").read_text(encoding="utf-8-sig")
        operations = (root / "modules" / "operations.py").read_text(encoding="utf-8-sig")
        supported = "unused_assets_report" in config and "run_unused_assets_report" in operations and (root / "modules" / "asset_audit.py").is_file()
    except OSError:
        supported = False
    return {"supported": supported, "message": "" if supported else "Update Kometa to a build with Unused Assets Report support. Saved settings are preserved."}


def configuration_errors(config, libraries):
    entries = config.get("libraries", {}) if isinstance(config, dict) else {}
    if not isinstance(entries, dict):
        return []
    support = None
    errors = []
    library_names = persistence.get_library_names("010-plex") if has_request_context() else {}
    for name, entry in entries.items():
        operations = entry.get("operations", {}) if isinstance(entry, dict) else {}
        if not isinstance(operations, dict) or "unused_assets_report" not in operations:
            continue
        value = operations["unused_assets_report"]
        if value is False or value is None:
            continue
        support = support or runtime_support()
        confirmed = any(
            library_names.get(helpers.extract_library_name(key), lib_name) == name
            and helpers.booler(libraries.get(key[: -len("-library")] + "-attribute_unused_assets_report_confirmed", False))
            for key, lib_name in libraries.items()
            if key.endswith("-library")
        )
        if support["supported"] is False or (support["supported"] is None and not confirmed):
            errors.append(f"{name}: {support['message']}")
    return errors


def extend_config_schema(schema):
    """Support the current upstream operation when the cached schema is older."""
    definition = schema.get("definitions", {}).get("operations", {})
    for variant in definition.get("oneOf", []):
        properties = variant.get("properties", {}) if isinstance(variant, dict) else {}
        if "metadata_backup" in properties:
            properties.setdefault(
                "unused_assets_report",
                {"oneOf": [{"type": "boolean"}, {"type": "object", "properties": {"path": {"type": "string"}}, "additionalProperties": False, "required": []}]},
            )
