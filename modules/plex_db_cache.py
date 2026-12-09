"""Plex database cache validation shared by setup, output and launch."""

import re


def cache_error(value):
    if value is None or value == "":
        return None
    text = str(value).strip()
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]+", text) or not 8 <= int(text) <= 1024:
        return (
            f"Plex Database Cache Size ({value}) must be a whole number from 8 to 1024 MB. "
            "Correct it on the Plex setup page and check Plex Settings → Server → Library → Show Advanced."
        )
    return None


def config_cache_error(config):
    plex = config.get("plex") if isinstance(config, dict) else None
    return cache_error(plex.get("db_cache")) if isinstance(plex, dict) and "db_cache" in plex else None


def command_cache_error(command, root):
    """Inspect the explicit config path supplied to the Kometa command."""
    import os
    import shlex
    import sys
    from pathlib import Path
    from ruamel.yaml import YAML
    from ruamel.yaml.error import YAMLError
    from modules import helpers
    from modules.process_markers import extract_kometa_config_path

    try:
        parts = shlex.split(command, posix=not sys.platform.startswith("win"))
        helpers.normalize_cli_args_inplace(parts)
        helpers.normalize_flag_values(parts)
        for index, part in enumerate(parts):
            if part.startswith(("--config=", "-c=")):
                flag, value = part.split("=", 1)
                parts[index] = flag + "=" + helpers.strip_outer_quotes(value)
        path = extract_kometa_config_path(parts, root)
        if not path:
            configured = os.environ.get("KOMETA_CONFIG") or os.environ.get("PMM_CONFIG")
            path = Path(configured) if configured else Path(root) / "config" / "config.yml"
            if not path.is_absolute():
                path = Path(root) / path
        with Path(path).open("r", encoding="utf-8") as handle:
            return config_cache_error(YAML(typ="safe").load(handle))
    except (OSError, ValueError, YAMLError):
        return None
