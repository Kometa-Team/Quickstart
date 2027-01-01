"""Plex database cache validation shared by setup, output and launch."""

import re


def _clamps_db_cache(kometa_version):
    """Kometa 3.0 and newer bring an out-of-range db_cache back into range themselves."""
    match = re.match(r"v?([0-9]+)\.", str(kometa_version or ""))
    return bool(match) and int(match.group(1)) >= 3


def cache_error(value, kometa_version=None):
    if value is None or value == "":
        return None
    text = str(value).strip()
    whole = not isinstance(value, bool) and bool(re.fullmatch(r"[0-9]+", text))
    if not whole or not (int(text) == 0 or 8 <= int(text) <= 1024 or _clamps_db_cache(kometa_version)):
        return (
            f"Plex Database Cache Size ({value}) must be 0 or a whole number from 8 to 1024 MB. "
            "Correct it on the Plex setup page and check Plex Settings → Server → Library → Show Advanced."
        )
    return None


def config_cache_error(config, kometa_version=None):
    plex = config.get("plex") if isinstance(config, dict) else None
    return cache_error(plex.get("db_cache"), kometa_version) if isinstance(plex, dict) and "db_cache" in plex else None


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
            return config_cache_error(YAML(typ="safe").load(handle), helpers.get_kometa_local_version(root))
    except (OSError, ValueError, YAMLError):
        return None
