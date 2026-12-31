# ruff: noqa: E402
#
# We intentionally run enforce_preflight() before all other imports so
# that broken Python builds (missing _sqlite3, _ssl, etc.) surface a
# friendly error instead of a confusing stdlib traceback. That makes
# this file's import-order-vs-code arrangement look like an E402 to
# ruff for every subsequent import, so we suppress E402 file-wide!

# Startup preflight: probe stdlib C-extensions (sqlite3, _ssl) BEFORE
# any third-party import runs. Broken Python builds (usually pyenv/asdf
# on hosts missing libsqlite3-dev / libssl-dev) would otherwise die
# with a confusing traceback deep inside stdlib the moment `requests`
# touches ssl or `modules.database` touches sqlite3. This surfaces a
# friendly message instead. See modules/_preflight.py.
from modules._preflight import enforce_preflight

enforce_preflight()

import argparse
import gzip
import inspect
import io
import json
import os
import platform
import psutil
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
import secrets
from threading import Thread
from pathlib import Path
from collections import deque

from modules.hub_sort import normalize_auto_sort_hubs as _normalize_auto_sort_hubs_value

import namesgenerator
import requests
from cachelib.file import FileSystemCache
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from ruamel.yaml import YAML
from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    redirect,
    url_for,
    session,
    send_file,
    abort,
    has_request_context,
)
from waitress import serve
from werkzeug.datastructures import MultiDict

from werkzeug.wrappers import Request
from flask_session import Session
from modules import validations, output, persistence, helpers, database, logscan, path_validation, url_validation, library_scheduling
from modules import output_library_ops
from modules.kometa_integrity import current_integrity, format_integrity, integrity_comments
from modules import importer  # noqa: F401 (load-bearing: tests do monkeypatch.setattr(qs_module.importer, ...))
from modules.dependency_reasons import (  # noqa: F401 (re-exports for tests/legacy in-module callers)
    QS_ANIDB_DEP_SOURCE_PREFIXES,
    QS_ANIDB_OVERLAY_IMAGE_VALUES,
    QS_ANIDB_REQUIRED_STEP_KEY,
    QS_FLOPPY_DEP_SOURCE_PREFIXES,
    QS_FLOPPY_OVERLAY_SOURCE_VALUES,
    QS_FLOPPY_REQUIRED_STEP_KEY,
    QS_MAL_DEP_ATTRIBUTE_OPERATIONS,
    QS_MAL_DEP_ATTRIBUTE_VALUES,
    QS_MAL_DEP_COLLECTION_IDS,
    QS_MAL_OVERLAY_IMAGE_VALUES,
    QS_MAL_REQUIRED_STEP_KEY,
    QS_MDBLIST_DEP_SOURCE_PREFIXES,
    QS_MDBLIST_OVERLAY_IMAGE_VALUES,
    QS_MDBLIST_REQUIRED_STEP_KEY,
    QS_OMDB_DEP_SOURCE_PREFIXES,
    QS_OMDB_REQUIRED_STEP_KEY,
    QS_RADARR_DEP_ATTRIBUTE_PREFIXES,
    QS_RADARR_DEP_COLLECTION_PREFIXES,
    QS_RADARR_DEP_TEMPLATE_COLLECTION_PREFIXES,
    QS_RADARR_REQUIRED_STEP_KEY,
    QS_SONARR_DEP_ATTRIBUTE_PREFIXES,
    QS_SONARR_DEP_COLLECTION_PREFIXES,
    QS_SONARR_DEP_TEMPLATE_COLLECTION_PREFIXES,
    QS_SONARR_REQUIRED_STEP_KEY,
    QS_TAUTULLI_DEP_COLLECTION_IDS,
    QS_TAUTULLI_REQUIRED_STEP_KEY,
    QS_TRACEARR_DEP_COLLECTION_IDS,
    QS_TRACEARR_REQUIRED_STEP_KEY,
    _active_library_prefixes,
    _append_dependency_reason,
    _attribute_dependency_source_reasons,
    _config_anidb_dependency_reasons,
    _config_floppy_dependency_reasons,
    _config_dependency_reasons,
    _config_mal_dependency_reasons,
    _config_mdblist_dependency_reasons,
    _config_omdb_dependency_reasons,
    _config_radarr_dependency_reasons,
    _config_requires_mal,
    _config_sonarr_dependency_reasons,
    _config_tautulli_dependency_reasons,
    _config_tracearr_dependency_reasons,
    _dependency_reason_label,
    _is_truthy_setting_value,
    _libraries_data_anidb_dependency_reasons,
    _libraries_data_floppy_dependency_reasons,
    _libraries_data_collection_dependency_reasons,
    _libraries_data_mal_dependency_reasons,
    _libraries_data_mdblist_dependency_reasons,
    _libraries_data_omdb_dependency_reasons,
    _libraries_data_overlay_rating_dependency_reasons,
    _libraries_data_overlay_rating_source_dependency_reasons,
    _libraries_data_radarr_dependency_reasons,
    _libraries_data_requires_mal,
    _libraries_data_service_dependency_reasons,
    _libraries_data_sonarr_dependency_reasons,
    _libraries_data_tautulli_dependency_reasons,
    _libraries_data_tracearr_dependency_reasons,
    _libraries_data_template_collection_dependency_reasons,
    _library_prefix_from_key,
    _normalize_status,
    _parse_json_array,
    _selected_library_ids_from_libraries_data,
)
from modules.workspace_status import (  # noqa: F401 (re-exports for tests/legacy in-module callers)
    QS_ERROR_REASONS,
    QS_FINAL_VALIDATION_TTL_HOURS,
    QS_REQUIRED_STEP_KEYS,
    QS_REVIEW_STEP_KEYS,
    QS_STATUS_ORDER,
    QS_VALIDATION_STEP_KEYS,
    QS_WARN_REASONS,
    _build_final_gate,
    _build_live_validation_rollup,
    _build_workspace_app_readiness,
    _build_workspace_app_readiness_from_status,
    _build_workspace_status_context,
    _bulk_validation_is_fresh,
    _derive_live_final_validation_status,
    _derive_step_status,
    _format_validation_age,
    _has_meaningful_optional_input,
    _is_meaningful_optional_status_input,
    _is_nonblank_setting,
    _latest_bulk_validation_timestamp,
    _latest_iso_timestamp,
    _parse_iso_datetime,
    _step_href,
    _workspace_step_status_from_app_readiness,
    _worst_status,
)
from modules.library_file_entries import (  # noqa: F401 (re-exports for tests/legacy in-module callers)
    LIBRARY_FILE_KINDS,
    LIBRARY_FILE_PARSE_FUNCTIONS,
    LIBRARY_FILE_VALIDATORS,
    LOCAL_LIBRARY_FILE_TYPES,
    SETTINGS_AUTO_SORT_HUBS_VALUES,
    _clone_library_file_entries_for_target,
    _copy_library_artifact_to_managed_store,
    _display_library_managed_location,
    _format_library_file_validation_error,
    _is_bundled_library_archive_member,
    _managed_library_config_root,
    _managed_library_file_root,
    _managed_library_folder_slug,
    _normalize_imported_libraries_payload,
    _normalize_shared_playlist_file_entries_payload,
    _normalize_library_external_entry,
    _normalize_library_file_entries_payload,
    _normalized_managed_library_relative_path,
    _parse_collection_file_entries,
    _parse_managed_library_relative_path,
    _parse_metadata_file_entries,
    _parse_overlay_file_entries,
    _remove_managed_path,
    _resolve_local_library_source,
    _safe_external_artifact_slug,
    _validate_library_auto_sort_hubs,
    _validate_library_collection_files,
    _validate_library_file_entry,
    _validate_library_metadata_files,
    _validate_library_overlay_files,
)
from modules.background_jobs import (
    JOB_TARGET_PAGES,
    create_background_job as _create_background_job,  # noqa: F401 (used directly by tests as qs_module._create_background_job)
    get_background_job as _get_background_job,
    get_active_background_job as _get_active_background_job,
    get_active_background_jobs as _get_active_background_jobs,
    update_background_job as _update_background_job,
    clear_active_background_job as _clear_active_background_job,
    ensure_background_job as _ensure_background_job,
    complete_background_job as _complete_background_job,  # noqa: F401 (used directly by tests as qs_module._complete_background_job)
)
from blueprints.validation_routes import bp as validation_routes_bp, refresh_plex_libraries
from blueprints.plex_auth_routes import bp as plex_auth_routes_bp
from blueprints.asset_routes import bp as asset_routes_bp
from blueprints.kometa_updates import bp as kometa_updates_bp
from blueprints.imagemaid_updates import bp as imagemaid_updates_bp
from blueprints.config_routes import bp as config_routes_bp
from blueprints.download_routes import bp as download_routes_bp
from blueprints.test_libraries_routes import bp as test_libraries_routes_bp
from blueprints.external_yaml_routes import bp as external_yaml_routes_bp
from blueprints import app_config_routes
from blueprints.app_config_routes import bp as app_config_routes_bp
from blueprints.library_routes import (
    bp as library_routes_bp,
    _build_library_lists,  # noqa: F401 (used by tests as qs_module._build_library_lists)
    _configured_library_ids,  # noqa: F401 (used internally + by tests)
    _library_lists_from_telemetry,
    _legacy_playlist_library_names,  # noqa: F401
    _migrate_legacy_playlist_libraries_to_library_toggles,  # noqa: F401 (patched in tests)
    _normalize_library_toggle_names,  # noqa: F401
    _build_merged_libraries_hint_payload,  # noqa: F401
    _libraries_dependency_hint_response,  # noqa: F401
)
from blueprints.import_config_routes import (  # noqa: F401 (re-exports for tests/legacy in-module callers)
    bp as import_config_routes_bp,
    _coerce_validation_response_payload,
    _import_preview_json_default,
    _map_playlist_libraries,
    count_annotated_lines,
    import_config_confirm,
    import_config_preview,
    import_config_preview_mapped,
    import_config_report,
)
from blueprints.imagemaid_routes import (  # noqa: F401 (re-exports for tests/legacy in-module callers)
    bp as imagemaid_routes_bp,
    IMAGEMAID_STARTUP_GRACE_SECONDS,
    _schedule_quickstart_imagemaid_run_marker,
    autosave_imagemaid,
    imagemaid_status,
    start_imagemaid,
    stop_imagemaid,
    validate_imagemaid,
)
from modules.assets import build_preview_image_data as _build_preview_image_data, list_overlay_fonts
from modules.bundle_artifacts import dump_yaml_text as _dump_yaml_text
from modules.tmdb_lookup import (
    get_active_tmdb_api_key as _get_active_tmdb_api_key,
    lookup_tmdb_by_imdb_id as _lookup_tmdb_by_imdb_id,
    lookup_tmdb_numeric_id as _lookup_tmdb_numeric_id,
    build_tmdb_library_type_warning as _build_tmdb_library_type_warning,
)
from modules.test_libraries import (
    resolve_test_libraries_paths as _resolve_test_libraries_paths,  # noqa: F401 (used directly by tests as qs_module._resolve_test_libraries_paths)
    paths_overlap as _paths_overlap,  # noqa: F401 (used directly by tests as qs_module._paths_overlap)
    safe_to_replace_test_libraries as _safe_to_replace_test_libraries,  # noqa: F401 (used directly by tests as qs_module._safe_to_replace_test_libraries)
)
from modules.logscan_cache import (
    get_logscan_cache_dir as _get_logscan_cache_dir,
    normalize_logscan_tool_name as _normalize_logscan_tool_name,
    get_logscan_live_dir as _get_logscan_live_dir,
    get_logscan_archive_root_dir as _get_logscan_archive_root_dir,
    get_logscan_archive_dir as _get_logscan_archive_dir,
    detect_logscan_tool_from_path as _detect_logscan_tool_from_path,
    build_logscan_archive_destination as _build_logscan_archive_destination,
    iter_logscan_candidate_files as _iter_logscan_candidate_files,
    get_logscan_log_files as _get_logscan_log_files,
    calculate_logscan_file_md5 as _calculate_logscan_file_md5,
    find_logscan_cache_entry_by_md5 as _find_logscan_cache_entry_by_md5,
    logscan_cache_entry_matches as _logscan_cache_entry_matches,
    get_logscan_delta_files as _get_logscan_delta_files,
    classify_logscan_file_location as _classify_logscan_file_location,
    format_archived_log_retention_label as _format_archived_log_retention_label,
    get_logscan_keep_limit as _get_logscan_keep_limit,
    load_logscan_ingest_cache as _load_logscan_ingest_cache,  # noqa: F401 (used directly by tests as qs_module._load_logscan_ingest_cache)
    save_logscan_ingest_cache as _save_logscan_ingest_cache,  # noqa: F401 (used directly by tests as qs_module._save_logscan_ingest_cache)
    clear_logscan_ingest_cache as _clear_logscan_ingest_cache,
    remove_logscan_ingest_cache_entries as _remove_logscan_ingest_cache_entries,
)
from modules.logscan_resume import (
    build_resume_library_scope as _build_resume_library_scope,  # noqa: F401 (used directly by tests as qs_module._build_resume_library_scope)
    build_recovery_command as _build_recovery_command,
    extract_selected_libraries as _extract_selected_libraries,
    extract_first_log_timestamp as _extract_first_log_timestamp,
    build_incomplete_run_timing_summary as _build_incomplete_run_timing_summary,  # noqa: F401 (used directly by tests as qs_module._build_incomplete_run_timing_summary)
    build_incomplete_scope_summary as _build_incomplete_scope_summary,  # noqa: F401 (used directly by tests as qs_module._build_incomplete_scope_summary)
    build_completed_scope_resume_message as _build_completed_scope_resume_message,  # noqa: F401 (used directly by tests as qs_module._build_completed_scope_resume_message)
    build_recovery_suggestions as _build_recovery_suggestions,  # noqa: F401 (used directly by tests as qs_module._build_recovery_suggestions)
    build_resume_explanation as _build_resume_explanation,  # noqa: F401 (used directly by tests as qs_module._build_resume_explanation)
)
from modules.logscan_auto_upload import AUTO_UPLOAD_KEYS, initialize_auto_upload_settings, queue_completed_log, queue_saved_completed_log, update_auto_upload_setting

build_resume_library_scope = _build_resume_library_scope
build_recovery_command = _build_recovery_command
extract_selected_libraries = _extract_selected_libraries
build_recovery_suggestions = _build_recovery_suggestions
build_resume_explanation = _build_resume_explanation

from modules.logscan_imagemaid_analysis import (
    resolve_imagemaid_run_config_name as _resolve_imagemaid_run_config_name,
)
from modules.logscan_imagemaid_analyzer import (
    analyze_imagemaid_log_content as _analyze_imagemaid_log_content,
)
from modules.logscan_progress import (
    load_progress_config as _load_progress_config,  # noqa: F401 (used directly by tests as qs_module._load_progress_config)
    get_progress_run_order as _get_progress_run_order,
    get_progress_library_list as _get_progress_library_list,
    build_incomplete_progress_snapshot as _build_incomplete_progress_snapshot,  # noqa: F401 (used directly by tests as qs_module._build_incomplete_progress_snapshot)
    build_completed_log_progress_snapshot as _build_completed_log_progress_snapshot,
)
from modules.logscan_incomplete_resume import (
    analyze_incomplete_log_for_resume as _analyze_incomplete_log_for_resume,  # noqa: F401 (used directly by tests as qs_module._analyze_incomplete_log_for_resume)
    build_incomplete_run_from_cache_entry as _build_incomplete_run_from_cache_entry,  # noqa: F401 (used directly by tests as qs_module._build_incomplete_run_from_cache_entry)
    build_incomplete_resume_cache_fields as _build_incomplete_resume_cache_fields,
    get_logscan_incomplete_runs as _get_logscan_incomplete_runs,  # noqa: F401 (used directly by tests as qs_module._get_logscan_incomplete_runs)
    get_logscan_incomplete_run as _get_logscan_incomplete_run,  # noqa: F401 (used directly by tests as qs_module._get_logscan_incomplete_run)
    get_incomplete_resume_runs as _get_incomplete_resume_runs,  # noqa: F401 (used directly by tests as qs_module._get_incomplete_resume_runs)
    build_latest_incomplete_resume_hint as _build_latest_incomplete_resume_hint,
)
from modules.kometa_install import (
    KOMETA_INSTALL_MODE_EXTERNAL,
    validate_saved_kometa_selection as _validate_saved_kometa_selection,
    build_kometa_install_context as _build_kometa_install_context,
    get_kometa_settings_section as _get_kometa_settings_section,
    resolve_kometa_selection as _resolve_kometa_selection,
    probe_kometa_root_state as _probe_kometa_root_state,  # noqa: F401 (used directly by tests as qs_module._probe_kometa_root_state)
)
from modules.imagemaid import (
    probe_imagemaid_root_state as _probe_imagemaid_root_state,
    imagemaid_settings_to_form_payload as _imagemaid_settings_to_form_payload,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module._imagemaid_settings_to_form_payload)
    get_stored_plex_credentials_for_config as _get_stored_plex_credentials_for_config,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    save_imagemaid_settings_for_config as _save_imagemaid_settings_for_config,
    get_imagemaid_settings_section as _get_imagemaid_settings_section,
    persist_imagemaid_validation as _persist_imagemaid_validation,
    build_imagemaid_command_parts as _build_imagemaid_command_parts,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    build_imagemaid_command as _build_imagemaid_command,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    validate_imagemaid_settings as _validate_imagemaid_settings,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    get_latest_imagemaid_log_path as _get_latest_imagemaid_log_path,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    get_imagemaid_supported_options as _get_imagemaid_supported_options,  # noqa: F401 (used directly by tests as qs_module._get_imagemaid_supported_options)
)
from modules.process_control import (
    MAINTENANCE_STATE,
    MAINTENANCE_STATE_LOCK,
    RUN_CONTEXT,
    RUN_CONTEXT_LOCK,
    IMAGEMAID_RUN_CONTEXT,  # noqa: F401 (used directly by tests as qs_module.IMAGEMAID_RUN_CONTEXT)
    IMAGEMAID_RUN_CONTEXT_LOCK,  # noqa: F401 (used directly by tests as qs_module.IMAGEMAID_RUN_CONTEXT_LOCK)
    calculate_process_cpu_percent as _calculate_process_cpu_percent,
    calculate_system_cpu_percent as _calculate_system_cpu_percent,
    calculate_process_io_stats as _calculate_process_io_stats,
    clear_process_metric_cache as _clear_process_metric_cache,
    is_within_maintenance_window as _is_within_maintenance_window,
    get_maintenance_window_from_db as _get_maintenance_window_from_db,  # noqa: F401 (used directly by tests as qs_module._get_maintenance_window_from_db)
    get_maintenance_window_live as _get_maintenance_window_live,  # noqa: F401 (used directly by tests as qs_module._get_maintenance_window_live)
    resolve_maintenance_window_live as _resolve_maintenance_window_live,
    resolve_maintenance_window_from_db as _resolve_maintenance_window_from_db,
    refresh_maintenance_window_availability as _refresh_maintenance_window_availability,  # noqa: F401 (used directly by tests as qs_module._refresh_maintenance_window_availability)
    normalize_kometa_start_mode as _normalize_kometa_start_mode,
    set_pending_kometa_start as _set_pending_kometa_start,  # noqa: F401 (used directly by tests as qs_module._set_pending_kometa_start)
    peek_pending_kometa_start as _peek_pending_kometa_start,
    pop_pending_kometa_start as _pop_pending_kometa_start,  # noqa: F401 (used directly by tests as qs_module._pop_pending_kometa_start)
    clear_pending_kometa_start as _clear_pending_kometa_start,  # noqa: F401 (used directly by tests as qs_module._clear_pending_kometa_start)
    find_running_kometa_processes as _find_running_kometa_processes,  # noqa: F401 (used directly by tests as qs_module._find_running_kometa_processes)
    find_running_kometa_process as _find_running_kometa_process,
    find_running_imagemaid_processes as _find_running_imagemaid_processes,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    find_running_imagemaid_process as _find_running_imagemaid_process,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    stop_process_tree as _stop_process_tree,
    stop_launched_processes as _stop_launched_processes,
    launch_kometa_command as _launch_kometa_command,
    launch_imagemaid_command as _launch_imagemaid_command,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    reset_imagemaid_runtime_env as _reset_imagemaid_runtime_env,  # noqa: F401 (used directly by tests as qs_module._reset_imagemaid_runtime_env)
    update_run_context as _update_run_context,
    get_run_context as _get_run_context,
    clear_run_context as _clear_run_context,
    get_imagemaid_run_context as _get_imagemaid_run_context,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    clear_imagemaid_run_context as _clear_imagemaid_run_context,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    suspend_process_tree as _suspend_process_tree,  # noqa: F401 (used directly by tests as qs_module._suspend_process_tree)
    resume_process_tree as _resume_process_tree,  # noqa: F401 (used directly by tests as qs_module._resume_process_tree)
    maintenance_guard_loop as _maintenance_guard_loop,
    append_quickstart_meta_log_line as _append_quickstart_meta_log_line,  # noqa: F401 (used directly by tests as qs_module._append_quickstart_meta_log_line)
    get_kometa_maintenance_sidecar_path as _get_kometa_maintenance_sidecar_path,  # noqa: F401 (used directly by tests as qs_module._get_kometa_maintenance_sidecar_path)
    get_kometa_pending_marker_path as _get_kometa_pending_marker_path,  # noqa: F401 (used directly by tests as qs_module._get_kometa_pending_marker_path)
    get_imagemaid_pending_marker_path as _get_imagemaid_pending_marker_path,  # noqa: F401 (used directly by tests as qs_module._get_imagemaid_pending_marker_path)
    is_logscan_maintenance_sidecar as _is_logscan_maintenance_sidecar,
    flush_quickstart_pending_markers as _flush_quickstart_pending_markers,  # noqa: F401 (used directly by tests as qs_module._flush_quickstart_pending_markers)
    flush_imagemaid_pending_markers as _flush_imagemaid_pending_markers,  # noqa: F401 (used directly by tests as qs_module._flush_imagemaid_pending_markers)
    write_quickstart_maintenance_marker as _write_quickstart_maintenance_marker,  # noqa: F401 (used directly by tests as qs_module._write_quickstart_maintenance_marker)
    write_quickstart_imagemaid_run_marker as _write_quickstart_imagemaid_run_marker,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    write_quickstart_stop_marker as _write_quickstart_stop_marker,
    write_quickstart_imagemaid_stop_marker as _write_quickstart_imagemaid_stop_marker,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
    write_quickstart_imagemaid_maintenance_marker as _write_quickstart_imagemaid_maintenance_marker,  # noqa: F401 (load-bearing: tests + blueprints/imagemaid_routes.py access via qs_module)
)

Request.max_form_parts = 100000  # Allow more form fields if needed

_resolve_request_config_name = persistence.resolve_request_config_name
utc_now_iso = helpers.utc_now_iso
_safe_join = helpers.safe_join
_safe_rel_path = helpers.safe_rel_path
_resolve_user_dir = helpers.resolve_user_dir
_retrieve_settings_for_config = persistence.retrieve_settings_for_config
apply_validation_metadata = persistence.apply_validation_metadata
_is_logscan_gzip_path = helpers.is_logscan_gzip_path
_read_logscan_text = helpers.read_logscan_text


def _get_logscan_gzip_original_size(path):
    try:
        path = Path(path)
        if not _is_logscan_gzip_path(path) or path.stat().st_size < 4:
            return None
        with path.open("rb") as handle:
            handle.seek(-4, os.SEEK_END)
            return int.from_bytes(handle.read(4), byteorder="little", signed=False)
    except Exception:
        return None


ACTIVE_WORK_POLICIES = {
    "kometa_run": [
        {
            "kind": "process",
            "id": "imagemaid_run",
            "message": "Cannot start Kometa while ImageMaid is running.",
            "target_page": JOB_TARGET_PAGES.get("imagemaid_update"),
        },
        {
            "kind": "job",
            "id": "kometa_update",
            "message": "Cannot start Kometa while a Kometa update is running.",
            "target_page": JOB_TARGET_PAGES.get("kometa_update"),
        },
    ],
    "kometa_update": [
        {
            "kind": "process",
            "id": "kometa_run",
            "message": "Cannot update Kometa while Kometa is running.",
            "target_page": JOB_TARGET_PAGES.get("kometa_update"),
        }
    ],
    "imagemaid_run": [
        {
            "kind": "process",
            "id": "kometa_run",
            "message": "Cannot start ImageMaid while Kometa is running.",
            "target_page": JOB_TARGET_PAGES.get("kometa_update"),
        },
        {
            "kind": "job",
            "id": "imagemaid_update",
            "message": "Cannot start ImageMaid while an ImageMaid update is running.",
            "target_page": JOB_TARGET_PAGES.get("imagemaid_update"),
        },
    ],
    "imagemaid_update": [
        {
            "kind": "process",
            "id": "imagemaid_run",
            "message": "Cannot update ImageMaid while ImageMaid is running.",
            "target_page": JOB_TARGET_PAGES.get("imagemaid_update"),
        }
    ],
}
LOG_STATS_CACHE = {"mtime": None, "size": None, "stats": None}
LOGSCAN_ANALYSIS_CACHE_VERSION = 4
LOGSCAN_ANALYSIS_CACHE = {"mtime": None, "size": None, "version": LOGSCAN_ANALYSIS_CACHE_VERSION, "data": None}
LOGSCAN_PROGRESS_SNAPSHOT_VERSION = 1
LOGSCAN_PROGRESS_CACHE = {"mtime": None, "size": None, "aux_signature": None, "data": None}

VALIDATION_DOC_BASE = "/step/"
VALIDATION_DOC_FALLBACK = "/step/900-kometa"
# Page scripts that have been migrated to ES modules (roadmap step 2,
# issue #1346). The template renders <script type="module"> for these and
# stays on classic <script defer> for everything else. Add a template name
# here when its JS file becomes a module.
MODULE_PAGE_SCRIPTS = frozenset(
    {
        "001-start",
        "010-plex",
        "020-tmdb",
        "027-playlist_files",
        "030-tautulli",
        "035-tracearr",
        "040-github",
        "050-omdb",
        "060-mdblist",
        "061-listrr",
        "065-serializd",
        "067-floppy",
        "070-notifiarr",
        "080-gotify",
        "085-ntfy",
        "087-apprise",
        "088-yamtrack",
        "090-webhooks",
        "100-anidb",
        "110-radarr",
        "120-sonarr",
        "125-seerr",
        "140-mal",
        "150-settings",
        "150-settings",
        "900-kometa",
        "905-analytics",
        "915-imagemaid",
        "025-libraries",
    }
)
VALIDATION_DOCS = {
    "settings": f"{VALIDATION_DOC_BASE}150-settings",
    "libraries": f"{VALIDATION_DOC_BASE}025-libraries",
    "plex": f"{VALIDATION_DOC_BASE}010-plex",
    "tmdb": f"{VALIDATION_DOC_BASE}020-tmdb",
    "radarr": f"{VALIDATION_DOC_BASE}110-radarr",
    "sonarr": f"{VALIDATION_DOC_BASE}120-sonarr",
    "seerr": "https://kometa.wiki/en/develop/config/seerr/",
    "tautulli": f"{VALIDATION_DOC_BASE}030-tautulli",
    "tracearr": f"{VALIDATION_DOC_BASE}035-tracearr",
    "omdb": f"{VALIDATION_DOC_BASE}050-omdb",
    "mdblist": f"{VALIDATION_DOC_BASE}060-mdblist",
    "listrr": f"{VALIDATION_DOC_BASE}061-listrr",
    "serializd": f"{VALIDATION_DOC_BASE}065-serializd",
    "floppy": f"{VALIDATION_DOC_BASE}067-floppy",
    "notifiarr": f"{VALIDATION_DOC_BASE}070-notifiarr",
    "github": f"{VALIDATION_DOC_BASE}040-github",
    "gotify": f"{VALIDATION_DOC_BASE}080-gotify",
    "ntfy": f"{VALIDATION_DOC_BASE}085-ntfy",
    "apprise": f"{VALIDATION_DOC_BASE}087-apprise",
    "yamtrack": f"{VALIDATION_DOC_BASE}088-yamtrack",
    "mal": f"{VALIDATION_DOC_BASE}140-mal",
    "anidb": f"{VALIDATION_DOC_BASE}100-anidb",
    "webhooks": f"{VALIDATION_DOC_BASE}090-webhooks",
    "collections": f"{VALIDATION_DOC_BASE}025-libraries",
    "overlays": f"{VALIDATION_DOC_BASE}025-libraries",
    "playlist_files": f"{VALIDATION_DOC_BASE}025-libraries",
}
VALIDATION_REASON_LABELS = {
    "missing_credentials": "Missing credentials",
    "missing_plex_validation": "Plex not validated",
    "no_libraries": "No libraries selected",
    "invalid_paths": "Invalid paths",
    "invalid_arr_overrides": "Invalid Arr modifications",
    "missing_library_defaults": "Missing library defaults",
    "missing_separator_placeholder": "Missing separator placeholder",
    "invalid_metadata_files": "Invalid metadata files",
    "invalid_collection_files": "Invalid collection files",
    "invalid_overlay_files": "Invalid overlay files",
    "invalid_fields": "Invalid fields",
    "no_webhooks": "No webhooks configured",
    "disabled": "Disabled",
    "missing_settings": "Settings missing",
    "missing_location": "Missing location",
    "missing_tokens": "Missing tokens",
    "token_invalid": "Invalid tokens",
    "account_locked": "Account locked",
    "validation_error": "Validation error",
}


def _get_active_work_blocker(subject, *, ignore_kometa_pid=None):
    normalized_subject = str(subject or "").strip()
    if not normalized_subject:
        return None

    if normalized_subject == "kometa_run":
        from modules.process_post_run import has_pending_imagemaid_post_run

        if has_pending_imagemaid_post_run():
            return {
                "blocked_by": "imagemaid_run",
                "message": "Cannot start Kometa while automatic ImageMaid cleanup is pending.",
                "target_page": JOB_TARGET_PAGES.get("imagemaid_update"),
            }

    for rule in ACTIVE_WORK_POLICIES.get(normalized_subject, []):
        kind = str(rule.get("kind") or "").strip().lower()
        identifier = str(rule.get("id") or "").strip()
        if not identifier:
            continue

        if kind == "job":
            active_job = _get_active_background_job(identifier)
            if active_job:
                blocker = dict(rule)
                blocker["job"] = active_job
                blocker["blocked_by"] = identifier
                blocker["status"] = active_job.get("status")
                blocker["phase"] = active_job.get("phase")
                blocker["job_id"] = active_job.get("job_id")
                return blocker
        elif kind == "process":
            process_lookup = {
                "kometa_run": (helpers.is_kometa_running, helpers.get_kometa_pid),
                "imagemaid_run": (helpers.is_imagemaid_running, helpers.get_imagemaid_pid),
            }
            resolver = process_lookup.get(identifier)
            if resolver:
                is_running, get_pid = resolver
                if is_running():
                    pid = get_pid()
                    if normalized_subject == "imagemaid_run" and identifier == "kometa_run" and pid == ignore_kometa_pid and pid is not None:
                        from modules.process_post_run import is_kometa_held_for_imagemaid

                        if is_kometa_held_for_imagemaid(pid):
                            continue
                    blocker = dict(rule)
                    blocker["blocked_by"] = identifier
                    blocker["pid"] = pid
                    return blocker

    return None


VALIDATION_KEY_SUGGESTIONS = {
    "settings": {
        "playlist_sync_to_user": "playlist_sync_to_users",
    }
}
LIBRARY_RADARR_FIELDS = [
    "url",
    "token",
    "root_folder_path",
    "quality_profile",
    "availability",
    "tag",
    "monitor",
    "search",
    "add_missing",
    "add_existing",
    "upgrade_existing",
    "monitor_existing",
    "ignore_cache",
    "radarr_path",
    "plex_path",
]
LIBRARY_RADARR_BOOL_FIELDS = {
    "monitor",
    "search",
    "add_missing",
    "add_existing",
    "upgrade_existing",
    "monitor_existing",
    "ignore_cache",
}
LIBRARY_RADARR_AVAILABILITY_VALUES = {"announced", "cinemas", "released", "db"}
LIBRARY_SONARR_FIELDS = [
    "url",
    "token",
    "root_folder_path",
    "quality_profile",
    "language_profile",
    "series_type",
    "season_folder",
    "monitor",
    "tag",
    "search",
    "cutoff_search",
    "add_missing",
    "add_existing",
    "upgrade_existing",
    "monitor_existing",
    "ignore_cache",
    "sonarr_path",
    "plex_path",
]
LIBRARY_SONARR_BOOL_FIELDS = {
    "season_folder",
    "search",
    "cutoff_search",
    "add_missing",
    "add_existing",
    "upgrade_existing",
    "monitor_existing",
    "ignore_cache",
}
LIBRARY_SONARR_MONITOR_VALUES = {"all", "none", "future", "missing", "existing", "pilot", "first", "latest"}
LIBRARY_SONARR_SERIES_TYPE_VALUES = {"standard", "daily", "anime"}


def _is_valid_auto_sort_hubs_value(value):
    normalized = _normalize_auto_sort_hubs_value(value)
    if normalized is None:
        return True
    return isinstance(normalized, str) and normalized in SETTINGS_AUTO_SORT_HUBS_VALUES


def build_validation_summary(errors):
    def infer_section_from_text(text):
        lowered = str(text or "").strip().lower()
        if any(token in lowered for token in ("metadata_files[", "collection_files[", "overlay_files[")):
            return "libraries"
        if "playlist_files[" in lowered:
            return "playlist_files"
        if lowered.startswith("plex"):
            return "plex"
        if lowered.startswith("tmdb"):
            return "tmdb"
        if lowered.startswith("settings"):
            return "settings"
        return "config"

    summary = []
    if not errors:
        return summary
    for err in errors[:20]:
        if isinstance(err, str):
            section = infer_section_from_text(err)
            summary.append(
                {
                    "title": err,
                    "details": "",
                    "doc_url": VALIDATION_DOCS.get(section, VALIDATION_DOC_FALLBACK),
                    "section": section,
                    "suggestions": [],
                }
            )
            continue

        if isinstance(err, dict):
            section = str(err.get("section") or infer_section_from_text(err.get("title") or err.get("message") or "") or "config")
            summary.append(
                {
                    "title": str(err.get("title") or err.get("message") or "Validation error"),
                    "details": str(err.get("details") or ""),
                    "doc_url": err.get("doc_url") or VALIDATION_DOCS.get(section, VALIDATION_DOC_FALLBACK),
                    "section": section,
                    "suggestions": list(err.get("suggestions") or []),
                }
            )
            continue

        path_parts = [str(p) for p in getattr(err, "path", [])]
        section = path_parts[0] if path_parts else ""
        path_display = ".".join(path_parts) if path_parts else (section or "config")
        doc_url = VALIDATION_DOCS.get(section, VALIDATION_DOC_FALLBACK)
        message = str(getattr(err, "message", err) or "Validation error")
        title = f"{path_display}: {message}"
        details = ""
        suggestions = []

        validator = getattr(err, "validator", "")
        validator_value = getattr(err, "validator_value", None)

        if validator == "additionalProperties":
            extras = []
            try:
                extras = list(err.params.get("additionalProperties") or [])
            except Exception:
                extras = []
            if extras:
                title = f"{section or 'config'}: Unexpected key(s)"
                details = f"Unknown keys: {', '.join(extras)}."
                for key in extras:
                    suggestion = VALIDATION_KEY_SUGGESTIONS.get(section, {}).get(key)
                    if suggestion:
                        suggestions.append(f"{key} → {suggestion}")
        elif validator == "type":
            expected = validator_value
            details = f"Expected type: {expected}."
        elif validator == "enum":
            values = validator_value or []
            details = f"Expected one of: {', '.join(map(str, values))}."
        elif validator == "minimum":
            details = f"Minimum allowed: {validator_value}."
        elif validator == "maximum":
            details = f"Maximum allowed: {validator_value}."
        elif validator == "pattern":
            details = "Value does not match the expected format."

        summary.append(
            {
                "title": title,
                "details": details,
                "doc_url": doc_url,
                "section": section or "config",
                "suggestions": suggestions,
            }
        )

    return summary


def _safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalize_generated_config_library_files(config_data, config_name):
    from modules.managed_file_paths import iter_config_file_blocks, managed_file_location_for_output

    changed, errors = False, []
    for kind, scope, entries in iter_config_file_blocks(config_data):
        for idx, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict):
                continue
            for entry_type in LOCAL_LIBRARY_FILE_TYPES:
                location = entry.get(entry_type)
                if not location:
                    continue
                source = _resolve_local_library_source(location, runtime_target=True)
                normalized_entry, _entry_changed, entry_error = _normalize_library_external_entry(
                    kind,
                    {"type": entry_type, "location": str(source) if source else location},
                    config_name,
                    scope,
                    validate_local=True,
                    require_managed_context=True,
                )
                if entry_error:
                    errors.append(_format_library_file_validation_error(scope, kind, idx, entry_error, {"type": entry_type, "location": location}))
                else:
                    normalized_location = managed_file_location_for_output(normalized_entry["location"])
                    changed = changed or normalized_location != location
                    entry[entry_type] = normalized_location
                break
    return config_data, changed, errors


def _is_blank_override_value(value):
    if value is None:
        return True
    if isinstance(value, str):
        text = value.strip()
        return text == "" or text.lower() == "none"
    return False


def _coerce_override_bool(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "1", "on"}:
            return True
        if lowered in {"false", "no", "0", "off"}:
            return False
    return None


def _library_service_definition(service_name):
    if service_name == "radarr":
        return {
            "template_key": "110-radarr",
            "section_name": "radarr",
            "fields": LIBRARY_RADARR_FIELDS,
            "bool_fields": LIBRARY_RADARR_BOOL_FIELDS,
            "label": "Radarr",
        }
    if service_name == "sonarr":
        return {
            "template_key": "120-sonarr",
            "section_name": "sonarr",
            "fields": LIBRARY_SONARR_FIELDS,
            "bool_fields": LIBRARY_SONARR_BOOL_FIELDS,
            "label": "Sonarr",
        }
    return None


def _extract_library_service_overrides(libraries_data, library_id, service_name):
    definition = _library_service_definition(service_name)
    if not definition or not isinstance(libraries_data, dict):
        return {}
    overrides = {}
    for field in definition["fields"]:
        value = libraries_data.get(f"{library_id}-attribute_{service_name}_{field}")
        if field in definition["bool_fields"]:
            bool_value = _coerce_override_bool(value)
            if bool_value is not None:
                overrides[field] = bool_value
            continue
        if not _is_blank_override_value(value):
            overrides[field] = str(value).strip() if isinstance(value, str) else value
    return overrides


def _validate_library_service_overrides(library_id, libraries_data, force_validate=False):
    service_name = "radarr" if str(library_id or "").startswith("mov-library_") else "sonarr" if str(library_id or "").startswith("sho-library_") else None
    definition = _library_service_definition(service_name)
    if not definition:
        return {"valid": True, "skipped": True, "service": None, "errors": []}

    overrides = _extract_library_service_overrides(libraries_data, library_id, service_name)
    if not overrides and not force_validate:
        return {"valid": True, "skipped": True, "service": service_name, "overrides": {}, "errors": []}

    settings = persistence.retrieve_settings(definition["template_key"]) or {}
    global_section = settings.get(definition["section_name"], {}) if isinstance(settings, dict) else {}
    if not isinstance(global_section, dict):
        global_section = {}

    effective_url = overrides.get("url") or global_section.get("url")
    effective_token = overrides.get("token") or global_section.get("token")
    library_name = libraries_data.get(f"{library_id}-library") if isinstance(libraries_data, dict) else None
    display_name = str(library_name or library_id or "").strip() or str(library_id or "")
    scoped_label = f"{display_name} {definition['label']}"

    if _is_blank_override_value(effective_url) or _is_blank_override_value(effective_token):
        return {
            "valid": False,
            "skipped": False,
            "service": service_name,
            "overrides": overrides,
            "errors": [f"{scoped_label}: URL and token are required after applying modifications."],
        }

    if service_name == "radarr":
        response_data, _status = validations.validate_radarr_payload({"url": effective_url, "token": effective_token})
    else:
        response_data, _status = validations.validate_sonarr_payload({"url": effective_url, "token": effective_token})

    if not response_data.get("valid"):
        return {
            "valid": False,
            "skipped": False,
            "service": service_name,
            "overrides": overrides,
            "errors": [f"{scoped_label}: {response_data.get('error') or 'Validation failed.'}"],
        }

    errors = []
    root_folders = response_data.get("root_folders", []) if isinstance(response_data, dict) else []
    quality_profiles = response_data.get("quality_profiles", []) if isinstance(response_data, dict) else []
    language_profiles = response_data.get("language_profiles", []) if isinstance(response_data, dict) else []

    root_folder_names = {str(item.get("path") or "").strip() for item in root_folders if isinstance(item, dict)}
    quality_profile_names = {str(item.get("name") or "").strip() for item in quality_profiles if isinstance(item, dict)}
    language_profile_names = {str(item.get("name") or "").strip() for item in language_profiles if isinstance(item, dict)}

    root_folder_path = overrides.get("root_folder_path")
    if root_folder_path and root_folder_path not in root_folder_names:
        errors.append(f"{scoped_label}: unknown root folder path '{root_folder_path}'.")

    quality_profile = overrides.get("quality_profile")
    if quality_profile and quality_profile not in quality_profile_names:
        errors.append(f"{scoped_label}: unknown quality profile '{quality_profile}'.")

    if service_name == "radarr":
        availability = overrides.get("availability")
        if availability and availability not in LIBRARY_RADARR_AVAILABILITY_VALUES:
            errors.append(f"{scoped_label}: unsupported availability '{availability}'.")
    else:
        language_profile = overrides.get("language_profile")
        if language_profile and language_profile not in language_profile_names:
            errors.append(f"{scoped_label}: unknown language profile '{language_profile}'.")

        series_type = overrides.get("series_type")
        if series_type and series_type not in LIBRARY_SONARR_SERIES_TYPE_VALUES:
            errors.append(f"{scoped_label}: unsupported series_type '{series_type}'.")

        monitor_value = overrides.get("monitor")
        if monitor_value and monitor_value not in LIBRARY_SONARR_MONITOR_VALUES:
            errors.append(f"{scoped_label}: unsupported monitor value '{monitor_value}'.")

    return {
        "valid": not errors,
        "skipped": False,
        "service": service_name,
        "overrides": overrides,
        "errors": errors,
        "root_folders": root_folders,
        "quality_profiles": quality_profiles,
        "language_profiles": language_profiles,
    }


def _validate_and_organize_library_file_request(kind, data, type_key, location_key):
    validator_info = LIBRARY_FILE_VALIDATORS.get(kind)
    if not validator_info:
        return jsonify({"valid": False, "error": f"Unsupported library file kind: {kind}"}), 400

    _payload_type_key, _payload_location_key, validator = validator_info
    valid, message, details = validations._normalize_metadata_validation_result(validator(data))
    if not valid:
        payload = {"valid": False, "error": message}
        if details.get("message") or isinstance(details.get("files"), list):
            payload["error_details"] = {
                "text": details.get("message") or message,
                "files": details.get("files") if isinstance(details.get("files"), list) else [],
            }
        if isinstance(details.get("files"), list):
            payload["files"] = details["files"]
        return jsonify(payload), 400

    payload = {"valid": True}
    if details.get("message"):
        payload["message"] = details["message"]
    if "validated_files" in details:
        payload["validated_files"] = details["validated_files"]
    if isinstance(details.get("files"), list):
        payload["files"] = details["files"]

    config_name = _resolve_request_config_name(data if isinstance(data, dict) else {})
    library_scope = str((data or {}).get("library_id") or (data or {}).get("library_scope") or "").strip()
    entry_type = str((data or {}).get(type_key) or "").strip().lower()
    entry_location = str((data or {}).get(location_key) or "").strip()
    if entry_type in LOCAL_LIBRARY_FILE_TYPES and entry_location and config_name and library_scope:
        normalized_entry, changed, normalize_error = _normalize_library_external_entry(
            kind,
            {"type": entry_type, "location": entry_location},
            config_name,
            library_scope,
            validate_local=False,
        )
        if normalize_error:
            return jsonify({"valid": False, "error": normalize_error}), 400
        payload["normalized_location"] = normalized_entry["location"]
        payload["organized"] = bool(changed)
        if changed:
            payload["message"] = payload.get("message") or f"Source validated and organized into Quickstart {kind}."

    return jsonify(payload)


def _parse_shared_playlist_file_entries(raw_value):
    return _parse_metadata_file_entries(raw_value)


def _validate_shared_playlist_files(libraries_data):
    if not isinstance(libraries_data, dict):
        return []
    entries = _parse_shared_playlist_file_entries(libraries_data.get("playlist_files_entries"))
    if entries is None:
        return ["playlist_files_entries must be a valid list."]

    errors = []
    for idx, entry in enumerate(entries, start=1):
        valid, message, details = validations._normalize_metadata_validation_result(
            validations.validate_playlist_file_payload(
                {
                    "playlist_file_type": str(entry.get("type") or "").strip().lower(),
                    "playlist_file_location": str(entry.get("location") or "").strip(),
                }
            )
        )
        if not valid:
            errors.append(_format_library_file_validation_error("playlist_files", "playlist_files", idx, message, entry, details))
    return errors


def _library_save_prefix_from_key(key):
    prefix = _library_prefix_from_key(key)
    if prefix:
        return prefix
    if not isinstance(key, str) or not key.startswith(("mov-library_", "sho-library_")):
        return None
    for suffix in ("-playlist", "-collection_files", "-metadata_files", "-overlay_files"):
        if key.endswith(suffix):
            return key[: -len(suffix)]
    return None


def _merge_libraries_payload_for_partial_step_save(incoming_libraries):
    """Merge the submitted active library card into the full persisted map."""
    incoming_libraries = incoming_libraries if isinstance(incoming_libraries, dict) else {}
    settings = persistence.retrieve_settings("025-libraries")
    existing_libraries = settings.get("libraries", {}) if isinstance(settings, dict) else {}
    existing_libraries = existing_libraries if isinstance(existing_libraries, dict) else {}
    merged_libraries = dict(existing_libraries)

    for key, value in incoming_libraries.items():
        prefix = _library_save_prefix_from_key(key)
        if prefix and key in (f"{prefix}-library", f"{prefix}-playlist") and not _is_truthy_setting_value(value):
            continue
        merged_libraries[key] = value

    for shared in ("mov-template_variables", "sho-template_variables"):
        if shared in incoming_libraries:
            merged_libraries[shared] = incoming_libraries[shared]
        elif shared in existing_libraries and shared not in merged_libraries:
            merged_libraries[shared] = existing_libraries[shared]

    return _normalize_library_toggle_names(merged_libraries)


DOTENV = os.path.relpath(os.path.join(helpers.CONFIG_DIR, ".env"))
load_dotenv(DOTENV, override=True)


# Initialize logging
helpers.initialize_logging()

GITHUB_MASTER_VERSION_URL = "https://raw.githubusercontent.com/Kometa-Team/Quickstart/master/VERSION"
GITHUB_DEVELOP_VERSION_URL = "https://raw.githubusercontent.com/Kometa-Team/Quickstart/develop/VERSION"

basedir = os.path.abspath
kometa_process = None

app = Flask(__name__)
from modules import seerr as seerr_support
from modules import unused_assets_report

app.jinja_env.globals.update(
    seerr_runtime_support=seerr_support.runtime_support,
    seerr_display_overrides=seerr_support.display_overrides,
    seerr_defaults_support=seerr_support.defaults_support,
    seerr_external_mode=lambda: helpers.get_kometa_install_mode() == "external",
    library_schedule_runtime_support=library_scheduling.runtime_support,
    unused_assets_report_runtime_support=unused_assets_report.runtime_support,
)

# Register the Vite manifest lookup as a Jinja global so templates can
# say ``{{ asset_url('000-base') }}`` instead of ``url_for('static',
# filename='local-js/000-base.js')``. When ``static/dist/.vite/manifest.json``
# exists (i.e. after ``npm run build``), asset_url() returns the hashed,
# minified build output; otherwise it falls back to the raw source file
# so ``python quickstart.py`` after a fresh clone still works.
# Roadmap #1334 Step 4 activation. See modules/helpers/_vite_manifest.py.
app.jinja_env.globals["asset_url"] = helpers.asset_url
app.jinja_env.globals["vite_dev_origin"] = helpers.vite_dev_origin


def _nbsp_leading_spaces(s: str) -> str:
    """Replace leading/trailing ASCII spaces with EM SPACE (U+2003) so they are visible in dropdowns."""
    s = str(s)
    lstripped = s.lstrip(" ")
    leading = len(s) - len(lstripped)
    rstripped = lstripped.rstrip(" ")
    trailing = len(lstripped) - len(rstripped)
    return " " * leading + rstripped + " " * trailing


app.jinja_env.filters["nbsp_leading_spaces"] = _nbsp_leading_spaces

from blueprints.logscan_upload_routes import logscan_upload_bp, portal_uploader

app.register_blueprint(logscan_upload_bp)
app.register_blueprint(validation_routes_bp)
app.register_blueprint(plex_auth_routes_bp)
app.register_blueprint(asset_routes_bp)
app.register_blueprint(kometa_updates_bp)
app.register_blueprint(imagemaid_updates_bp)
app.register_blueprint(config_routes_bp)
app.register_blueprint(download_routes_bp)
app.register_blueprint(test_libraries_routes_bp)
app.register_blueprint(external_yaml_routes_bp)
app.register_blueprint(library_routes_bp)
app.register_blueprint(import_config_routes_bp)
app.register_blueprint(imagemaid_routes_bp)
app.register_blueprint(app_config_routes_bp)

# Run version check at startup
app.config["VERSION_CHECK"] = helpers.check_for_update()

# Default Kometa root lives under Quickstart's config directory
kometa_path = os.path.abspath(os.path.join(helpers.CONFIG_DIR, "kometa"))

app.config["KOMETA_ROOT"] = os.environ.get("QS_KOMETA_PATH", kometa_path)


def start_update_thread():
    """Ensure update_checker_loop runs inside the Flask app context."""
    with app.app_context():
        while True:
            app.config["VERSION_CHECK"] = helpers.check_for_update()
            time.sleep(86400)  # Sleep for 24 hours


# Start the background version checker safely
threading.Thread(target=start_update_thread, daemon=True).start()


_PLAYLIST_DEFAULT_ENTRIES_CACHE = None


def _load_playlist_default_entries():
    global _PLAYLIST_DEFAULT_ENTRIES_CACHE
    if _PLAYLIST_DEFAULT_ENTRIES_CACHE is not None:
        return [dict(entry) for entry in _PLAYLIST_DEFAULT_ENTRIES_CACHE]

    playlist_defaults_path = Path(__file__).resolve().parent / "config" / "kometa" / "defaults" / "playlist.yml"
    entries = []
    try:
        parser = YAML(typ="safe", pure=True)
        loaded = parser.load(playlist_defaults_path.read_text(encoding="utf-8")) or {}
        for playlist_name, playlist_data in (loaded.get("playlists") or {}).items():
            if not isinstance(playlist_data, dict):
                continue
            variables = playlist_data.get("variables") or {}
            if not isinstance(variables, dict):
                continue
            key = str(variables.get("key") or "").strip()
            label = str(playlist_name or "").strip()
            if key and label:
                entries.append({"key": key, "label": label})
    except Exception:
        entries = []

    _PLAYLIST_DEFAULT_ENTRIES_CACHE = entries
    return [dict(entry) for entry in entries]


app.jinja_env.globals.update(normalize_auto_sort_hubs=_normalize_auto_sort_hubs_value, auto_sort_hubs_values=SETTINGS_AUTO_SORT_HUBS_VALUES)
app.jinja_env.globals["delete_collections_match_values"] = output_library_ops.delete_collections_match_values


@app.context_processor
def inject_version_info():
    """Ensure latest version info is injected dynamically in templates"""
    return {
        "version_info": app.config.get("VERSION_CHECK") or {},
        "overlay_fonts": list_overlay_fonts(),
        "playlist_default_entries": _load_playlist_default_entries(),
        # Roadmap #1334 Step 5 (Phase B): expose the app-level config
        # dict to every template so 000-base.html can emit a single
        # ``window.QS_AppConfig = {...}`` line instead of 11 individual
        # ``window.QS_FOO = ...`` lines. The dict shape is identical to
        # what GET /api/app-config returns, so the front-end has one
        # contract to consume.
        "qs_app_config": app_config_routes.collect_app_config(),
    }


# Use booler() for FLASK_DEBUG conversion
app.config["QS_DEBUG"] = helpers.booler(os.getenv("QS_DEBUG", "0"))
app.config["QS_AUTO_OPEN"] = helpers.booler(os.getenv("QS_AUTO_OPEN", "1"))
app.config["QS_THEME"] = os.getenv("QS_THEME", "kometa").strip() or "kometa"
app.config["QS_OPTIMIZE_DEFAULTS"] = helpers.booler(os.getenv("QS_OPTIMIZE_DEFAULTS", "1"))
initialize_auto_upload_settings(app)
try:
    app.config["QS_CONFIG_HISTORY"] = max(0, int(str(os.getenv("QS_CONFIG_HISTORY", "0")).strip()))
except (TypeError, ValueError):
    app.config["QS_CONFIG_HISTORY"] = 0
try:
    app.config["QS_KOMETA_LOG_KEEP"] = max(0, int(str(os.getenv("QS_KOMETA_LOG_KEEP", "0")).strip()))
except (TypeError, ValueError):
    app.config["QS_KOMETA_LOG_KEEP"] = 0
try:
    app.config["QS_IMAGEMAID_LOG_KEEP"] = max(0, int(str(os.getenv("QS_IMAGEMAID_LOG_KEEP", "0")).strip()))
except (TypeError, ValueError):
    app.config["QS_IMAGEMAID_LOG_KEEP"] = 0
default_test_libs_path = os.path.join(helpers.CONFIG_DIR, "plex_test_libraries")
default_test_libs_tmp = os.path.join(helpers.CONFIG_DIR, "tmp")
app.config["QS_TEST_LIBS_PATH"] = os.getenv("QS_TEST_LIBS_PATH", default_test_libs_path).strip() or default_test_libs_path
app.config["QS_TEST_LIBS_TMP"] = os.getenv("QS_TEST_LIBS_TMP", default_test_libs_tmp).strip() or default_test_libs_tmp
app.config["QUICKSTART_DOCKER"] = helpers.booler(os.getenv("QUICKSTART_DOCKER", "0"))
restart_notice = helpers.consume_restart_notice()
app.config["QS_RESTART_NOTICE"] = restart_notice
app.config["QS_SKIP_AUTO_OPEN"] = bool(restart_notice and restart_notice.get("reason") == "update")

cleanup_flag = os.getenv("QS_CONFIG_CLEANUP_DONE", "").strip().lower()
if cleanup_flag not in {"1", "true", "yes"}:
    result = helpers.migrate_config_archives(history_limit=app.config.get("QS_CONFIG_HISTORY", 0))
    if result.get("moved"):
        helpers.ts_log(f"Config cleanup moved {result['moved']} archived file(s).", level="INFO")
    if result.get("errors"):
        for msg in result["errors"]:
            helpers.ts_log(msg, level="WARNING")
    else:
        helpers.update_env_variable("QS_CONFIG_CLEANUP_DONE", "1")
        os.environ["QS_CONFIG_CLEANUP_DONE"] = "1"

orphan_prune_result = helpers.prune_unrecoverable_orphaned_config_artifacts(kometa_root=app.config.get("KOMETA_ROOT", "."))
if orphan_prune_result.get("removed"):
    helpers.ts_log(
        f"Config cleanup removed {len(orphan_prune_result['removed'])} orphaned config bundle(s).",
        level="INFO",
    )
if orphan_prune_result.get("errors"):
    for msg in orphan_prune_result["errors"]:
        helpers.ts_log(msg, level="WARNING")

invalid_section_rows_removed = database.prune_invalid_section_rows()
if invalid_section_rows_removed:
    helpers.ts_log(
        f"Config cleanup removed {invalid_section_rows_removed} invalid SQLite config row(s).",
        level="INFO",
    )


def _load_or_create_secret_key():
    env_key = os.getenv("QS_SECRET_KEY", "").strip()
    if env_key:
        return env_key
    secret_path = os.path.join(helpers.CONFIG_DIR, ".secret_key")
    try:
        if os.path.exists(secret_path):
            with open(secret_path, "r", encoding="utf-8") as handle:
                existing = handle.read().strip()
            if existing:
                return existing
        new_key = secrets.token_hex(32)
        with open(secret_path, "w", encoding="utf-8") as handle:
            handle.write(new_key)
        return new_key
    except Exception:
        return secrets.token_hex(32)


def _get_session_lifetime_days():
    raw_days = os.getenv("QS_SESSION_LIFETIME_DAYS", "").strip()
    if raw_days:
        try:
            days = max(1, int(raw_days))
        except (TypeError, ValueError):
            days = 30
    else:
        days = 30
    return days


def _get_session_lifetime_seconds():
    return int(timedelta(days=_get_session_lifetime_days()).total_seconds())


app.config["SECRET_KEY"] = _load_or_create_secret_key()
app.config["SESSION_TYPE"] = "cachelib"

# Flask session cache dir (portable default)
flask_cache_dir = os.environ.get("QS_FLASK_SESSION_DIR", os.path.join(helpers.CONFIG_DIR, "flask_session"))
flask_cache_dir = os.path.abspath(os.path.expanduser(flask_cache_dir))
os.makedirs(flask_cache_dir, exist_ok=True)

logscan_reingest_lock = threading.Lock()
logscan_ingest_lock = threading.Lock()
logscan_trends_request_lock = threading.Lock()
logscan_trends_request_state = {
    "status": "idle",
    "request_id": None,
}
BULK_VALIDATION_PROGRESS = {}
BULK_VALIDATION_PROGRESS_LOCK = threading.Lock()
logscan_reingest_state = {
    "status": "idle",
    "job_id": None,
}
LOGSCAN_INGEST_CACHE_FLUSH_INTERVAL = 10

# Bump this integer when a release needs a one-time Analytics reset + log reingest
# on startup. Quickstart persists the highest successful level to config/.env so
# skipped releases still catch up automatically.
REQUIRED_LOGSCAN_MIGRATION_LEVEL = 9
LOGSCAN_STARTUP_MIGRATIONS_ENV = "QS_LOGSCAN_STARTUP_MIGRATIONS"
LOGSCAN_MIGRATION_LEVEL_DONE_ENV = "QS_LOGSCAN_MIGRATION_LEVEL_DONE"
LOGSCAN_STARTUP_MIGRATION_JOB_ID = "startup-logscan-migration"

session_ttl = _get_session_lifetime_seconds()
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=session_ttl)
app.config["SESSION_REFRESH_EACH_REQUEST"] = False
app.config["QS_SESSION_LIFETIME_DAYS"] = _get_session_lifetime_days()
app.config["QS_FLASK_SESSION_DIR"] = flask_cache_dir
app.config["SESSION_CACHELIB"] = FileSystemCache(cache_dir=flask_cache_dir, threshold=500, default_timeout=session_ttl)
app.config["SESSION_PERMANENT"] = True
app.config["SESSION_USE_SIGNER"] = False

app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16MB, adjust as needed
app.config["MAX_FORM_MEMORY_SIZE"] = 16 * 1024 * 1024  # 16 MB

SESSIONLESS_HEALTHCHECK_ENDPOINTS = {"kometa_status"}
SESSIONLESS_HEALTHCHECK_PATHS = {"/kometa-status"}


def _is_sessionless_request():
    if request.method != "GET":
        return False
    return (
        request.endpoint == "static"
        or request.path.startswith("/static/")
        or request.endpoint in SESSIONLESS_HEALTHCHECK_ENDPOINTS
        or request.path in SESSIONLESS_HEALTHCHECK_PATHS
    )


@app.before_request
def before_request():
    if _is_sessionless_request():
        return None

    # Assign user UUID if not already present
    if "qs_session_id" not in session:
        session["qs_session_id"] = str(uuid.uuid4())[:8]

    # Log request size if applicable
    if request.content_length:
        helpers.ts_log(f"Incoming request size: {request.content_length / 1024:.2f} KB", level="DEBUG")

    # Only applies to form-encoded POSTs
    if request.method == "POST" and (request.content_type or "").startswith("application/x-www-form-urlencoded"):
        try:
            form_data = request.form
            helpers.ts_log(f"Form field count: {len(form_data)}", level="DEBUG")
        except Exception as e:
            helpers.ts_log(f"Failed to parse form: {e}", level="ERROR")

    try:
        ua = request.user_agent
        user_agent_values = {
            "qs_user_agent": ua.string or "",
            "qs_user_agent_browser": ua.browser or "",
            "qs_user_agent_version": ua.version or "",
            "qs_user_agent_platform": ua.platform or "",
            "qs_user_agent_raw": request.headers.get("User-Agent", "") or "",
        }
        for key, value in user_agent_values.items():
            if session.get(key) != value:
                session[key] = value
    except Exception:
        pass


def _render_header_style_preview(font: str) -> str:
    if font == "none":
        return "No header will be added."
    return output.section_heading("Quickstart", font=font)


@app.route("/update-quickstart", methods=["POST"])
def update_quickstart():
    logs = []

    try:
        data = request.get_json(silent=True) or {}
        branch = data.get("branch", "master")

        result = helpers.perform_quickstart_update(app.root_path, branch=branch)
        logs.extend(result.get("log", []))
        status = 200 if result.get("success") else 500

        return (
            jsonify(
                {
                    "success": result.get("success", False),
                    "log": logs,
                    "branch": branch,
                }
            ),
            status,
        )

    except Exception as e:
        helpers.ts_log(f"Quickstart update failed: {e}", level="ERROR")
        logs.append("Exception during Quickstart update.")
        return jsonify({"success": False, "log": logs}), 500


@app.route("/check-quickstart-update", methods=["POST"])
def check_quickstart_update():
    try:
        version_info = helpers.check_for_update()
        app.config["VERSION_CHECK"] = version_info
        return jsonify({"success": True, "version_info": version_info})
    except Exception as e:
        helpers.ts_log(f"Quickstart update check failed: {e}", level="ERROR")
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Failed to check for Quickstart updates.",
                    "version_info": app.config.get("VERSION_CHECK") or {},
                }
            ),
            500,
        )


# Initialize Flask-Session
server_session = Session(app)
_save_server_session = app.session_interface.save_session


def _save_session_unless_sessionless_request(app_obj, session_obj, response):
    if has_request_context() and _is_sessionless_request():
        return None
    return _save_server_session(app_obj, session_obj, response)


app.session_interface.save_session = _save_session_unless_sessionless_request
server_thread = None
shutdown_event = threading.Event()

# Ensure json-schema files are up to date at startup
helpers.ensure_json_schema()
sanitized_section_count = database.sanitize_all_section_data()
if sanitized_section_count:
    helpers.ts_log(f"Sanitized transient config-manager fields from {sanitized_section_count} persisted section(s).", level="INFO")

parser = argparse.ArgumentParser(description="Run Quickstart Flask App")
parser.add_argument("--port", type=int, help="Specify the port number to run the server")
parser.add_argument("--debug", action="store_true", help="Enable debug mode")

if __name__ == "__main__":
    args = parser.parse_args()
else:
    args = argparse.Namespace(port=None, debug=False)

port = args.port if args.port else int(os.getenv("QS_PORT", "7171"))
running_port = port
app.config["QS_PORT"] = running_port
debug_mode = args.debug if args.debug else helpers.booler(os.getenv("QS_DEBUG", "0"))

helpers.ts_log(f"Running on port: {port} | Debug Mode: {'Enabled' if debug_mode else 'Disabled'}", level="INFO")


@app.route("/")
def start():
    return redirect(url_for("step", name="001-start"))


def _build_logscan_resolution_context(log_dir=None, include_candidate_files=True, run_keys=None):
    cache_entries = []
    run_key_filter = None
    if run_keys is not None:
        run_key_filter = {str(value or "").strip() for value in run_keys if str(value or "").strip()}
    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if isinstance(cache_logs, dict):
        for raw_path, entry in cache_logs.items():
            if not isinstance(entry, dict):
                continue
            if run_key_filter is not None and str(entry.get("run_key") or "").strip() not in run_key_filter:
                continue
            try:
                path = Path(raw_path).resolve()
            except Exception:
                continue
            if not path.exists() or not path.is_file():
                continue
            try:
                stats = path.stat()
            except Exception:
                continue
            location = _classify_logscan_file_location(path, log_dir=log_dir)
            is_compressed = _is_logscan_gzip_path(path)
            compressed_size = int(stats.st_size) if is_compressed else None
            original_size = entry.get("original_size")
            if original_size is None:
                original_size = entry.get("uncompressed_size")
            try:
                original_size = int(original_size) if original_size is not None else None
            except Exception:
                original_size = None
            if original_size is None and is_compressed:
                original_size = _get_logscan_gzip_original_size(path)
            cache_entries.append(
                {
                    "path": path,
                    "mtime": float(stats.st_mtime),
                    "size": int(stats.st_size),
                    "original_size": original_size,
                    "compressed_size": compressed_size,
                    "location": location,
                    "is_compressed": is_compressed,
                    "run_key": entry.get("run_key"),
                    "tool_name": _normalize_logscan_tool_name(entry.get("tool_name") or _detect_logscan_tool_from_path(path, log_dir=log_dir)),
                }
            )

    candidate_files = []
    if include_candidate_files:
        for path in _iter_logscan_candidate_files(log_dir=log_dir, include_archive=True, include_compressed=True):
            try:
                stats = path.stat()
            except Exception:
                continue
            is_compressed = _is_logscan_gzip_path(path)
            candidate_files.append(
                {
                    "path": path,
                    "mtime": float(stats.st_mtime),
                    "size": int(stats.st_size),
                    "original_size": _get_logscan_gzip_original_size(path) if is_compressed else int(stats.st_size),
                    "compressed_size": int(stats.st_size) if is_compressed else None,
                    "location": _classify_logscan_file_location(path, log_dir=log_dir),
                    "is_compressed": is_compressed,
                    "tool_name": _detect_logscan_tool_from_path(path, log_dir=log_dir),
                }
            )
    return {
        "cache_entries": cache_entries,
        "candidate_files": candidate_files,
        "candidate_files_scanned": bool(include_candidate_files),
        "run_key_filtered": run_key_filter is not None,
    }


def _logscan_match_sort_key(entry, log_dir=None):
    path = entry.get("path") if isinstance(entry, dict) else None
    location = entry.get("location") if isinstance(entry, dict) else None
    if not location and path:
        location = _classify_logscan_file_location(path, log_dir=log_dir)
    is_compressed = bool(entry.get("is_compressed")) if isinstance(entry, dict) else False
    if not is_compressed and path:
        is_compressed = _is_logscan_gzip_path(path)
    if location == "archive" and is_compressed:
        rank = 0
    elif location == "archive":
        rank = 1
    elif location == "live":
        rank = 3
    else:
        rank = 2
    return (rank, -float(entry.get("mtime", 0) or 0))


def _find_logscan_cache_entry_for_run(run_key):
    if not run_key:
        return None
    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if not isinstance(cache_logs, dict):
        return None
    matches = []
    for raw_path, entry in cache_logs.items():
        if not isinstance(entry, dict) or entry.get("run_key") != run_key:
            continue
        try:
            path = Path(raw_path).resolve()
        except Exception:
            continue
        if not path.exists() or not path.is_file():
            continue
        try:
            stats = path.stat()
            mtime = float(stats.st_mtime)
            size = int(stats.st_size)
        except Exception:
            mtime = float(entry.get("mtime", 0) or 0)
            size = int(entry.get("size", 0) or 0)
        is_compressed = _is_logscan_gzip_path(path)
        compressed_size = size if is_compressed else None
        original_size = entry.get("original_size")
        if original_size is None:
            original_size = entry.get("uncompressed_size")
        try:
            original_size = int(original_size) if original_size is not None else None
        except Exception:
            original_size = None
        if original_size is None and is_compressed:
            original_size = _get_logscan_gzip_original_size(path)
        matches.append(
            {
                "path": path,
                "mtime": mtime,
                "size": size,
                "original_size": original_size,
                "compressed_size": compressed_size,
                "location": _classify_logscan_file_location(path),
                "is_compressed": is_compressed,
                "run_key": entry.get("run_key"),
                "tool_name": _normalize_logscan_tool_name(entry.get("tool_name") or _detect_logscan_tool_from_path(path)),
            }
        )
    if not matches:
        return None
    matches.sort(key=_logscan_match_sort_key)
    return matches[0]


def _match_logscan_run_to_file(run_record, context=None, log_dir=None, allow_live_fallback=True):
    if not isinstance(run_record, dict):
        return None
    context = context or _build_logscan_resolution_context(log_dir=log_dir)
    run_key = run_record.get("run_key")
    run_tool_name = _normalize_logscan_tool_name(run_record.get("tool_name"))
    if run_key:
        cache_matches = [
            entry for entry in context.get("cache_entries", []) if entry.get("run_key") == run_key and _normalize_logscan_tool_name(entry.get("tool_name")) == run_tool_name
        ]
        if cache_matches:
            cache_matches.sort(key=lambda entry: _logscan_match_sort_key(entry, log_dir=log_dir))
            match = cache_matches[0]
            return {
                "path": match["path"],
                "location": match.get("location") or _classify_logscan_file_location(match["path"], log_dir=log_dir),
                "size": match.get("size"),
                "original_size": match.get("original_size"),
                "compressed_size": match.get("compressed_size"),
                "is_compressed": bool(match.get("is_compressed")),
                "mtime": match.get("mtime"),
                "source": "cache",
            }

    target_mtime = run_record.get("log_mtime")
    target_size = run_record.get("log_size")
    candidates = []
    for entry in context.get("candidate_files", []):
        if _normalize_logscan_tool_name(entry.get("tool_name")) != run_tool_name:
            continue
        if not allow_live_fallback and entry.get("location") == "live":
            continue
        size_matches = target_size is not None and entry.get("size") == target_size
        mtime_delta = None
        mtime_matches = False
        if target_mtime is not None:
            try:
                mtime_delta = abs(float(entry.get("mtime", 0)) - float(target_mtime))
                mtime_matches = mtime_delta <= 1.0
            except Exception:
                mtime_delta = None
        if not size_matches and not mtime_matches:
            continue
        rank = 0
        if size_matches:
            rank += 2
        if mtime_matches:
            rank += 2
        candidates.append((rank, mtime_delta if mtime_delta is not None else 999999, -entry.get("mtime", 0), entry))
    if not candidates:
        return None
    candidates.sort()
    match = candidates[0][3]
    return {
        "path": match["path"],
        "location": match.get("location") or _classify_logscan_file_location(match["path"], log_dir=log_dir),
        "size": match.get("size"),
        "original_size": match.get("original_size"),
        "compressed_size": match.get("compressed_size"),
        "is_compressed": bool(match.get("is_compressed")),
        "mtime": match.get("mtime"),
        "source": "fallback",
    }


def _resolve_logscan_run_log_info(run_key, run_record=None, context=None):
    if not run_key:
        return None
    run_tool_name = _normalize_logscan_tool_name(run_record.get("tool_name")) if isinstance(run_record, dict) else None
    cache_matches = []
    if isinstance(context, dict):
        cache_matches = [
            entry
            for entry in context.get("cache_entries", [])
            if entry.get("run_key") == run_key and (not run_tool_name or _normalize_logscan_tool_name(entry.get("tool_name")) == run_tool_name)
        ]
    else:
        direct_match = _find_logscan_cache_entry_for_run(run_key)
        if direct_match and (not run_tool_name or _normalize_logscan_tool_name(direct_match.get("tool_name")) == run_tool_name):
            cache_matches = [direct_match]
    if cache_matches:
        cache_matches.sort(key=_logscan_match_sort_key)
        match = cache_matches[0]
        location = match.get("location") or _classify_logscan_file_location(match["path"])
        if not (isinstance(run_record, dict) and location == "live"):
            return {
                "path": match["path"],
                "location": location,
                "size": match.get("size"),
                "original_size": match.get("original_size"),
                "compressed_size": match.get("compressed_size"),
                "is_compressed": bool(match.get("is_compressed")),
                "mtime": match.get("mtime"),
                "source": "cache",
            }
    run_record = run_record if isinstance(run_record, dict) else database.get_log_run(run_key)
    if not run_record:
        if cache_matches:
            match = cache_matches[0]
            return {
                "path": match["path"],
                "location": _classify_logscan_file_location(match["path"]),
                "size": match.get("size"),
                "original_size": match.get("original_size"),
                "compressed_size": match.get("compressed_size"),
                "is_compressed": bool(match.get("is_compressed")),
                "mtime": match.get("mtime"),
                "source": "cache",
            }
        return None
    full_context = context
    if isinstance(full_context, dict) and full_context.get("candidate_files_scanned") is False:
        info = None
    else:
        if not isinstance(full_context, dict) or not isinstance(full_context.get("candidate_files"), list) or not full_context.get("candidate_files"):
            full_context = _build_logscan_resolution_context(include_candidate_files=True)
        info = _match_logscan_run_to_file(run_record, context=full_context, allow_live_fallback=False)
    if info:
        return info
    if cache_matches:
        match = cache_matches[0]
        return {
            "path": match["path"],
            "location": _classify_logscan_file_location(match["path"]),
            "size": match.get("size"),
            "original_size": match.get("original_size"),
            "compressed_size": match.get("compressed_size"),
            "is_compressed": bool(match.get("is_compressed")),
            "mtime": match.get("mtime"),
            "source": "cache",
        }
    return None


def _resolve_logscan_run_log_path(run_key):
    info = _resolve_logscan_run_log_info(run_key)
    return info.get("path") if isinstance(info, dict) else None


def _resolve_logscan_run_archive_action_info(run_key, prefer_uncompressed=False):
    run_key = str(run_key or "").strip()
    if not run_key:
        return None
    run_record = database.get_log_run(run_key)
    run_tool_name = _normalize_logscan_tool_name(run_record.get("tool_name")) if isinstance(run_record, dict) else None
    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if isinstance(cache_logs, dict):
        archive_matches = []
        for raw_path, entry in cache_logs.items():
            if not isinstance(entry, dict) or entry.get("run_key") != run_key:
                continue
            try:
                path = Path(raw_path).resolve()
            except Exception:
                continue
            if not path.exists() or not path.is_file():
                continue
            location = _classify_logscan_file_location(path)
            if location != "archive":
                continue
            if run_tool_name and _normalize_logscan_tool_name(entry.get("tool_name") or _detect_logscan_tool_from_path(path)) != run_tool_name:
                continue
            try:
                stats = path.stat()
                size = int(stats.st_size)
                mtime = float(stats.st_mtime)
            except Exception:
                size = int(entry.get("size", 0) or 0)
                mtime = float(entry.get("mtime", 0) or 0)
            archive_matches.append(
                {
                    "path": path,
                    "location": location,
                    "size": size,
                    "mtime": mtime,
                    "source": "cache",
                    "is_compressed": _is_logscan_gzip_path(path),
                }
            )
        if archive_matches:
            if prefer_uncompressed:
                plain_matches = [item for item in archive_matches if not item.get("is_compressed")]
                if plain_matches:
                    plain_matches.sort(key=lambda item: item.get("mtime", 0), reverse=True)
                    return plain_matches[0]
            archive_matches.sort(key=lambda item: item.get("mtime", 0), reverse=True)
            return archive_matches[0]
    return None


def _delete_logscan_run_artifact(run_key):
    run_key = str(run_key or "").strip()
    if not run_key:
        return False, {"error": "run_key required"}, 400
    run_record = database.get_log_run(run_key)
    incomplete_run = None if run_record else _get_logscan_incomplete_run(run_key)
    if not run_record and not incomplete_run:
        return False, {"error": "Run not found.", "run_key": run_key}, 404
    target_run = run_record if run_record else incomplete_run
    info = _resolve_logscan_run_archive_action_info(run_key) or _resolve_logscan_run_log_info(run_key, run_record=target_run)
    if not info or not info.get("path"):
        return False, {"error": "Archived log file for this run could not be found.", "run_key": run_key}, 404
    if info.get("location") != "archive":
        return False, {"error": "Only archived logs can be deleted from Analytics.", "run_key": run_key}, 409
    deleted_file = False
    try:
        Path(info["path"]).unlink()
        deleted_file = True
    except FileNotFoundError:
        deleted_file = False
    except Exception as exc:
        return False, {"error": f"Failed to delete archived log: {exc}", "run_key": run_key}, 500

    if run_record:
        database.delete_log_run(run_key)
    # A copied live meta.log must remain hashed after its archive artifact is
    # deleted, otherwise the next analytics refresh would ingest it again.
    _remove_logscan_ingest_cache_entries(raw_path=str(Path(info["path"]).resolve()))
    return (
        True,
        {
            "success": True,
            "run_key": run_key,
            "deleted_file": deleted_file,
            "deleted_run": bool(run_record),
        },
        200,
    )


def _compress_logscan_run_artifact(run_key):
    run_key = str(run_key or "").strip()
    if not run_key:
        return False, {"error": "run_key required"}, 400
    run_record = database.get_log_run(run_key)
    incomplete_run = None if run_record else _get_logscan_incomplete_run(run_key)
    if not run_record and not incomplete_run:
        return False, {"error": "Run not found.", "run_key": run_key}, 404
    target_run = run_record if run_record else incomplete_run
    info = _resolve_logscan_run_archive_action_info(run_key, prefer_uncompressed=True) or _resolve_logscan_run_log_info(run_key, run_record=target_run)
    if not info or not info.get("path"):
        return False, {"error": "Archived log file for this run could not be found.", "run_key": run_key}, 404
    source_path = Path(info["path"])
    try:
        source_size = int(source_path.stat().st_size)
    except Exception:
        source_size = int(info.get("size", 0) or 0)
    if info.get("location") != "archive":
        return False, {"error": "Only archived logs can be compressed from Analytics.", "run_key": run_key}, 409
    if _is_logscan_gzip_path(source_path):
        return False, {"error": "Archived log is already compressed.", "run_key": run_key}, 409

    tool_name = _normalize_logscan_tool_name((target_run or {}).get("tool_name") or _detect_logscan_tool_from_path(source_path))
    archive_dir = _get_logscan_archive_dir(tool_name)
    compressed_path = _archive_log_file(source_path, archive_dir)
    if not compressed_path or not compressed_path.exists():
        return False, {"error": "Failed to compress archived log.", "run_key": run_key}, 500

    cache = _load_logscan_ingest_cache()
    cache_logs = cache.get("logs", {}) if isinstance(cache, dict) else {}
    if not isinstance(cache_logs, dict):
        cache_logs = {}
    source_key = str(source_path.resolve())
    compressed_key = str(compressed_path.resolve())
    cache_entry = cache_logs.pop(source_key, None)
    if not isinstance(cache_entry, dict):
        cache_entry = {
            "run_key": run_key,
            "run_complete": not bool(incomplete_run),
        }
    cache_entry["tool_name"] = tool_name
    try:
        compressed_stats = compressed_path.stat()
        cache_entry["mtime"] = compressed_stats.st_mtime
        cache_entry["size"] = compressed_stats.st_size
        cache_entry["compressed_size"] = compressed_stats.st_size
    except Exception:
        pass
    if source_size:
        cache_entry["original_size"] = int(cache_entry.get("original_size") or source_size)
    cache_entry["updated_at"] = datetime.now(timezone.utc).isoformat()
    cache_logs[compressed_key] = cache_entry
    cache["logs"] = cache_logs
    _save_logscan_ingest_cache(cache)

    return (
        True,
        {
            "success": True,
            "run_key": run_key,
            "compressed_file": True,
            "compressed_path": compressed_key,
        },
        200,
    )


def _annotate_logscan_runs(runs, context=None):
    if not isinstance(runs, list) or not runs:
        return [] if isinstance(runs, list) else []
    context = context or _build_logscan_resolution_context()
    annotated = []
    upload_results = portal_uploader.saved_run_results()
    for run in runs:
        if not isinstance(run, dict):
            continue
        row = dict(run)
        if str(row.get("tool_name") or "").strip().lower() == "imagemaid":
            row["config_name"] = _resolve_imagemaid_run_config_name(row)
        info = _resolve_logscan_run_log_info(row.get("run_key"), run_record=row, context=context)
        row["log_available"] = bool(info and info.get("path"))
        row["log_location"] = info.get("location") if info else "missing"
        row["log_resolved_size"] = info.get("size") if info and isinstance(info.get("size"), int) else row.get("log_size")
        row["log_original_size"] = info.get("original_size") if info and isinstance(info.get("original_size"), int) else row.get("log_size")
        row["log_compressed_size"] = info.get("compressed_size") if info and isinstance(info.get("compressed_size"), int) else None
        row["log_is_compressed"] = bool(info and (info.get("is_compressed") or (info.get("path") and _is_logscan_gzip_path(info["path"]))))
        row["log_can_delete"] = row["log_location"] == "archive" and row["log_available"]
        row["log_can_compress"] = row["log_location"] == "archive" and row["log_available"] and not row["log_is_compressed"]
        if _normalize_logscan_tool_name(row.get("tool_name")) in ("kometa", "imagemaid"):
            row["portal_upload"] = upload_results.get(row.get("run_key"))
            if not row["portal_upload"] and row["log_available"] and row["log_location"] in ("live", "archive"):
                row["portal_upload_pending"] = portal_uploader.restore_run_result(row.get("run_key"), info["path"])
        annotated.append(row)
    return annotated


@app.route("/logscan/trends/log", methods=["GET"])
def logscan_trends_log_download():
    run_key = request.args.get("run_key")
    if not run_key:
        return jsonify({"error": "run_key required"}), 400
    log_path = _resolve_logscan_run_log_path(run_key)
    if not log_path:
        return jsonify({"error": "Log file for this run could not be found."}), 404
    mimetype = "application/gzip" if _is_logscan_gzip_path(log_path) else "text/plain"
    return send_file(
        str(log_path),
        as_attachment=True,
        download_name=log_path.name,
        mimetype=mimetype,
    )


@app.route("/logscan/trends/log/delete", methods=["POST"])
def logscan_trends_log_delete():
    payload = request.get_json(silent=True) or {}
    raw_run_keys = payload.get("run_keys")
    if isinstance(raw_run_keys, list):
        run_keys = [str(value or "").strip() for value in raw_run_keys if str(value or "").strip()]
    else:
        run_key = str(payload.get("run_key", "")).strip()
        run_keys = [run_key] if run_key else []
    unique_run_keys = list(dict.fromkeys(run_keys))
    if not unique_run_keys:
        return jsonify({"error": "run_key required"}), 400

    deleted = []
    failures = []
    for run_key in unique_run_keys:
        success, result, status = _delete_logscan_run_artifact(run_key)
        if success:
            deleted.append(result)
        else:
            result["status"] = status
            failures.append(result)

    if not deleted and failures:
        first = failures[0]
        return jsonify({"success": False, "error": first.get("error"), "failures": failures}), int(first.get("status", 400))

    response = {
        "success": not failures,
        "deleted": len(deleted),
        "results": deleted,
        "deleted_file_count": sum(1 for item in deleted if item.get("deleted_file")),
        "deleted_run_count": sum(1 for item in deleted if item.get("deleted_run")),
        "failures": failures,
    }
    if len(unique_run_keys) == 1 and deleted:
        response["deleted_file"] = bool(deleted[0].get("deleted_file"))
        response["deleted_run"] = bool(deleted[0].get("deleted_run"))
    return jsonify(response)


@app.route("/logscan/trends/log/invalid/delete", methods=["POST"])
def logscan_trends_log_invalid_delete():
    invalid_entries = _get_logscan_invalid_archived_logs()
    if not invalid_entries:
        return jsonify({"success": True, "deleted": 0, "results": [], "failures": []})

    deleted = []
    failures = []
    for entry in invalid_entries:
        raw_path = entry.get("path")
        if not raw_path:
            failures.append({"error": "Invalid archived log path missing.", "name": entry.get("name"), "status": 500})
            continue
        path = Path(raw_path)
        deleted_file = False
        try:
            path.unlink()
            deleted_file = True
        except FileNotFoundError:
            deleted_file = False
        except Exception as exc:
            failures.append({"error": f"Failed to delete invalid archived log: {exc}", "name": entry.get("name"), "path": raw_path, "status": 500})
            continue
        _remove_logscan_ingest_cache_entries(raw_path=str(path.resolve()))
        deleted.append(
            {
                "name": entry.get("name"),
                "path": raw_path,
                "tool_name": entry.get("tool_name"),
                "reason": entry.get("reason"),
                "deleted_file": deleted_file,
            }
        )

    if not deleted and failures:
        first = failures[0]
        return jsonify({"success": False, "error": first.get("error"), "failures": failures}), int(first.get("status", 500))

    return jsonify(
        {
            "success": not failures,
            "deleted": len(deleted),
            "deleted_file_count": sum(1 for item in deleted if item.get("deleted_file")),
            "results": deleted,
            "failures": failures,
        }
    )


@app.route("/logscan/trends/log/compress", methods=["POST"])
def logscan_trends_log_compress():
    payload = request.get_json(silent=True) or {}
    raw_run_keys = payload.get("run_keys")
    if isinstance(raw_run_keys, list):
        run_keys = [str(value or "").strip() for value in raw_run_keys if str(value or "").strip()]
    else:
        run_key = str(payload.get("run_key", "")).strip()
        run_keys = [run_key] if run_key else []
    unique_run_keys = list(dict.fromkeys(run_keys))
    if not unique_run_keys:
        return jsonify({"error": "run_key required"}), 400

    compressed = []
    failures = []
    for run_key in unique_run_keys:
        success, result, status = _compress_logscan_run_artifact(run_key)
        if success:
            compressed.append(result)
        else:
            result["status"] = status
            failures.append(result)

    if not compressed and failures:
        first = failures[0]
        return jsonify({"success": False, "error": first.get("error"), "failures": failures}), int(first.get("status", 400))

    response = {
        "success": not failures,
        "compressed": len(compressed),
        "results": compressed,
        "failures": failures,
    }
    if len(unique_run_keys) == 1 and compressed:
        response["compressed_file"] = bool(compressed[0].get("compressed_file"))
        response["compressed_path"] = compressed[0].get("compressed_path")
    return jsonify(response)


@app.route("/step/<name>", methods=["GET", "POST"])
def step(name):
    if name == "130-trakt":
        page_info = {
            "title": "Trakt Support Removed",
            "template_name": "130-trakt-retired",
            "template_uses_module": False,
            "suppress_page_script": True,
            "plex_valid": False,
            "tmdb_valid": False,
            "libs_valid": False,
            "sett_valid": False,
            "yaml_valid": False,
            "save_error": None,
        }
        return render_template("trakt-retired.html", page_info=page_info), 410
    page_info = {}
    header_style = "single line"
    save_error = None
    autosave_only = request.method == "POST" and request.headers.get("X-QS-Autosave-Only") == "1"
    if name == "900-final":
        return redirect(url_for("step", name="900-kometa"), code=302)
    persistence.ensure_session_config_name()
    requested_query_config = request.args.get("config_name")
    if request.method == "GET" and requested_query_config:
        normalized_query_config = helpers.normalize_config_name_for_storage(requested_query_config)
        available_query_configs = database.get_unique_config_names() or []
        if normalized_query_config in available_query_configs:
            session["config_name"] = normalized_query_config
    previous_config = session.get("config_name")

    posted_config = request.form.get("configSelector")
    posted_new_config_name = request.form.get("newConfigName")
    if posted_config == "add_config" and posted_new_config_name:
        posted_config = posted_new_config_name.strip()

    # Ensure saves happen against the currently selected config.
    if request.method == "POST" and posted_config:
        session["config_name"] = posted_config

    if request.method == "POST":
        path_errors = path_validation.validate_payload(request.form)
        url_errors = url_validation.validate_payload(request.form)
        validation_errors = path_errors + url_errors
        if "plex_db_cache" in request.form:
            from modules.plex_db_cache import cache_error

            cache_issue = cache_error(request.form.get("plex_db_cache"), helpers.get_kometa_local_version(helpers.get_kometa_root_path()))
            if cache_issue:
                validation_errors.append(cache_issue)
        save_source, save_source_name = persistence.extract_names(request.referrer or name)
        normalized_library_payload = None
        if save_source_name == "libraries":
            clean_payload = persistence.clean_form_data(request.form)
            incoming_libraries = helpers.build_config_dict("libraries", clean_payload).get("libraries", {})
            incoming_libraries = _merge_libraries_payload_for_partial_step_save(incoming_libraries)
            selected_library_ids = _selected_library_ids_from_libraries_data(incoming_libraries)
            validation_errors += _validate_library_collection_files(incoming_libraries, selected_library_ids)
            validation_errors += _validate_library_metadata_files(incoming_libraries, selected_library_ids)
            validation_errors += _validate_library_overlay_files(incoming_libraries, selected_library_ids)
            validation_errors += _validate_shared_playlist_files(incoming_libraries)
            validation_errors += _validate_library_auto_sort_hubs(incoming_libraries, selected_library_ids)
            validation_errors += seerr_support.validate_library_settings(incoming_libraries, selected_library_ids)
            validation_errors += library_scheduling.validate_library_settings(incoming_libraries, selected_library_ids)
            for lib_id in selected_library_ids:
                override_result = _validate_library_service_overrides(lib_id, incoming_libraries)
                if not override_result.get("valid") and not override_result.get("skipped"):
                    validation_errors += list(override_result.get("errors") or [])
            if not validation_errors:
                normalized_library_payload, normalization_errors, _ = _normalize_library_file_entries_payload(
                    incoming_libraries,
                    session.get("config_name") or request.form.get("config_name") or request.form.get("configSelector"),
                    validate_local=False,
                )
                if normalization_errors:
                    validation_errors += normalization_errors
                else:
                    normalized_library_payload, playlist_file_errors = _normalize_shared_playlist_file_entries_payload(
                        normalized_library_payload,
                        session.get("config_name") or request.form.get("config_name") or request.form.get("configSelector"),
                        validate_local=False,
                    )
                    if playlist_file_errors:
                        validation_errors += playlist_file_errors
        elif save_source_name == "settings" and not _is_valid_auto_sort_hubs_value(request.form.get("auto_sort_hubs")):
            validation_errors.append("auto_sort_hubs must be one of: sort_title, sort_title.desc, alpha, alpha.desc, configured, configured.desc, random")
        if validation_errors:
            save_error = "Invalid values: " + " ".join(validation_errors)
        else:
            if save_source_name == "imagemaid":
                request_payload = request.form.to_dict(flat=True)
                request_payload["config_name"] = session.get("config_name") or request_payload.get("config_name") or request_payload.get("configSelector")
                config_name = _resolve_request_config_name(request_payload)
                existing_settings, _existing_section = _get_imagemaid_settings_section(config_name)
                was_validated = helpers.booler(existing_settings.get("validated", False))
                # Step navigation posts the page's native form field names (imagemaid_*),
                # unlike the JSON autosave/validate routes, so save those directly.
                form_payload = dict(request.form)
                form_payload["config_name"] = config_name
                changed = False
                if form_payload:
                    _saved_payload, changed = _save_imagemaid_settings_for_config(config_name, form_payload)
                _settings_after, section_data = _get_imagemaid_settings_section(config_name)
                if changed and was_validated:
                    _persist_imagemaid_validation(
                        config_name,
                        section_data,
                        False,
                        reason="config_changed",
                        details="Configuration changed. Validate ImageMaid again.",
                    )
            elif save_source_name == "libraries" and normalized_library_payload is not None:
                libraries_form = {key: (request.form.getlist(key) if len(request.form.getlist(key)) > 1 else request.form.get(key)) for key in request.form}
                libraries_form.update(normalized_library_payload)
                persistence.save_settings("025-libraries", libraries_form)
            else:
                persistence.save_settings(request.referrer, request.form)
            header_style = request.form.get("header_style", "single line")

        if autosave_only:
            if save_error:
                return jsonify(success=False, error=save_error), 400
            return jsonify(success=True, config_name=session.get("config_name"))

    # --- Detect config change ---
    selected_config = request.form.get("configSelector") or previous_config
    new_config_name = request.form.get("newConfigName")

    if selected_config == "add_config" and new_config_name:
        selected_config = new_config_name.strip()

    if not selected_config:
        selected_config = previous_config or namesgenerator.get_random_name()

    config_changed = selected_config != previous_config

    # Retrieve available fonts (ensuring "none" and "single line" are always included)
    available_fonts = helpers.get_pyfiglet_fonts()

    page_info["available_fonts"] = available_fonts

    # Retrieve stored settings from DB
    saved_settings = persistence.retrieve_settings(name)  # Retrieve from DB

    saved_header_style = None
    if "kometa" in saved_settings and "header_style" in saved_settings["kometa"]:
        saved_header_style = saved_settings["kometa"]["header_style"]
    elif "final" in saved_settings and "header_style" in saved_settings["final"]:
        saved_header_style = saved_settings["final"]["header_style"]
    if saved_header_style is not None:
        header_style = saved_header_style

    if header_style == "single_line":
        header_style = "single line"

    if header_style is None:
        header_style = "single line" if "single line" in available_fonts else "standard"

    # Ensure the selected font is valid
    if header_style not in available_fonts:
        header_style = "single line" if "single line" in available_fonts else "standard"

    page_info["header_style"] = header_style  # Now properly restored

    # Get selected config from form data (sent from the dropdown)
    selected_config = request.form.get("configSelector")  # Comes from the dropdown
    new_config_name = request.form.get("newConfigName")  # If "Add Config" is used

    # If "Add Config" is selected, use newConfigName instead
    if selected_config == "add_config" and new_config_name:
        selected_config = new_config_name.strip()

    # If no config is selected, fall back to the session or generate a new one
    if not selected_config:
        selected_config = session.get("config_name") or namesgenerator.get_random_name()

    # Update session with the chosen config
    session["config_name"] = selected_config
    page_info["config_name"] = selected_config
    page_info["running_port"] = running_port
    page_info["qs_debug"] = app.config["QS_DEBUG"]
    page_info["qs_theme"] = app.config.get("QS_THEME", "kometa")
    page_info["qs_optimize_defaults"] = app.config.get("QS_OPTIMIZE_DEFAULTS", True)
    page_info["qs_config_history"] = app.config.get("QS_CONFIG_HISTORY", 0)
    page_info["qs_kometa_log_keep"] = app.config.get("QS_KOMETA_LOG_KEEP", 0)
    page_info["qs_imagemaid_log_keep"] = app.config.get("QS_IMAGEMAID_LOG_KEEP", 0)
    page_info["qs_logscan_auto_upload_kometa"] = app.config.get("QS_LOGSCAN_AUTO_UPLOAD_KOMETA", False)
    page_info["qs_logscan_auto_upload_imagemaid"] = app.config.get("QS_LOGSCAN_AUTO_UPLOAD_IMAGEMAID", False)
    page_info["qs_session_lifetime_days"] = app.config.get("QS_SESSION_LIFETIME_DAYS", 30)
    page_info["qs_flask_session_dir"] = app.config.get("QS_FLASK_SESSION_DIR", "")
    _, test_libs_path, test_libs_tmp, _, _ = _resolve_test_libraries_paths(helpers.get_app_root())
    page_info["qs_test_libs_path"] = test_libs_path
    page_info["qs_test_libs_tmp"] = test_libs_tmp
    page_info["header_style"] = header_style
    page_info["save_error"] = save_error
    page_info["template_name"] = name
    page_info["template_uses_module"] = name in MODULE_PAGE_SCRIPTS
    page_info.update(_build_kometa_install_context(selected_config))
    settings_payload = persistence.retrieve_settings("150-settings") or {}
    settings_section = settings_payload.get("settings", {}) if isinstance(settings_payload, dict) else {}
    custom_repo_setting = str(settings_section.get("custom_repo") or "").strip()
    custom_repo_base = validations._normalize_custom_repo_base(custom_repo_setting) or ""
    page_info["settings_custom_repo"] = custom_repo_setting
    page_info["settings_custom_repo_base"] = custom_repo_base
    if "shutdown_nonce" not in session:
        session["shutdown_nonce"] = secrets.token_urlsafe(16)
    if "restart_nonce" not in session:
        session["restart_nonce"] = secrets.token_urlsafe(16)
    page_info["shutdown_nonce"] = session["shutdown_nonce"]
    page_info["restart_nonce"] = session["restart_nonce"]
    if name == "905-analytics":
        return redirect(url_for("logscan_trends_page"))

    # Generate a placeholder name for "Add Config"
    page_info["new_config_name"] = namesgenerator.get_random_name()

    # Fetch available configurations from the database
    available_configs = database.get_unique_config_names() or []

    # Ensure the selected config is either in the dropdown or newly created
    if selected_config not in available_configs:
        page_info["new_config_name"] = selected_config  # Use the new config name

    file_list = helpers.get_menu_list()
    template_list = helpers.get_template_list()
    progress_excludes = {"sponsor", "analytics"}
    progress_keys = [key for key in template_list if template_list[key].get("raw_name") not in progress_excludes]
    total_steps = len(progress_keys)

    stem, num, b = helpers.get_bits(name)

    try:
        item = template_list[num]
    except (ValueError, IndexError, KeyError):
        if app.config["QS_DEBUG"]:
            helpers.ts_log(f"Invalid step name '{name}' (stem={stem}, num={num}, b={b}).", level="ERROR")
        return abort(404)

    if num in progress_keys and total_steps:
        progress_index = progress_keys.index(num)
    else:
        progress_index = max(total_steps - 1, 0)
    page_info["progress"] = round(((progress_index + 1) / total_steps) * 100) if total_steps else 0
    page_info["title"] = item["name"]
    page_info["next_page"] = item["next"]
    page_info["prev_page"] = item["prev"]

    try:
        # Only split if the value is not None or empty
        if page_info["next_page"]:
            next_num = page_info["next_page"].split("-")[0]
            page_info["next_page_name"] = template_list.get(next_num, {}).get("name", "Next")
        else:
            page_info["next_page_name"] = "Next"

        if page_info["prev_page"]:
            prev_num = page_info["prev_page"].split("-")[0]
            page_info["prev_page_name"] = template_list.get(prev_num, {}).get("name", "Previous")
        else:
            page_info["prev_page_name"] = "Previous"

    except Exception as e:
        if app.config["QS_DEBUG"]:
            helpers.ts_log(f"Failed to get page names: {e}", level="ERROR")
        page_info["next_page_name"] = "Next"
        page_info["prev_page_name"] = "Previous"

    # Retrieve data from storage
    data = persistence.retrieve_settings(name)
    debug_dir = os.path.join(helpers.CONFIG_DIR, "debug_logs")
    os.makedirs(debug_dir, exist_ok=True)

    debug_path = os.path.join(debug_dir, f"{name}_retrieved_data.json")

    if app.config["QS_DEBUG"]:
        with open(debug_path, "w", encoding="utf-8") as f:
            debug_data = {**data, "listrr": {"apikey": "(redacted)"}} if name == "061-listrr" else data
            json.dump(debug_data, f, indent=2, ensure_ascii=False)

        helpers.ts_log(f"Raw data written to {debug_path}", level="DEBUG")

    # Check for kometa_root
    if "kometa_root" not in session:
        session["kometa_root"] = app.config.get("KOMETA_ROOT", "")

    # Fetch Plex settings (reuse already loaded payload on Plex step)
    all_libraries = data if name == "010-plex" else persistence.retrieve_settings("010-plex")

    # Ensure 'plex' key exists before accessing sub-keys
    plex_data = all_libraries.get("plex", {})

    cached_user_list = plex_data.get("tmp_user_list", "")
    if isinstance(cached_user_list, str):
        has_cached_user_list = any(user.strip() for user in cached_user_list.split(","))
    elif isinstance(cached_user_list, list):
        has_cached_user_list = any(str(user).strip() for user in cached_user_list)
    else:
        has_cached_user_list = False

    plex_url = plex_data.get("url")
    plex_token = plex_data.get("token")
    dummy_plex = persistence.get_dummy_data("plex") or {}
    has_plex_credentials = bool(
        plex_url and plex_token and str(plex_url).strip() != str(dummy_plex.get("url", "")).strip() and str(plex_token).strip() != str(dummy_plex.get("token", "")).strip()
    )
    settings_needs_user_refresh = name == "150-settings" and not has_cached_user_list and has_plex_credentials

    # --- Refresh Plex data if needed ---
    should_refresh_plex = name in ["010-plex", "025-libraries", "900-kometa"] or config_changed or settings_needs_user_refresh
    if should_refresh_plex:
        if all_libraries.get("validated") or settings_needs_user_refresh:
            if settings_needs_user_refresh and app.config["QS_DEBUG"]:
                helpers.ts_log("Auto-refreshing Plex cache for settings page because tmp_user_list is empty.", level="DEBUG")
            refresh_plex_libraries()
            all_libraries = persistence.retrieve_settings("010-plex")
            plex_data = all_libraries.get("plex", {})
            if name == "025-libraries":
                # Re-read after migration may have renamed old name-based keys to ID-based keys.
                data = persistence.retrieve_settings(name)

    telemetry_payload = {}
    try:
        telemetry_section = database.retrieve_section_data(name=selected_config, section="plex_telemetry")
        if telemetry_section and isinstance(telemetry_section[2], dict):
            telemetry_payload = telemetry_section[2].get("plex_telemetry", {}) or {}
    except Exception:
        telemetry_payload = {}
    telemetry = {"plex_telemetry": telemetry_payload}

    # If telemetry is fresher in plex_data, use that
    telemetry_data = plex_data.get("telemetry")
    if not isinstance(telemetry_data, dict) or "plex_pass" not in telemetry_data:
        telemetry_data = telemetry_payload

        # Fallback if DB is also missing it
        if not isinstance(telemetry_data, dict) or "plex_pass" not in telemetry_data:
            telemetry_data = {
                "plex_pass": None,
                "server_name": "Unavailable",
                "version": "Unavailable",
                "platform": "Unavailable",
                "update_channel": "Unavailable",
                "libraries": {},
            }
            helpers.ts_log(f"Telemetry fallback triggered due to missing or invalid telemetry for config: {selected_config}", level="WARNING")
    else:
        if app.config["QS_DEBUG"]:
            helpers.ts_log("Using telemetry from fresh plex_data", level="DEBUG")

    page_info["telemetry"] = telemetry_data

    # Extract the movie and show libraries by Plex section ID with display-name lookup.
    _lib_name_map = persistence.get_library_names("010-plex")
    movie_libraries_raw = plex_data.get("tmp_movie_libraries", "")
    show_libraries_raw = plex_data.get("tmp_show_libraries", "")

    if app.config["QS_DEBUG"]:
        helpers.ts_log("Extracted movie libraries:", movie_libraries_raw, level="DEBUG")
        helpers.ts_log("Extracted show libraries:", show_libraries_raw, level="DEBUG")

    movie_libraries = [
        {
            "id": f"mov-library_{lib_id}",
            "name": _lib_name_map.get(str(lib_id), f"Library {lib_id}"),
            "type": "movie",
        }
        for lib_id in persistence.decode_library_ids(movie_libraries_raw)
        if lib_id
    ]

    show_libraries = [
        {
            "id": f"sho-library_{lib_id}",
            "name": _lib_name_map.get(str(lib_id), f"Library {lib_id}"),
            "type": "show",
        }
        for lib_id in persistence.decode_library_ids(show_libraries_raw)
        if lib_id
    ]

    if name == "025-libraries" and (not movie_libraries or not show_libraries):
        telemetry_movies, telemetry_shows = _library_lists_from_telemetry(telemetry_data)
        if not movie_libraries:
            movie_libraries = telemetry_movies
        if not show_libraries:
            show_libraries = telemetry_shows

    # Ensure `libraries` dictionary exists
    if "libraries" not in data:
        data["libraries"] = {}

    # Ensure `mov-template_variables` and `sho-template_variables` exist inside `libraries`
    if "mov-template_variables" not in data["libraries"]:
        data["libraries"]["mov-template_variables"] = {}

    if "sho-template_variables" not in data["libraries"]:
        data["libraries"]["sho-template_variables"] = {}

    if app.config["QS_DEBUG"]:
        helpers.ts_log("************************************************************************", level="DEBUG")
        helpers.ts_log(f"Data retrieved for {name}", level="DEBUG")

    (
        page_info["plex_valid"],
        page_info["tmdb_valid"],
        page_info["libs_valid"],
        page_info["sett_valid"],
    ) = persistence.check_minimum_settings()

    (
        page_info["notifiarr_available"],
        page_info["gotify_available"],
        page_info["ntfy_available"],
        page_info["apprise_available"],
    ) = persistence.notification_systems_available()

    # Ensure template variables exist
    if "mov-template_variables" not in data:
        data["mov-template_variables"] = {}
    if "sho-template_variables" not in data:
        data["sho-template_variables"] = {}

    # Ensure these are lists
    plex_data["tmp_movie_libraries"] = persistence.decode_library_ids(plex_data.get("tmp_movie_libraries", ""))
    plex_data["tmp_show_libraries"] = persistence.decode_library_ids(plex_data.get("tmp_show_libraries", ""))
    plex_data["tmp_music_libraries"] = persistence.decode_library_ids(plex_data.get("tmp_music_libraries", ""))
    plex_data["tmp_library_names"] = persistence.get_library_names("010-plex")
    plex_data["tmp_user_list"] = plex_data.get("tmp_user_list", "").split(",") if isinstance(plex_data.get("tmp_user_list"), str) else []

    # Ensure correct rendering for the Kometa page
    config_name = session.get("config_name") or page_info.get("config_name", "default")
    if app.config["QS_DEBUG"]:
        helpers.ts_log(f"Start render_template for {name}", level="DEBUG")

    start_time = time.perf_counter()

    # The Libraries page lazy-loads the actual library card via
    # /library_fragment/<id>. Avoid loading the multi-MB collection/overlay
    # payload during the initial picker-only render; the fragment route still
    # loads the full payload when a card is requested.
    needs_library_payload = False
    attribute_config = {}
    collection_config = []
    overlay_config = []
    service_validations = {
        "plex": False,
        "tmdb": False,
        "omdb": False,
        "mdblist": False,
        "floppy": False,
        "serializd": False,
        "anidb": False,
        "mal": False,
        "tracearr": False,
    }
    overlay_fonts = []
    image_data = {}
    service_validation_sources = [
        ("010-plex", "plex"),
        ("020-tmdb", "tmdb"),
        ("035-tracearr", "tracearr"),
        ("050-omdb", "omdb"),
        ("060-mdblist", "mdblist"),
        ("065-serializd", "serializd"),
        ("067-floppy", "floppy"),
        ("100-anidb", "anidb"),
        ("140-mal", "mal"),
    ]
    for section, key in service_validation_sources:
        settings = persistence.retrieve_settings(section)
        service_validations[key] = helpers.booler(settings.get("validated", False))

    if needs_library_payload:
        helpers.ts_log("Loading attribute_config...", level="TIMING")
        attribute_config = helpers.load_quickstart_config("quickstart_attributes.json")
        helpers.ts_log("Loading collection_config...", level="TIMING")
        collection_config = helpers.load_quickstart_config("quickstart_collections.json")
        helpers.ts_log("Loading overlay_config...", level="TIMING")
        overlay_config = helpers.load_quickstart_overlay_config()
        helpers.ts_log("Loading preview image data...", level="TIMING")
        image_data = _build_preview_image_data()
        overlay_fonts = list_overlay_fonts()

    workspace_status = _build_workspace_status_context(config_name, file_list, available_configs=available_configs)
    jump_to_validations = workspace_status.get("jump_to_validations", {})
    step_statuses = workspace_status.get("step_statuses", {})
    section_statuses = workspace_status.get("section_statuses", {})

    if name == "915-imagemaid":
        imagemaid_section = data.get("imagemaid", {}) if isinstance(data.get("imagemaid"), dict) else {}
        imagemaid_state = _probe_imagemaid_root_state(helpers.get_imagemaid_root_path())
        imagemaid_section_row = database.retrieve_section_data(config_name, "imagemaid")
        imagemaid_section_validated = helpers.booler(imagemaid_section_row[0]) if imagemaid_section_row else False
        page_info["imagemaid_root"] = str(helpers.get_imagemaid_root_path())
        page_info["imagemaid_branch_override"] = helpers.normalize_imagemaid_branch_override(imagemaid_section.get("branch_override"))
        page_info["imagemaid_mode"] = str(imagemaid_section.get("mode") or "report").strip().lower() or "report"
        page_info["imagemaid_validated"] = imagemaid_section_validated
        page_info["imagemaid_supports_no_verify_ssl"] = bool(imagemaid_state.get("supports_no_verify_ssl"))
        page_info["imagemaid_supports_overlays_only"] = bool(imagemaid_state.get("supports_overlays_only"))

    if name == "900-kometa":
        page_info["kometa_integrity"] = current_integrity()
        page_info["kometa_integrity_lines"] = format_integrity(page_info["kometa_integrity"])
        validation_meta = []
        validation_groups = []
        validation_bulk_rollup = None
        validation_bulk_rollup_at = None
        try:
            stored_validation = database.retrieve_section_data(config_name, "validation_summary")
            stored_payload = stored_validation[2] if stored_validation else None
            if isinstance(stored_payload, dict):
                validation_bulk_rollup = stored_payload.get("summary_text")
                validation_bulk_rollup_at = stored_payload.get("updated_at")
        except Exception:
            validation_bulk_rollup = None
            validation_bulk_rollup_at = None

        final_gate = _build_final_gate(workspace_status, file_list, validation_bulk_rollup_at)
        template_keys_for_rollup = [file.rsplit(".", 1)[0] for file, _ in file_list]
        validation_rollup = None
        validation_rollup_summary = {}
        validation_rollup_state = "unknown"
        validation_rollup_at = None
        if final_gate.get("stage") != "todo":
            template_display_names = {file.rsplit(".", 1)[0]: display_name for file, display_name in file_list}
            validation_group_specs = [
                ("setup", "Setup", workspace_status.get("required_keys", [])),
                ("optional", "Optional Services", workspace_status.get("optional_keys", [])),
                ("apps", "Apps", ["900-kometa", "915-imagemaid"]),
                ("insights", "Insights", ["905-analytics"]),
                ("other", "Other", ["910-sponsor"]),
            ]
            seen_validation_keys = set()

            def build_validation_entry(template_key, group_key):
                settings = persistence.retrieve_settings(template_key)
                has_validation = template_key in QS_VALIDATION_STEP_KEYS or template_key == "001-start"
                validation_status = None
                validation_reason = None
                validation_details = None
                validation_updated_at = None
                stored_validated = None
                stored_validated_at = None
                if has_validation:
                    section_name = "kometa" if template_key == "001-start" else template_key.split("-", 1)[1]
                    stored_section = database.retrieve_section_data(config_name, section_name)
                    if stored_section:
                        stored_validated = stored_section[0]
                    stored_payload = stored_section[2] if stored_section else None
                    if isinstance(stored_payload, dict):
                        validation_status = stored_payload.get("validation_status")
                        validation_reason = stored_payload.get("validation_reason")
                        validation_details = stored_payload.get("validation_details")
                        validation_updated_at = stored_payload.get("validation_updated_at")
                        stored_validated = stored_payload.get("validated", stored_validated)
                        stored_validated_at = stored_payload.get("validated_at")
                if not validation_status and has_validation:
                    if helpers.booler(stored_validated) or helpers.booler(settings.get("validated", False)):
                        validation_status = "validated"
                    elif stored_validated_at or settings.get("validated_at"):
                        validation_status = "failed"
                if not validation_updated_at and has_validation:
                    validation_updated_at = stored_validated_at or settings.get("validated_at")

                validated = validation_status == "validated" or helpers.booler(stored_validated) or helpers.booler(settings.get("validated", False))
                validated_at = validation_updated_at or stored_validated_at or settings.get("validated_at", "")
                validation_result = ""
                if validation_status:
                    label = validation_status.capitalize()
                    if validation_reason:
                        pretty = VALIDATION_REASON_LABELS.get(validation_reason, validation_reason.replace("_", " "))
                        detail_text = ""
                        if isinstance(validation_details, (list, tuple)):
                            detail_text = ", ".join(str(item) for item in validation_details if str(item))
                        elif validation_details is not None:
                            detail_text = str(validation_details)
                        if detail_text:
                            validation_result = f"{label}: {pretty}: {detail_text}"
                        else:
                            validation_result = f"{label}: {pretty}"
                    else:
                        validation_result = label

                pill_state = "neutral"
                if validated:
                    pill_state = "validated"
                elif validation_status == "failed":
                    pill_state = "unvalidated"

                return {
                    "key": template_key,
                    "label": template_display_names.get(template_key, template_key),
                    "page": template_key,
                    "group_key": group_key,
                    "has_validation": has_validation,
                    "validated": validated if has_validation else None,
                    "validated_at": validated_at if has_validation else "",
                    "validation_updated_at": validation_updated_at if has_validation else "",
                    "validation_result": validation_result,
                    "pill_state": pill_state,
                }

            for group_key, group_label, group_keys in validation_group_specs:
                group_entries = []
                for template_key in group_keys:
                    if template_key in seen_validation_keys:
                        continue
                    has_validation = template_key in QS_VALIDATION_STEP_KEYS or template_key == "001-start"
                    if not has_validation:
                        continue
                    entry = build_validation_entry(template_key, group_key)
                    validation_meta.append(entry)
                    group_entries.append(entry)
                    seen_validation_keys.add(template_key)
                if group_entries:
                    validation_groups.append({"key": group_key, "label": group_label, "entries": group_entries})
            live_rollup = _build_live_validation_rollup(step_statuses, template_keys_for_rollup)
            validation_rollup = live_rollup.get("summary_text")
            validation_rollup_summary = live_rollup.get("counts", {})
            validation_rollup_state = live_rollup.get("state", "unknown")
            validation_rollup_at = _latest_iso_timestamp([entry.get("validation_updated_at") for entry in validation_meta])
        validated = False
        validation_error = None
        config_data = {}
        yaml_content = ""
        validation_errors = []
        validation_summary = []
        saved_filename = ""

        if final_gate.get("can_build_config"):
            validated, validation_error, config_data, yaml_content, validation_errors = output.build_config(header_style, config_name=config_name)
            if isinstance(config_data, dict):
                config_data, _normalized_changed, normalization_errors = _normalize_generated_config_library_files(config_data, config_name)
                if normalization_errors:
                    validation_errors = list(validation_errors or []) + normalization_errors
                    validated = False
                if _normalized_changed or not isinstance(yaml_content, str) or not yaml_content.strip():
                    yaml_content = _dump_yaml_text(config_data)
            from modules.plex_db_cache import config_cache_error

            cache_issue = config_cache_error(importer.load_yaml_config(yaml_content), helpers.get_kometa_local_version(helpers.get_kometa_root_path()))
            if cache_issue:
                validation_errors = list(validation_errors or []) + [cache_issue]
                validation_error = cache_issue
                validated = False
            validation_summary = build_validation_summary(validation_errors)
            used_fonts = helpers.collect_font_references(config_data)
            if not cache_issue:
                saved_filename = helpers.save_to_named_config(yaml_content, config_name, used_fonts)
            final_gate["config_valid"] = bool(validated)
            final_gate["stage"] = "kometa" if validated else "config"
        elif final_gate.get("stage") == "freshness":
            try:
                rollup_failed = int(validation_rollup_summary.get("failed") or 0)
                rollup_validated = int(validation_rollup_summary.get("validated") or 0)
            except (TypeError, ValueError):
                rollup_failed = 0
                rollup_validated = 0
            if rollup_failed > 0:
                validation_rollup_state = "error"
            elif rollup_validated > 0:
                validation_rollup_state = "ok"
            else:
                validation_rollup_state = "unknown"
            if not validation_bulk_rollup:
                validation_bulk_rollup = f"Validation is stale. Validate All has not completed in the last {QS_FINAL_VALIDATION_TTL_HOURS} hours."
        page_info["saved_filename"] = saved_filename
        page_info["yaml_valid"] = validated
        page_info["quickstart_root"] = helpers.get_app_root()
        page_info["kometa_sync_target_display"] = str((helpers.get_kometa_config_dir() / saved_filename).resolve()) if saved_filename else ""
        kometa_log_dir = helpers.get_kometa_log_dir()
        page_info["kometa_log_dir_exists"] = bool(kometa_log_dir.exists())
        page_info["kometa_log_dir_resolved_display"] = str(kometa_log_dir.resolve()) if kometa_log_dir else ""
        kometa_is_running = helpers.is_kometa_running()
        incomplete_resume_hint = None if kometa_is_running else _build_latest_incomplete_resume_hint()
        session["yaml_content"] = yaml_content
        library_settings = persistence.retrieve_settings("025-libraries").get("libraries", {})
        movie_libraries = []
        show_libraries = []
        library_dropdown = []

        for key, value in library_settings.items():
            if key.startswith("mov-library_") and key.endswith("-library"):
                movie_libraries.append({"id": key.split("-library")[0], "name": value, "type": "movie"})
            elif key.startswith("sho-library_") and key.endswith("-library"):
                show_libraries.append({"id": key.split("-library")[0], "name": value, "type": "show"})

        if saved_filename:
            try:
                config_path = Path(helpers.CONFIG_DIR) / saved_filename
                config_for_dropdown = _load_progress_config(config_path)
                library_dropdown = _get_progress_library_list(config_data=config_for_dropdown)
            except Exception:
                library_dropdown = []
        if not library_dropdown:
            library_dropdown = movie_libraries + show_libraries

        html = render_template(
            "900-kometa.html",
            page_info=page_info,
            data=data,
            yaml_content=yaml_content,
            validation_error=validation_error,
            validation_summary=validation_summary,
            validation_rollup=validation_rollup,
            validation_rollup_at=validation_rollup_at,
            validation_rollup_summary=validation_rollup_summary,
            validation_rollup_state=validation_rollup_state,
            validation_bulk_rollup=validation_bulk_rollup,
            validation_bulk_rollup_at=validation_bulk_rollup_at,
            template_list=file_list,
            available_configs=available_configs,
            movie_libraries=movie_libraries,
            show_libraries=show_libraries,
            library_dropdown=library_dropdown,
            config_dir=str(Path(helpers.CONFIG_DIR).resolve()),
            overlay_fonts=overlay_fonts,
            service_validations=service_validations,
            validation_meta=validation_meta,
            validation_groups=validation_groups,
            jump_to_validations=jump_to_validations,
            step_statuses=step_statuses,
            section_statuses=section_statuses,
            required_keys=workspace_status.get("required_keys", []),
            optional_keys=workspace_status.get("optional_keys", []),
            review_keys=workspace_status.get("review_keys", []),
            tautulli_requirement_reasons=workspace_status.get("tautulli_requirement_reasons", []),
            tracearr_requirement_reasons=workspace_status.get("tracearr_requirement_reasons", []),
            omdb_requirement_reasons=workspace_status.get("omdb_requirement_reasons", []),
            mdblist_requirement_reasons=workspace_status.get("mdblist_requirement_reasons", []),
            floppy_requirement_reasons=workspace_status.get("floppy_requirement_reasons", []),
            anidb_requirement_reasons=workspace_status.get("anidb_requirement_reasons", []),
            radarr_requirement_reasons=workspace_status.get("radarr_requirement_reasons", []),
            sonarr_requirement_reasons=workspace_status.get("sonarr_requirement_reasons", []),
            mal_requirement_reasons=workspace_status.get("mal_requirement_reasons", []),
            workspace_readiness=workspace_status.get("readiness", {}),
            final_gate=final_gate,
            incomplete_resume_hint=incomplete_resume_hint,
        )

        end_time = time.perf_counter()
        if app.config["QS_DEBUG"]:
            helpers.ts_log(f"Rendered 900-kometa.html in {end_time - start_time:.2f} seconds", level="PROFILE")
        return html

    else:
        helpers.ts_log("Loading quickstart_root...", level="TIMING")
        page_info["quickstart_root"] = helpers.get_app_root()
        helpers.ts_log("Start render_template...", level="TIMING")

    configured_ids = _configured_library_ids(data.get("libraries", {}))
    configured_counts = {
        "movie": sum(1 for lib in movie_libraries if lib["id"] in configured_ids),
        "show": sum(1 for lib in show_libraries if lib["id"] in configured_ids),
    }
    html = render_template(
        name + ".html",
        page_info=page_info,
        data=data,
        telemetry=telemetry,
        plex_data=plex_data,
        movie_libraries=movie_libraries,
        show_libraries=show_libraries,
        attribute_config=attribute_config,
        collection_config=collection_config,
        overlay_config=overlay_config,
        template_list=file_list,
        available_configs=available_configs,
        overlay_fonts=overlay_fonts,
        service_validations=service_validations,
        jump_to_validations=jump_to_validations,
        step_statuses=step_statuses,
        section_statuses=section_statuses,
        required_keys=workspace_status.get("required_keys", []),
        optional_keys=workspace_status.get("optional_keys", []),
        review_keys=workspace_status.get("review_keys", []),
        tautulli_requirement_reasons=workspace_status.get("tautulli_requirement_reasons", []),
        tracearr_requirement_reasons=workspace_status.get("tracearr_requirement_reasons", []),
        omdb_requirement_reasons=workspace_status.get("omdb_requirement_reasons", []),
        mdblist_requirement_reasons=workspace_status.get("mdblist_requirement_reasons", []),
        floppy_requirement_reasons=workspace_status.get("floppy_requirement_reasons", []),
        anidb_requirement_reasons=workspace_status.get("anidb_requirement_reasons", []),
        radarr_requirement_reasons=workspace_status.get("radarr_requirement_reasons", []),
        sonarr_requirement_reasons=workspace_status.get("sonarr_requirement_reasons", []),
        mal_requirement_reasons=workspace_status.get("mal_requirement_reasons", []),
        workspace_readiness=workspace_status.get("readiness", {}),
        image_data=image_data,
        config_dir=str(Path(helpers.CONFIG_DIR).resolve()),
        configured_ids=configured_ids,
        configured_counts=configured_counts,
    )

    end_time = time.perf_counter()
    if app.config["QS_DEBUG"]:
        helpers.ts_log(f"Rendered {name}.html in {end_time - start_time:.2f} seconds", level="PROFILE")
    return html


@app.route("/workspace_status", methods=["GET"])
def workspace_status():
    """Return live workspace step/group/readiness state for sidebar updates."""
    persistence.ensure_session_config_name()
    config_name = request.args.get("config_name") or session.get("config_name")
    available_configs = database.get_unique_config_names() or []
    menu_templates = helpers.get_menu_list()
    status = _build_workspace_status_context(config_name, menu_templates, available_configs=available_configs)
    return jsonify(
        success=True,
        config_name=config_name,
        step_statuses=status.get("step_statuses", {}),
        section_statuses=status.get("section_statuses", {}),
        required_keys=status.get("required_keys", []),
        optional_keys=status.get("optional_keys", []),
        review_keys=status.get("review_keys", []),
        tautulli_requirement_reasons=status.get("tautulli_requirement_reasons", []),
        tracearr_requirement_reasons=status.get("tracearr_requirement_reasons", []),
        omdb_requirement_reasons=status.get("omdb_requirement_reasons", []),
        mdblist_requirement_reasons=status.get("mdblist_requirement_reasons", []),
        floppy_requirement_reasons=status.get("floppy_requirement_reasons", []),
        anidb_requirement_reasons=status.get("anidb_requirement_reasons", []),
        radarr_requirement_reasons=status.get("radarr_requirement_reasons", []),
        sonarr_requirement_reasons=status.get("sonarr_requirement_reasons", []),
        mal_requirement_reasons=status.get("mal_requirement_reasons", []),
        readiness=status.get("readiness", {}),
    )


@app.route("/workspace_app_readiness", methods=["GET"])
def workspace_app_readiness():
    persistence.ensure_session_config_name()
    config_name = request.args.get("config_name") or session.get("config_name")
    payload = _build_workspace_app_readiness(config_name)
    return jsonify(success=True, config_name=config_name, apps=payload)


@app.route("/path-validation-rules", methods=["GET"])
def path_validation_rules():
    rules = path_validation.load_rules()
    return jsonify(
        {
            "rules": rules,
            "platform": path_validation.get_platform_key(),
            "is_docker": bool(app.config.get("QUICKSTART_DOCKER")),
        }
    )


@app.route("/validate_library_service_overrides/<library_id>", methods=["POST"])
def validate_library_service_overrides(library_id):
    payload = request.get_json(silent=True) or request.form or {}
    clean_payload = persistence.clean_form_data(MultiDict(payload))
    libraries_data = helpers.build_config_dict("libraries", clean_payload).get("libraries", {})
    if not isinstance(libraries_data, dict):
        libraries_data = {}
    result = _validate_library_service_overrides(library_id, libraries_data, force_validate=True)
    status_code = 200 if result.get("valid") else 400
    return jsonify(result), status_code


def _parse_optional_id_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()
    if not text or text.lower() == "none":
        return []

    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]

    return [item.strip() for item in text.split(",") if item.strip()]


@app.route("/lookup_template_string_value", methods=["POST"])
def lookup_template_string_value():
    data = request.get_json(silent=True) or {}
    preset = str(data.get("preset") or "").strip()
    value = str(data.get("value") or "").strip()
    library_name = str(data.get("library_name") or "").strip()
    media_type = str(data.get("media_type") or "").strip()

    if not preset or not value:
        return jsonify({"error": "Lookup preset and value are required."}), 400

    if preset == "tmdb_collection_id":
        api_key = _get_active_tmdb_api_key()
        if not api_key:
            return jsonify({"valid": False, "verified": False, "message": "TMDb is not configured for the active config."})
        try:
            response = requests.get(
                f"https://api.themoviedb.org/3/collection/{value}",
                params={"api_key": api_key},
                timeout=10,
            )
        except requests.RequestException as exc:
            return jsonify({"valid": False, "verified": False, "message": f"TMDb lookup failed: {exc}."})

        if response.status_code == 200:
            payload = response.json() if response.content else {}
            label = str(payload.get("name") or "").strip()
            if label:
                return jsonify({"valid": True, "verified": True, "label": label, "message": f"TMDb: {label}"})
            return jsonify({"valid": False, "verified": True, "message": "TMDb collection found, but no collection name was returned."})

        if response.status_code == 404:
            return jsonify({"valid": False, "verified": True, "message": "TMDb collection ID not found."})

        if response.status_code in {401, 403}:
            return jsonify({"valid": False, "verified": False, "message": "TMDb lookup could not be verified with the configured API key."})

        return jsonify({"valid": False, "verified": False, "message": f"TMDb lookup failed with status {response.status_code}."})

    if preset == "numeric_id":
        tmdb_result = _lookup_tmdb_numeric_id(value, media_type=media_type)
        tmdb_label = str(tmdb_result.get("label") or "").strip()
        tmdb_message = str(tmdb_result.get("message") or "").strip()
        tmdb_result_type = str(tmdb_result.get("result_type") or "").strip().lower()
        expected_media_type = str(media_type or "").strip().lower()

        warning_message = _build_tmdb_library_type_warning(tmdb_message, tmdb_result_type, expected_media_type, value_label="numeric ID")
        if tmdb_result.get("valid") and tmdb_result.get("verified") and warning_message:
            return jsonify(
                {
                    "valid": True,
                    "verified": True,
                    "label": tmdb_label,
                    "level": "warning",
                    "message": warning_message,
                }
            )

        if tmdb_result.get("valid") and tmdb_result.get("verified") and tmdb_label and library_name and tmdb_result_type in {"movie", "show"}:
            try:
                plex_match = helpers.find_item_by_title(library_name, tmdb_label)
            except Exception as exc:
                return jsonify({"valid": False, "verified": False, "message": f"Plex lookup failed: {exc}."})

            if plex_match and plex_match.get("title"):
                plex_title = str(plex_match.get("title")).strip()
                return jsonify(
                    {
                        "valid": True,
                        "verified": True,
                        "label": plex_title,
                        "message": f"Plex title match: {plex_title}. {tmdb_message}",
                    }
                )

            return jsonify(
                {
                    "valid": True,
                    "verified": True,
                    "label": tmdb_label,
                    "level": "warning",
                    "message": f"{tmdb_message}. Plex could not confirm a match in the active library.",
                }
            )

        return jsonify(tmdb_result)

    if preset in {"imdb_id_plex", "imdb_id_tmdb"}:
        tmdb_result = _lookup_tmdb_by_imdb_id(value, media_type=media_type)
        tmdb_label = str(tmdb_result.get("label") or "").strip()
        tmdb_message = str(tmdb_result.get("message") or "").strip()
        tmdb_result_type = str(tmdb_result.get("result_type") or "").strip().lower()
        expected_media_type = str(media_type or "").strip().lower()

        warning_message = _build_tmdb_library_type_warning(tmdb_message, tmdb_result_type, expected_media_type, value_label="IMDb ID")
        if tmdb_result.get("valid") and tmdb_result.get("verified") and warning_message:
            return jsonify(
                {
                    "valid": True,
                    "verified": True,
                    "label": tmdb_label,
                    "level": "warning",
                    "message": warning_message,
                }
            )

        if preset == "imdb_id_tmdb":
            return jsonify(tmdb_result)

        if not library_name:
            return jsonify({"valid": False, "verified": False, "message": "Active Plex library is required for IMDb lookup."})

        find_item_by_imdb_id = helpers.find_item_by_imdb_id
        try:
            supports_fallback_title = "fallback_title" in inspect.signature(find_item_by_imdb_id).parameters
        except (TypeError, ValueError):
            supports_fallback_title = True

        try:
            if supports_fallback_title:
                result = find_item_by_imdb_id(library_name, value, media_type, fallback_title=tmdb_label)
            else:
                result = find_item_by_imdb_id(library_name, value, media_type)
        except Exception as exc:
            return jsonify({"valid": False, "verified": False, "message": f"Plex lookup failed: {exc}."})

        if result and result.get("title"):
            title = str(result.get("title")).strip()
            return jsonify({"valid": True, "verified": True, "label": title, "message": f"Plex: {title}"})

        if tmdb_result.get("valid") and tmdb_result.get("verified"):
            if tmdb_label and tmdb_message:
                return jsonify(
                    {
                        "valid": True,
                        "verified": True,
                        "label": tmdb_label,
                        "level": "warning",
                        "message": f"{tmdb_message}. Plex could not confirm a match in the active library.",
                    }
                )
            return jsonify(tmdb_result)

        fallback_message = "IMDb ID format is valid, but no matching item was found in the active Plex library."
        if tmdb_message:
            fallback_message = f"{fallback_message} {tmdb_message}"
        return jsonify(
            {
                "valid": False,
                "verified": bool(tmdb_result.get("verified")),
                "message": fallback_message,
            }
        )

    return jsonify({"error": f"Unsupported lookup preset: {preset}"}), 400


def _bulk_validation_progress_key(config_name):
    return str(config_name or "__default__").strip() or "__default__"


def _clone_bulk_validation_progress(progress):
    if not isinstance(progress, dict):
        return {}
    snapshot = dict(progress)
    snapshot["steps"] = [dict(step) for step in progress.get("steps", []) if isinstance(step, dict)]
    snapshot["results"] = {str(key): dict(value) if isinstance(value, dict) else value for key, value in (progress.get("results") or {}).items()}
    snapshot["summary"] = dict(progress.get("summary") or {})
    return snapshot


def _set_bulk_validation_progress(config_name, **updates):
    progress_key = _bulk_validation_progress_key(config_name)
    with BULK_VALIDATION_PROGRESS_LOCK:
        progress = dict(BULK_VALIDATION_PROGRESS.get(progress_key) or {})
        progress.update(updates)
        progress["config_name"] = progress_key
        progress["updated_at"] = utc_now_iso()
        BULK_VALIDATION_PROGRESS[progress_key] = progress
        return _clone_bulk_validation_progress(progress)


def _get_bulk_validation_progress(config_name):
    progress_key = _bulk_validation_progress_key(config_name)
    with BULK_VALIDATION_PROGRESS_LOCK:
        return _clone_bulk_validation_progress(BULK_VALIDATION_PROGRESS.get(progress_key) or {})


@app.route("/validate_all_services/status", methods=["GET"])
def validate_all_services_status():
    config_name = session.get("config_name") or persistence.ensure_session_config_name()
    requested_run_id = str(request.args.get("run_id") or "").strip()
    progress = _get_bulk_validation_progress(config_name)
    if requested_run_id and progress.get("run_id") != requested_run_id:
        progress = {}
    if not progress:
        progress = {
            "config_name": _bulk_validation_progress_key(config_name),
            "run_id": requested_run_id,
            "phase": "idle",
            "total": 0,
            "completed": 0,
            "current_key": "",
            "current_label": "",
            "results": {},
            "summary": {"validated": 0, "failed": 0, "skipped": 0},
        }
    return jsonify({"success": True, "progress": progress})


@app.route("/validate_all_services", methods=["POST"])
def validate_all_services():
    request_data = request.get_json(silent=True) or {}
    run_id = str(request_data.get("run_id") or secrets.token_urlsafe(8)).strip()
    config_name = session.get("config_name") or persistence.ensure_session_config_name()
    floppy_token_required = bool(_config_floppy_dependency_reasons(database.retrieve_config_sections(config_name)))

    def is_blank_value(value):
        if value is None:
            return True
        if isinstance(value, str):
            trimmed = value.strip()
            if trimmed == "":
                return True
            if trimmed.lower() == "none":
                return True
        return False

    def has_required_credentials(payload, required_keys):
        for key in required_keys:
            value = payload.get(key)
            if value is None:
                return False
            if isinstance(value, str) and not value.strip():
                return False
            if isinstance(value, str) and value.strip().lower() == "none":
                return False
        return True

    def apply_validation_metadata(stored_data, status, reason=None, details=None, updated_at=None):
        if not isinstance(stored_data, dict):
            stored_data = {}
        stored_data["validation_status"] = status
        if reason is not None:
            stored_data["validation_reason"] = reason
        if details is not None:
            stored_data["validation_details"] = details
        stored_data["validation_updated_at"] = updated_at or utc_now_iso()
        return stored_data

    def persist_validation_metadata(section, status, reason=None, details=None, validated_override=None):
        stored_validated, user_entered, stored_data = database.retrieve_section_data(config_name, section)
        stored_data = apply_validation_metadata(stored_data, status, reason=reason, details=details)
        validated_value = stored_validated if validated_override is None else validated_override
        database.save_section_data(
            name=config_name,
            section=section,
            validated=validated_value,
            user_entered=user_entered,
            data=stored_data,
        )

    targets = [
        (
            "010-plex",
            "plex",
            validations.validate_plex_server,
            lambda s: {"plex_url": s.get("plex", {}).get("url"), "plex_token": s.get("plex", {}).get("token")},
            ["plex_url", "plex_token"],
        ),
        ("020-tmdb", "tmdb", validations.validate_tmdb_server, lambda s: {"tmdb_apikey": s.get("tmdb", {}).get("apikey")}, ["tmdb_apikey"]),
        (
            "030-tautulli",
            "tautulli",
            validations.validate_tautulli_server,
            lambda s: {"tautulli_url": s.get("tautulli", {}).get("url"), "tautulli_apikey": s.get("tautulli", {}).get("apikey")},
            ["tautulli_url", "tautulli_apikey"],
        ),
        (
            "035-tracearr",
            "tracearr",
            validations.validate_tracearr_server,
            lambda s: {
                "tracearr_url": s.get("tracearr", {}).get("url"),
                "tracearr_apikey": s.get("tracearr", {}).get("apikey"),
                "tracearr_server_id": s.get("tracearr", {}).get("server_id"),
            },
            ["tracearr_url", "tracearr_apikey"],
        ),
        ("040-github", "github", validations.validate_github_server, lambda s: {"github_token": s.get("github", {}).get("token")}, ["github_token"]),
        ("050-omdb", "omdb", validations.validate_omdb_server, lambda s: {"omdb_apikey": s.get("omdb", {}).get("apikey")}, ["omdb_apikey"]),
        ("060-mdblist", "mdblist", validations.validate_mdblist_server, lambda s: {"mdblist_apikey": s.get("mdblist", {}).get("apikey")}, ["mdblist_apikey"]),
        ("061-listrr", "listrr", validations.validate_listrr_server, lambda s: {"listrr_apikey": s.get("listrr", {}).get("apikey")}, ["listrr_apikey"]),
        (
            "065-serializd",
            "serializd",
            validations.validate_serializd_server,
            lambda s: {
                "serializd_email": s.get("serializd", {}).get("email"),
                "serializd_password": s.get("serializd", {}).get("password"),
                "serializd_timeout": s.get("serializd", {}).get("timeout", 60),
            },
            ["serializd_email", "serializd_password"],
        ),
        (
            "067-floppy",
            "floppy",
            validations.validate_floppy_server,
            lambda s: {
                "floppy_url": s.get("floppy", {}).get("url"),
                "floppy_token": s.get("floppy", {}).get("token"),
                "floppy_require_token": floppy_token_required,
            },
            ["floppy_url", *(["floppy_token"] if floppy_token_required else [])],
        ),
        ("070-notifiarr", "notifiarr", validations.validate_notifiarr_server, lambda s: {"notifiarr_apikey": s.get("notifiarr", {}).get("apikey")}, ["notifiarr_apikey"]),
        (
            "080-gotify",
            "gotify",
            validations.validate_gotify_server,
            lambda s: {"gotify_url": s.get("gotify", {}).get("url"), "gotify_token": s.get("gotify", {}).get("token")},
            ["gotify_url", "gotify_token"],
        ),
        (
            "085-ntfy",
            "ntfy",
            validations.validate_ntfy_server,
            lambda s: {"ntfy_url": s.get("ntfy", {}).get("url"), "ntfy_token": s.get("ntfy", {}).get("token"), "ntfy_topic": s.get("ntfy", {}).get("topic")},
            ["ntfy_url", "ntfy_token", "ntfy_topic"],
        ),
        (
            "087-apprise",
            "apprise",
            validations.validate_apprise_server,
            lambda s: {"apprise_location": s.get("apprise", {}).get("location")},
            ["apprise_location"],
        ),
        (
            "088-yamtrack",
            "yamtrack",
            validations.validate_yamtrack_server,
            lambda s: {
                "yamtrack_url": s.get("yamtrack", {}).get("url"),
                "yamtrack_username": s.get("yamtrack", {}).get("username"),
                "yamtrack_password": s.get("yamtrack", {}).get("password"),
            },
            ["yamtrack_url", "yamtrack_username", "yamtrack_password"],
        ),
        (
            "110-radarr",
            "radarr",
            validations.validate_radarr_server,
            lambda s: {"radarr_url": s.get("radarr", {}).get("url"), "radarr_token": s.get("radarr", {}).get("token")},
            ["radarr_url", "radarr_token"],
        ),
        (
            "120-sonarr",
            "sonarr",
            validations.validate_sonarr_server,
            lambda s: {"sonarr_url": s.get("sonarr", {}).get("url"), "sonarr_token": s.get("sonarr", {}).get("token")},
            ["sonarr_url", "sonarr_token"],
        ),
        (
            "125-seerr",
            "seerr",
            validations.validate_seerr_server,
            lambda s: (
                {"seerr_url": s.get("seerr", {}).get("url"), "seerr_apikey": s.get("seerr", {}).get("apikey")}
                if helpers.booler(s.get("seerr", {}).get("tmp_enabled", True))
                else {}
            ),
            ["seerr_url", "seerr_apikey"],
        ),
    ]

    label_map = {}
    try:
        for file, display_name in helpers.get_menu_list():
            label_map[file.rsplit(".", 1)[0]] = display_name
    except Exception:
        label_map = {}

    def label_for_key(key):
        return label_map.get(key, key)

    results = {}
    summary = {"validated": 0, "failed": 0, "skipped": 0}
    manual_progress_keys = ["001-start", "025-libraries", "150-settings", "100-anidb", "090-webhooks", "140-mal"]
    progress_steps = [{"key": template_key, "label": label_for_key(template_key)} for template_key, *_rest in targets]
    progress_steps.extend({"key": key, "label": label_for_key(key)} for key in manual_progress_keys)
    progress_completed = 0
    _set_bulk_validation_progress(
        config_name,
        run_id=run_id,
        phase="running",
        total=len(progress_steps),
        completed=0,
        current_key="",
        current_label="Preparing validation",
        current_status="pending",
        steps=progress_steps,
        results={},
        summary=summary,
    )

    def start_progress_step(template_key):
        _set_bulk_validation_progress(
            config_name,
            phase="running",
            total=len(progress_steps),
            completed=progress_completed,
            current_key=template_key,
            current_label=label_for_key(template_key),
            current_status="running",
            steps=progress_steps,
            results=results,
            summary=summary,
        )

    def finish_progress_step(template_key):
        nonlocal progress_completed
        progress_completed += 1
        result = results.get(template_key) or {}
        _set_bulk_validation_progress(
            config_name,
            phase="running",
            total=len(progress_steps),
            completed=progress_completed,
            current_key=template_key,
            current_label=label_for_key(template_key),
            current_status=result.get("status", "complete") if isinstance(result, dict) else "complete",
            steps=progress_steps,
            results=results,
            summary=summary,
        )

    for template_key, section, validator, payload_builder, required_keys in targets:
        start_progress_step(template_key)
        settings = persistence.retrieve_settings(template_key)
        validated_at = settings.get("validated_at")
        payload = payload_builder(settings) or {}
        if section == "apprise":
            apprise_settings = settings.get("apprise", {}) if isinstance(settings, dict) else {}
            apprise_location = apprise_settings.get("location") if isinstance(apprise_settings, dict) else None
            if is_blank_value(apprise_location):
                results[template_key] = {
                    "status": "skipped",
                    "validated_at": validated_at or "",
                    "reason": "missing_location",
                }
                persist_validation_metadata(section, "skipped", reason="missing_location")
                summary["skipped"] += 1
                finish_progress_step(template_key)
                continue
        if not has_required_credentials(payload, required_keys):
            results[template_key] = {
                "status": "skipped",
                "validated_at": validated_at or "",
                "reason": "missing_credentials",
            }
            persist_validation_metadata(section, "skipped", reason="missing_credentials")
            summary["skipped"] += 1
            finish_progress_step(template_key)
            continue
        try:
            response = validator(payload)
            if isinstance(response, tuple) and response:
                response = response[0]
            response_data = response.get_json() if hasattr(response, "get_json") else response
            if not isinstance(response_data, dict):
                response_data = {}
        except Exception as e:
            response_data = {"valid": False, "error": str(e)}

        is_valid = helpers.booler(response_data.get("validated", response_data.get("valid", False)))
        stored_validated, user_entered, stored_data = database.retrieve_section_data(config_name, section)
        if not isinstance(stored_data, dict):
            stored_data = {}
        existing_validated_at = stored_data.get("validated_at") or validated_at or ""

        if is_valid:
            new_validated_at = utc_now_iso()
            stored_data["validated"] = True
            stored_data["validated_at"] = new_validated_at
            stored_data = apply_validation_metadata(stored_data, "validated")
            database.save_section_data(
                name=config_name,
                section=section,
                validated=True,
                user_entered=user_entered,
                data=stored_data,
            )
            results[template_key] = {"status": "validated", "validated_at": new_validated_at}
            summary["validated"] += 1
            finish_progress_step(template_key)
            continue
        else:
            stored_data["validated"] = False
            if existing_validated_at:
                stored_data["validated_at"] = existing_validated_at
            message = response_data.get("message") or response_data.get("error")
            fail_reason = None
            if isinstance(message, str) and "invalid" in message.lower():
                fail_reason = "token_invalid"
            else:
                fail_reason = "validation_error"
            stored_data = apply_validation_metadata(stored_data, "failed", reason=fail_reason, details=message)
            database.save_section_data(
                name=config_name,
                section=section,
                validated=False,
                user_entered=user_entered,
                data=stored_data,
            )
            results[template_key] = {"status": "failed", "validated_at": existing_validated_at, "reason": fail_reason}
            if message:
                results[template_key]["details"] = message
            summary["failed"] += 1
            finish_progress_step(template_key)

    def update_section_validation(template_key, section, is_valid, reason=None, details=None):
        stored_validated, user_entered, stored_data = database.retrieve_section_data(config_name, section)
        if not isinstance(stored_data, dict):
            stored_data = {}
        existing_validated_at = stored_data.get("validated_at") or ""

        if is_valid:
            new_validated_at = utc_now_iso()
            stored_data["validated"] = True
            stored_data["validated_at"] = new_validated_at
            stored_data = apply_validation_metadata(stored_data, "validated")
            database.save_section_data(
                name=config_name,
                section=section,
                validated=True,
                user_entered=user_entered,
                data=stored_data,
            )
            results[template_key] = {"status": "validated", "validated_at": new_validated_at}
            summary["validated"] += 1
            return

        stored_data["validated"] = False
        if existing_validated_at:
            stored_data["validated_at"] = existing_validated_at
        stored_data = apply_validation_metadata(stored_data, "failed", reason=reason, details=details)
        database.save_section_data(
            name=config_name,
            section=section,
            validated=False,
            user_entered=user_entered,
            data=stored_data,
        )
        result = {"status": "failed", "validated_at": existing_validated_at}
        if reason:
            result["reason"] = reason
        if details:
            result["details"] = details
        results[template_key] = result
        summary["failed"] += 1

    def skip_section_validation(template_key, section, reason=None, details=None):
        stored_validated, user_entered, stored_data = database.retrieve_section_data(config_name, section)
        if not isinstance(stored_data, dict):
            stored_data = {}
        existing_validated_at = stored_data.get("validated_at") or ""
        stored_data = apply_validation_metadata(stored_data, "skipped", reason=reason, details=details)
        database.save_section_data(
            name=config_name,
            section=section,
            validated=stored_validated,
            user_entered=user_entered,
            data=stored_data,
        )
        result = {"status": "skipped", "validated_at": existing_validated_at}
        if reason:
            result["reason"] = reason
        if details:
            result["details"] = details
        results[template_key] = result
        summary["skipped"] += 1

    start_progress_step("001-start")
    kometa_settings, kometa_section = _get_kometa_settings_section(config_name)
    del kometa_settings
    kometa_valid, kometa_reason, kometa_details = _validate_saved_kometa_selection(kometa_section)
    update_section_validation(
        "001-start",
        "kometa",
        kometa_valid,
        reason=kometa_reason,
        details=kometa_details,
    )
    finish_progress_step("001-start")

    # Validate All checks for libraries
    start_progress_step("025-libraries")
    plex_settings = persistence.retrieve_settings("010-plex") or {}
    plex_is_valid = helpers.booler(plex_settings.get("validated", False)) if isinstance(plex_settings, dict) else False
    if not plex_is_valid:
        skip_section_validation("025-libraries", "libraries", reason="missing_plex_validation")
    else:
        libraries_settings = persistence.retrieve_settings("025-libraries") or {}
        libraries_data = libraries_settings.get("libraries", {}) if isinstance(libraries_settings, dict) else {}
        selected_library_ids = [
            key[: -len("-library")]
            for key, value in libraries_data.items()
            if isinstance(key, str) and key.startswith(("mov-library_", "sho-library_")) and key.endswith("-library") and not is_blank_value(value)
        ]

        if not selected_library_ids:
            skip_section_validation("025-libraries", "libraries", reason="no_libraries")
        else:
            libraries_reason = None
            path_errors = path_validation.validate_payload(libraries_data)
            collection_file_errors = _validate_library_collection_files(libraries_data, selected_library_ids)
            metadata_file_errors = _validate_library_metadata_files(libraries_data, selected_library_ids)
            overlay_file_errors = _validate_library_overlay_files(libraries_data, selected_library_ids)
            auto_sort_hubs_errors = _validate_library_auto_sort_hubs(libraries_data, selected_library_ids)
            auto_sort_hubs_errors += seerr_support.validate_library_settings(libraries_data, selected_library_ids)
            auto_sort_hubs_errors += library_scheduling.validate_library_settings(libraries_data, selected_library_ids)
            arr_override_errors = []
            if path_errors:
                libraries_reason = "invalid_paths"
            elif collection_file_errors:
                libraries_reason = "invalid_collection_files"
            elif overlay_file_errors:
                libraries_reason = "invalid_overlay_files"
            elif metadata_file_errors:
                libraries_reason = "invalid_metadata_files"
            elif auto_sort_hubs_errors:
                libraries_reason = "invalid_library_settings"
            else:

                def has_minimal_library_yaml_selection(lib_id):
                    allowed_markers = ("-collection_", "-overlay_", "-attribute_", "-top_level_", "-metadata_files", "-collection_files", "-overlay_files")
                    for key, value in libraries_data.items():
                        if not isinstance(key, str) or not key.startswith(f"{lib_id}-"):
                            continue
                        if key in {f"{lib_id}-library", f"{lib_id}-playlist"}:
                            continue
                        if "-playlist" in key:
                            continue
                        if not any(marker in key for marker in allowed_markers):
                            continue
                        if not is_blank_value(value) and str(value).strip().lower() != "false":
                            return True
                    return False

                missing_minimal_yaml = [lib_id for lib_id in selected_library_ids if not has_minimal_library_yaml_selection(lib_id)]
                if missing_minimal_yaml:
                    libraries_reason = "missing_library_defaults"

                missing_placeholders = []
                library_names = {}
                for lib_id in selected_library_ids:
                    name = libraries_data.get(f"{lib_id}-library")
                    library_names[lib_id] = name if isinstance(name, str) and name.strip() else lib_id

                def find_library_value(lib_id, suffixes):
                    for suffix in suffixes:
                        direct = f"{lib_id}-{suffix}"
                        if direct in libraries_data:
                            return libraries_data.get(direct)
                    for key, value in libraries_data.items():
                        if not isinstance(key, str) or not key.startswith(f"{lib_id}-"):
                            continue
                        if any(key.endswith(suffix) for suffix in suffixes):
                            return value
                    return None

                if libraries_reason is None:
                    for lib_id in selected_library_ids:
                        use_separator = find_library_value(lib_id, ["template_variables[use_separator]", "attribute_use_separator"])
                        if is_blank_value(use_separator) or str(use_separator).strip().lower() == "none":
                            continue
                        placeholder_keys = [
                            "attribute_template_variables[placeholder_imdb_id]",
                            "template_variables[placeholder_imdb_id]",
                        ]
                        if str(lib_id).startswith("mov-"):
                            placeholder_keys.extend(
                                [
                                    "attribute_template_variables[placeholder_tmdb_movie]",
                                    "template_variables[placeholder_tmdb_movie]",
                                ]
                            )
                        else:
                            placeholder_keys.extend(
                                [
                                    "attribute_template_variables[placeholder_tvdb_show]",
                                    "template_variables[placeholder_tvdb_show]",
                                ]
                            )
                        if all(is_blank_value(find_library_value(lib_id, [key])) for key in placeholder_keys):
                            missing_placeholders.append(library_names.get(lib_id, lib_id))
                if libraries_reason is None and missing_placeholders:
                    libraries_reason = "missing_separator_placeholder"

                if libraries_reason is None:
                    for lib_id in selected_library_ids:
                        override_result = _validate_library_service_overrides(lib_id, libraries_data)
                        if not override_result.get("valid") and not override_result.get("skipped"):
                            arr_override_errors.extend(list(override_result.get("errors") or []))
                if libraries_reason is None and arr_override_errors:
                    libraries_reason = "invalid_arr_overrides"

            update_section_validation(
                "025-libraries",
                "libraries",
                libraries_reason is None,
                reason=libraries_reason,
                details=(
                    missing_placeholders
                    if libraries_reason == "missing_separator_placeholder"
                    else arr_override_errors if libraries_reason == "invalid_arr_overrides" else auto_sort_hubs_errors if libraries_reason == "invalid_library_settings" else None
                ),
            )
    finish_progress_step("025-libraries")

    # Validate All checks for settings
    start_progress_step("150-settings")
    settings_settings = persistence.retrieve_settings("150-settings") or {}
    settings_section = settings_settings.get("settings", {}) if isinstance(settings_settings, dict) else {}
    if not isinstance(settings_section, dict) or not settings_section:
        skip_section_validation("150-settings", "settings", reason="missing_settings")
    else:
        invalid_fields = []

        def check_regex(key, pattern, flags=0, allow_blank=False):
            if key not in settings_section:
                return
            value = settings_section.get(key)
            if value is None:
                return
            if isinstance(value, str) and not value.strip():
                if allow_blank:
                    return
                invalid_fields.append(key)
                return
            value_text = str(value).strip()
            if not re.match(pattern, value_text, flags):
                invalid_fields.append(key)

        check_regex("asset_depth", r"^(0|[1-9]\d*)$")
        check_regex("overlay_artwork_quality", r"^(100|[1-9][0-9]?)$", allow_blank=True)
        check_regex("cache_expiration", r"^[1-9]\d*$")
        check_regex("item_refresh_delay", r"^(0|[1-9]\d*)$")
        check_regex("minimum_items", r"^[1-9]\d*$")
        check_regex("run_again_delay", r"^(0|[1-9]\d*)$")
        ignore_ids_values = _parse_optional_id_list(settings_section.get("ignore_ids"))
        if any(not re.match(r"^\d{1,8}$", item) for item in ignore_ids_values):
            invalid_fields.append("ignore_ids")

        ignore_imdb_ids_values = _parse_optional_id_list(settings_section.get("ignore_imdb_ids"))
        if any(not re.match(r"^tt\d{7,8}$", item, re.IGNORECASE) for item in ignore_imdb_ids_values):
            invalid_fields.append("ignore_imdb_ids")

        if not _is_valid_auto_sort_hubs_value(settings_section.get("auto_sort_hubs")):
            invalid_fields.append("auto_sort_hubs")

        check_regex("custom_repo", r"^(None|https?:\/\/[\da-z.-]+\.[a-z.]{2,6}([/\w.-]*)*\/?)$", flags=re.IGNORECASE, allow_blank=True)

        asset_dirs = settings_section.get("asset_directory") if isinstance(settings_section, dict) else None
        if isinstance(asset_dirs, str):
            asset_dirs = [line.strip() for line in asset_dirs.splitlines() if line.strip()]
        elif isinstance(asset_dirs, list):
            asset_dirs = [str(item).strip() for item in asset_dirs if str(item).strip()]
        else:
            asset_dirs = []

        if asset_dirs:
            md = MultiDict()
            for entry in asset_dirs:
                md.add("asset_directory", entry)
            path_errors = path_validation.validate_payload(md)
            if path_errors:
                invalid_fields.append("asset_directory")

        if invalid_fields:
            update_section_validation("150-settings", "settings", False, reason="invalid_fields")
        else:
            update_section_validation("150-settings", "settings", True)
    finish_progress_step("150-settings")

    # Validate All checks for AniDB
    start_progress_step("100-anidb")
    anidb_settings = persistence.retrieve_settings("100-anidb") or {}
    anidb_data = anidb_settings.get("anidb", {}) if isinstance(anidb_settings, dict) else {}
    anidb_enabled = helpers.booler(anidb_data.get("enable")) if isinstance(anidb_data, dict) else False
    if anidb_enabled:
        update_section_validation("100-anidb", "anidb", True)
    else:
        skip_section_validation("100-anidb", "anidb", reason="disabled")
    finish_progress_step("100-anidb")

    # Validate All checks for Webhooks
    start_progress_step("090-webhooks")
    webhooks_settings = persistence.retrieve_settings("090-webhooks") or {}
    webhooks_data = webhooks_settings.get("webhooks", {}) if isinstance(webhooks_settings, dict) else {}
    configured_webhooks = False
    if isinstance(webhooks_data, dict):
        for value in webhooks_data.values():
            if is_blank_value(value):
                continue
            configured_webhooks = True
            break
    if configured_webhooks:
        update_section_validation("090-webhooks", "webhooks", True)
    else:
        skip_section_validation("090-webhooks", "webhooks", reason="no_webhooks")
    finish_progress_step("090-webhooks")

    # Validate All checks for MAL (token check if present)
    start_progress_step("140-mal")
    mal_settings = persistence.retrieve_settings("140-mal") or {}
    mal_data = mal_settings.get("mal", {}) if isinstance(mal_settings, dict) else {}
    mal_auth = mal_data.get("authorization", {}) if isinstance(mal_data, dict) else {}
    mal_access = mal_auth.get("access_token") if isinstance(mal_auth, dict) else None
    if is_blank_value(mal_access):
        skip_section_validation("140-mal", "mal", reason="missing_tokens")
    else:
        try:
            response = requests.get(
                "https://api.myanimelist.net/v2/users/@me",
                headers={"Authorization": f"Bearer {mal_access}"},
                timeout=10,
            )
            if response.status_code == 200:
                update_section_validation("140-mal", "mal", True)
            elif response.status_code in (401, 403):
                update_section_validation("140-mal", "mal", False, reason="token_invalid")
            else:
                update_section_validation("140-mal", "mal", False, reason="validation_error")
        except requests.exceptions.RequestException:
            update_section_validation("140-mal", "mal", False, reason="validation_error")
    finish_progress_step("140-mal")

    reason_labels = {
        "missing_credentials": "Missing credentials",
        "missing_plex_validation": "Plex not validated",
        "no_libraries": "No libraries selected",
        "missing_location": "Missing location",
        "invalid_paths": "Invalid paths",
        "invalid_arr_overrides": "Invalid Arr modifications",
        "missing_library_defaults": "Missing library defaults",
        "missing_separator_placeholder": "Missing separator placeholder",
        "invalid_fields": "Invalid fields",
        "no_webhooks": "No webhooks configured",
        "disabled": "Disabled",
        "missing_settings": "Settings missing",
        "missing_tokens": "Missing tokens",
        "token_invalid": "Invalid tokens",
        "account_locked": "Account locked",
        "validation_error": "Validation error",
    }
    label_map = {}
    try:
        for file, display_name in helpers.get_menu_list():
            label_map[file.rsplit(".", 1)[0]] = display_name
    except Exception:
        label_map = {}

    def label_for_key(key):
        return label_map.get(key, key)

    def format_with_reason(key, result):
        label = label_for_key(key)
        reason = result.get("reason")
        details = result.get("details")
        if not reason:
            return label
        pretty = reason_labels.get(reason, reason.replace("_", " "))
        detail_text = ""
        if isinstance(details, (list, tuple)):
            detail_text = ", ".join(str(item) for item in details if str(item))
        elif details is not None:
            detail_text = str(details)
        if detail_text:
            return f"{label} ({pretty}: {detail_text})"
        return f"{label} ({pretty})"

    failed_keys = [key for key, result in results.items() if result.get("status") == "failed"]
    failed_labels = [format_with_reason(key, results[key]) for key in failed_keys]
    failed_detail = f" Failed: {', '.join(failed_labels)}." if failed_labels else ""  # noqa: F841
    skipped_keys = [key for key, result in results.items() if result.get("status") == "skipped"]
    skipped_labels = [format_with_reason(key, results[key]) for key in skipped_keys]
    skipped_detail = f" Skipped: {', '.join(skipped_labels)}." if skipped_labels else ""  # noqa: F841
    ok = summary.get("validated", 0)
    failed = summary.get("failed", 0)
    skipped = summary.get("skipped", 0)
    separator = "\u2022"
    summary_text = f"Validated: {ok} {separator} Failed: {failed} {separator} Skipped: {skipped}."
    summary_updated_at = utc_now_iso()
    summary_payload = {
        "summary_text": summary_text,
        "summary": summary,
        "results": results,
        "updated_at": summary_updated_at,
    }
    database.save_section_data(
        name=config_name,
        section="validation_summary",
        validated=True,
        user_entered=True,
        data=summary_payload,
    )
    progress_snapshot = _set_bulk_validation_progress(
        config_name,
        run_id=run_id,
        phase="complete",
        total=len(progress_steps),
        completed=len(progress_steps),
        current_key="",
        current_label="Validation complete",
        current_status="complete",
        steps=progress_steps,
        results=results,
        summary=summary,
        summary_text=summary_text,
        summary_updated_at=summary_updated_at,
    )
    return jsonify(
        {
            "success": True,
            "results": results,
            "summary": summary,
            "summary_text": summary_text,
            "summary_updated_at": summary_updated_at,
            "progress": progress_snapshot,
            "run_id": run_id,
        }
    )


@app.route("/shutdown", methods=["POST"])
def shutdown():
    if app.config.get("QUICKSTART_DOCKER"):
        return jsonify(success=False, message="Shutdown is disabled in Docker."), 403

    data = request.get_json(silent=True) or {}
    nonce = data.get("nonce")
    confirmed = data.get("confirmed") is True
    session_nonce = session.get("shutdown_nonce")

    if not confirmed or not nonce or nonce != session_nonce:
        return jsonify(success=False, message="Shutdown not authorized."), 403

    session.pop("shutdown_nonce", None)

    shutdown_func = request.environ.get("werkzeug.server.shutdown")

    def shutdown_later():
        # Allow the response to flush before stopping the process.
        time.sleep(0.5)

        if shutdown_func:
            try:
                shutdown_func()
            except Exception as e:
                helpers.ts_log(f"Werkzeug shutdown failed: {e}", level="DEBUG")

        shutdown_event.set()

        if not app.config.get("QUICKSTART_DOCKER"):
            _stop_launched_processes()

        try:
            from PyQt5.QtCore import QTimer
            from PyQt5.QtWidgets import QApplication

            qt_app = QApplication.instance()
            if qt_app:
                QTimer.singleShot(0, qt_app.quit)
        except Exception:
            pass

        # Fallback: ensure the process exits even if threads linger.
        time.sleep(2)
        os._exit(0)

    threading.Thread(target=shutdown_later, daemon=True).start()
    return jsonify(success=True, message="Shutting down..."), 200


def _hhmm_to_minutes(value):
    match = re.match(r"^([01]\d|2[0-3]):([0-5]\d)$", str(value or "").strip())
    if not match:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def _minutes_to_hhmm(value):
    minutes = int(value or 0) % 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _time_min_within_window(time_min, start_min, end_min):
    if time_min is None or start_min is None or end_min is None or start_min == end_min:
        return False
    if start_min < end_min:
        return start_min <= time_min < end_min
    return time_min >= start_min or time_min < end_min


def _split_kometa_command_parts(command):
    try:
        return shlex.split(str(command or ""), posix=not sys.platform.startswith("win"))
    except Exception:
        return str(command or "").split()


def _strip_cli_value_quotes(value):
    text = str(value or "").strip()
    if len(text) >= 2 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        return text[1:-1]
    return text


def _extract_kometa_scheduled_times(command):
    parts = _split_kometa_command_parts(command)
    if not parts:
        return ["05:00"], True
    for idx, part in enumerate(parts):
        if part.startswith("--times="):
            raw = _strip_cli_value_quotes(part.split("=", 1)[1])
            return [item.strip() for item in raw.split("|") if item.strip()], False
        if part == "--times" and idx + 1 < len(parts):
            raw = _strip_cli_value_quotes(parts[idx + 1])
            return [item.strip() for item in raw.split("|") if item.strip()], False
    immediate_flags = {"--run", "--run-libraries", "--resume"}
    if any(part in immediate_flags or part.startswith("--run-libraries=") or part.startswith("--resume=") for part in parts):
        return [], False
    return ["05:00"], True


def _next_local_datetime_for_hhmm(value, now=None, after=None):
    minutes = _hhmm_to_minutes(value)
    if minutes is None:
        return None
    now = now or datetime.now()
    reference = after or now
    candidate = reference.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)
    if candidate <= reference:
        candidate += timedelta(days=1)
    return candidate


def _format_local_datetime_payload(value):
    if not value:
        return None, None
    return value.isoformat(), value.strftime("%Y-%m-%d %I:%M %p").lstrip("0")


def _build_kometa_schedule_timing_payload(command, now=None, after=None):
    times, uses_default = _extract_kometa_scheduled_times(command)
    candidates = [_next_local_datetime_for_hhmm(value, now=now, after=after) for value in times]
    candidates = [value for value in candidates if value is not None]
    if not candidates:
        return {"schedule_times": times, "scheduled_run_at": None, "scheduled_run_local": None, "uses_default_schedule_time": uses_default}
    scheduled = min(candidates)
    scheduled_at, scheduled_local = _format_local_datetime_payload(scheduled)
    return {
        "schedule_times": times,
        "scheduled_run_at": scheduled_at,
        "scheduled_run_local": scheduled_local,
        "uses_default_schedule_time": uses_default,
    }


def _maintenance_window_end_datetime(now, start_min, end_min):
    if start_min is None or end_min is None or start_min == end_min:
        return None
    now = now or datetime.now()
    end_dt = now.replace(hour=end_min // 60, minute=end_min % 60, second=0, microsecond=0)
    if start_min < end_min:
        if end_dt <= now:
            end_dt += timedelta(days=1)
        return end_dt
    if (now.hour * 60 + now.minute) >= start_min:
        end_dt += timedelta(days=1)
    return end_dt


def _build_kometa_queue_timing_payload(command, start_min, end_min, now=None):
    now = now or datetime.now()
    queued_start = _maintenance_window_end_datetime(now, start_min, end_min)
    queued_start_at, queued_start_local = _format_local_datetime_payload(queued_start)
    payload = {
        "queued_start_at": queued_start_at,
        "queued_start_local": queued_start_local,
    }
    payload.update(_build_kometa_schedule_timing_payload(command, now=now))
    return payload


def _get_pending_kometa_timing_payload(pending=None, now=None, include_window=True):
    pending = pending if pending is not None else _peek_pending_kometa_start()
    if not pending:
        return {}
    config_name = pending.get("config_name")
    start_min, end_min, window_str = _resolve_maintenance_window_live(config_name=config_name)
    if start_min is None or end_min is None:
        start_min, end_min, window_str = _resolve_maintenance_window_from_db(config_name=config_name)
    payload = _build_kometa_queue_timing_payload(pending.get("command"), start_min, end_min, now=now or datetime.now())
    if include_window and window_str:
        payload["maintenance_window"] = window_str
    payload["queued_reason"] = "plex_maintenance"
    return payload


def _get_kometa_schedule_maintenance_conflict(command, start_min, end_min, window_str=None):
    if start_min is None or end_min is None:
        return None
    times, uses_default = _extract_kometa_scheduled_times(command)
    overlapping = []
    for value in times:
        minutes = _hhmm_to_minutes(value)
        if _time_min_within_window(minutes, start_min, end_min):
            overlapping.append(value)
    if not overlapping:
        return None
    if uses_default:
        message = f"Kometa default scheduled time 05:00 starts during Plex maintenance ({window_str or f'{_minutes_to_hhmm(start_min)}-{_minutes_to_hhmm(end_min)}'}). Choose --run to start immediately, or set --times after the maintenance window."
    else:
        label = ", ".join(overlapping)
        message = f"Kometa scheduled time{'s' if len(overlapping) > 1 else ''} {label} start{'s' if len(overlapping) == 1 else ''} during Plex maintenance ({window_str or f'{_minutes_to_hhmm(start_min)}-{_minutes_to_hhmm(end_min)}'}). Choose a time after the maintenance window."
    return {
        "message": message,
        "times": overlapping,
        "maintenance_start": _minutes_to_hhmm(start_min),
        "maintenance_end": _minutes_to_hhmm(end_min),
        "maintenance_window": window_str,
        "uses_default_schedule_time": uses_default,
    }


@app.route("/start-kometa", methods=["POST"])
def start_kometa():
    data = request.get_json() or {}
    command = data.get("command", "").strip()
    start_mode = _normalize_kometa_start_mode(data.get("start_mode"))
    if not command:
        return jsonify({"error": "No command provided"}), 400
    try:
        library_scheduling.validate_command_mode(_split_kometa_command_parts(command))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    from modules.plex_db_cache import command_cache_error

    cache_issue = command_cache_error(command, helpers.get_kometa_root_path())
    if cache_issue:
        return jsonify({"error": cache_issue, "status": "blocked", "blocked_by": "plex_db_cache"}), 400
    config_name = session.get("config_name") if has_request_context() else None
    _settings, kometa_section = _get_kometa_settings_section(config_name)
    selection = _resolve_kometa_selection(kometa_section)
    if selection.get("install_mode") == KOMETA_INSTALL_MODE_EXTERNAL:
        return jsonify({"error": "External Kometa mode cannot launch Kometa from Quickstart. Quickstart can only sync config and optional logs in this mode."}), 400

    if helpers.is_kometa_running():
        pid = helpers.get_kometa_pid()
        try:
            proc = psutil.Process(pid)
            started_at = datetime.fromtimestamp(proc.create_time()).isoformat()
            return jsonify({"error": f"Kometa is already running (PID: {pid}) since {started_at}.", "status": "running", "pid": pid, "started_at": started_at}), 400
        except Exception:
            return jsonify({"error": f"Kometa is already running (PID: {pid}).", "status": "running", "pid": pid}), 400
    else:
        proc = _find_running_kometa_process()
        if proc:
            try:
                with open(helpers.get_kometa_pid_file(), "w", encoding="utf-8") as f:
                    f.write(str(proc.pid))
                started_at = datetime.fromtimestamp(proc.create_time()).isoformat()
            except Exception:
                started_at = None
            payload = {"error": f"Kometa is already running (PID: {proc.pid}).", "status": "running", "pid": proc.pid}
            if started_at:
                payload["started_at"] = started_at
            return jsonify(payload), 400

    blocker = _get_active_work_blocker("kometa_run")
    if blocker:
        job = blocker.get("job") if isinstance(blocker.get("job"), dict) else {}
        payload = {
            "error": blocker.get("message") or "Cannot start Kometa right now.",
            "status": "blocked",
            "blocked_by": blocker.get("blocked_by"),
            "target_page": blocker.get("target_page"),
        }
        if job.get("job_id"):
            payload["job_id"] = job.get("job_id")
        if job.get("phase"):
            payload["phase"] = job.get("phase")
        return jsonify(payload), 409

    _clear_logscan_progress_snapshot()
    _update_run_context(command, start_mode=start_mode)

    maintenance_config_name = session.get("config_name")
    start_min, end_min, window_str = _resolve_maintenance_window_live(config_name=maintenance_config_name)
    if start_min is None or end_min is None:
        start_min, end_min, window_str = _resolve_maintenance_window_from_db(config_name=maintenance_config_name)
    schedule_conflict = _get_kometa_schedule_maintenance_conflict(command, start_min, end_min, window_str)
    if schedule_conflict:
        return (
            jsonify(
                {
                    "error": schedule_conflict["message"],
                    "status": "blocked",
                    "blocked_by": "maintenance_schedule",
                    "maintenance_window": window_str,
                    "schedule_conflict": schedule_conflict,
                }
            ),
            400,
        )
    if _is_within_maintenance_window(datetime.now(), start_min, end_min):
        _set_pending_kometa_start(command, session.get("config_name"), start_mode=start_mode)
        payload = {
            "status": "queued",
            "maintenance_window": window_str,
            "start_mode": start_mode,
            "queued_reason": "plex_maintenance",
        }
        payload.update(_build_kometa_queue_timing_payload(command, start_min, end_min, now=datetime.now()))
        return jsonify(payload), 202

    ok, result = _launch_kometa_command(command, session.get("config_name"), start_mode=start_mode)
    if ok:
        return jsonify({"status": "Kometa started", "pid": result, "start_mode": start_mode})
    code = 500
    if isinstance(result, str) and result.lower().startswith("kometa.py not found"):
        code = 404
    elif isinstance(result, str) and result.startswith("Invalid run command"):
        code = 400
    return jsonify({"error": result}), code


@app.route("/stop-kometa", methods=["POST"])
def stop_kometa():
    from modules.process_post_run import cancel_kometa_post_run

    cancel_kometa_post_run()
    _clear_pending_kometa_start()
    pid = helpers.get_kometa_pid()
    pid_file = helpers.get_kometa_pid_file()

    if not pid:
        procs = _find_running_kometa_processes()
        if not procs:
            return jsonify({"warning": "No active Kometa PID"}), 200
    else:
        procs = [_find_running_kometa_process()]
        procs = [p for p in procs if p is not None]

    try:
        if not procs:
            return jsonify({"warning": "No active Kometa process found."}), 200

        with RUN_CONTEXT_LOCK:
            RUN_CONTEXT["stop_requested_at"] = datetime.now(timezone.utc).isoformat()
            run_config_name = RUN_CONTEXT.get("config_name")

        not_kometa = []
        alive_after = []
        for proc in procs:
            # Ensure this really looks like a Kometa run before killing
            cmdline = " ".join(proc.cmdline() or [])
            if "kometa.py" not in cmdline:
                not_kometa.append(proc.pid)
                continue
            alive_after.extend(_stop_process_tree(proc))

        # Cleanup PID file regardless
        try:
            os.remove(pid_file)
        except Exception:
            pass
        _clear_process_metric_cache(pid, "kometa")
        _clear_run_context()
        try:
            _write_quickstart_stop_marker(helpers.get_kometa_root_path(), config_name=run_config_name, reason="user_stop")
        except Exception:
            pass

        if alive_after:
            alive_pids = ", ".join(str(p.pid) for p in alive_after if p is not None)
            return jsonify({"warning": f"Kometa stop requested, but some processes are still running: {alive_pids}"}), 200
        if not_kometa:
            return jsonify({"warning": f"Cleaned PID file. Non-Kometa PIDs detected: {', '.join(map(str, not_kometa))}"}), 200
        return jsonify({"success": True, "message": "Kometa stopped and cleaned up."}), 200

    except psutil.NoSuchProcess:
        # Process already gone; just clean up PID file
        try:
            os.remove(pid_file)
        except Exception:
            pass
        _clear_run_context()
        try:
            _write_quickstart_stop_marker(helpers.get_kometa_root_path(), config_name=session.get("config_name"), reason="process_missing")
        except Exception:
            pass
        return jsonify({"warning": "Process not found. Cleaned up PID file."}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to stop Kometa: {str(e)}"}), 500


def _kometa_command_has_schedule(command):
    times, _uses_default = _extract_kometa_scheduled_times(command)
    return bool(times)


def _kometa_log_looks_waiting_after_finished(log_path, started_at_ts=None):
    try:
        stats = log_path.stat()
    except Exception:
        return False
    if started_at_ts is not None and stats.st_mtime < (started_at_ts - 30):
        return False
    try:
        content = _read_text_tail(log_path, 4000)
    except Exception:
        return False
    finished_matches = list(re.finditer(r"\bFinished(?:\s+(?:Libraries|\d{1,2}:\d{2}))?\s+Run\b", content, flags=re.IGNORECASE))
    if not finished_matches:
        return False
    finished_match = finished_matches[-1]
    after_finished = content[finished_match.end() :]
    if re.search(r"Mapping\s+.+?\s+Library|Starting\s+(Run|Library)|Processing\s+", after_finished, flags=re.IGNORECASE):
        return False
    finished_at = None
    line_start = content.rfind("\n", 0, finished_match.start()) + 1
    line_end = content.find("\n", finished_match.end())
    if line_end == -1:
        line_end = len(content)
    finished_line = content[line_start:line_end]
    ts_match = re.search(r"\[(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})", finished_line)
    if ts_match:
        try:
            finished_at = datetime.strptime(f"{ts_match.group(1)} {ts_match.group(2)}", "%Y-%m-%d %H:%M:%S")
        except Exception:
            finished_at = None
    return {"finished_at": finished_at}


def _build_scheduled_waiting_payload(command, log_path, started_at_ts=None):
    if not _kometa_command_has_schedule(command):
        return None
    finished_info = _kometa_log_looks_waiting_after_finished(log_path, started_at_ts=started_at_ts)
    if not finished_info:
        return None
    now = datetime.now()
    payload = _build_kometa_schedule_timing_payload(command, now=now, after=finished_info.get("finished_at") or now)
    payload["message"] = "Kometa finished the current scheduled run and is waiting for the next scheduled time."
    payload["scheduled_waiting_reason"] = "between_runs"
    return payload


def _kometa_log_is_fresh_for_run(log_path, started_at_ts=None):
    if started_at_ts is None:
        return True
    try:
        stats = log_path.stat()
    except FileNotFoundError:
        return False
    except Exception:
        return True
    return stats.st_mtime >= (started_at_ts - 30)


def _build_scheduled_waiting_for_log_payload(command, log_path, started_at_ts=None):
    if not _kometa_command_has_schedule(command):
        return None
    if _kometa_log_is_fresh_for_run(log_path, started_at_ts=started_at_ts):
        return None
    payload = _build_kometa_schedule_timing_payload(command, now=datetime.now())
    payload["message"] = "Kometa scheduler is waiting for the next scheduled run and has not written a fresh meta.log for this run yet."
    payload["scheduled_waiting_reason"] = "waiting_for_log"
    return payload


@app.route("/kometa-status", methods=["GET"])
def kometa_status():
    try:
        _refresh_maintenance_window_availability(preserve_active_state=True)
    except Exception:
        pass
    pending = _peek_pending_kometa_start()
    pending_start = bool(pending)
    pending_requested_at = pending.get("requested_at") if pending else None
    pending_start_mode = _normalize_kometa_start_mode(pending.get("start_mode")) if pending else "current"
    pending_command = pending.get("command") if pending else None
    pending_timing = _get_pending_kometa_timing_payload(pending, include_window=False) if pending else {}
    ctx = _get_run_context()
    pid = helpers.get_kometa_pid()
    if not pid:
        proc = _find_running_kometa_process()
        if proc:
            try:
                with open(helpers.get_kometa_pid_file(), "w", encoding="utf-8") as f:
                    f.write(str(proc.pid))
                pid = proc.pid
            except Exception:
                pid = None
    if not pid:
        if not pending_start:
            _start_logscan_live_ingest("kometa")
            _clear_run_context()
        with MAINTENANCE_STATE_LOCK:
            maintenance_active = MAINTENANCE_STATE["active"]
            maintenance_paused = MAINTENANCE_STATE["paused"]
            maintenance_window = MAINTENANCE_STATE["window"]
            maintenance_paused_since = MAINTENANCE_STATE["paused_since"]
            queued_started_at = MAINTENANCE_STATE["queued_started_at"]
            window_unavailable = MAINTENANCE_STATE["window_unavailable"]
            window_unavailable_since = MAINTENANCE_STATE["window_unavailable_since"]
        return jsonify(
            status="queued" if pending_start else "not started",
            maintenance_active=maintenance_active,
            maintenance_paused=maintenance_paused,
            maintenance_window=maintenance_window,
            maintenance_paused_since=maintenance_paused_since,
            queued_started_at=queued_started_at,
            window_unavailable=window_unavailable,
            window_unavailable_since=window_unavailable_since,
            pending_start=pending_start,
            pending_requested_at=pending_requested_at,
            pending_start_mode=pending_start_mode,
            pending_command=pending_command,
            **pending_timing,
        )

    try:
        proc = psutil.Process(pid)
        # psutil can raise if finished between checks
        if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
            # Extra guard: ensure it's actually kometa.py
            cmdline = " ".join(proc.cmdline() or [])
            if "kometa.py" in cmdline:
                started_at_ts = proc.create_time()
                started_at = datetime.fromtimestamp(started_at_ts).isoformat()
                elapsed_seconds = max(0, int(time.time() - started_at_ts))
                cpu_percent = _calculate_process_cpu_percent(proc)
                io_stats = _calculate_process_io_stats(proc, "kometa") or {}
                mem_rss = proc.memory_info().rss
                try:
                    for child in proc.children(recursive=True):
                        try:
                            mem_rss += child.memory_info().rss
                        except Exception:
                            continue
                except Exception:
                    pass
                mem_rss_mb = mem_rss / (1024 * 1024)
                system_cpu_percent = _calculate_system_cpu_percent()
                vm = psutil.virtual_memory()
                system_mem_used_mb = (vm.total - vm.available) / (1024 * 1024)
                system_mem_total_mb = vm.total / (1024 * 1024)
                mem_percent = (mem_rss / vm.total) * 100.0 if vm.total else None
                with MAINTENANCE_STATE_LOCK:
                    maintenance_active = MAINTENANCE_STATE["active"]
                    maintenance_paused = MAINTENANCE_STATE["paused"]
                    maintenance_window = MAINTENANCE_STATE["window"]
                    maintenance_paused_since = MAINTENANCE_STATE["paused_since"]
                    queued_started_at = MAINTENANCE_STATE["queued_started_at"]
                    window_unavailable = MAINTENANCE_STATE["window_unavailable"]
                    window_unavailable_since = MAINTENANCE_STATE["window_unavailable_since"]
                context_command = ctx.get("command")
                active_command = context_command or cmdline
                active_log_path = helpers.get_kometa_log_dir() / "meta.log"
                scheduled_waiting = None
                if context_command:
                    scheduled_waiting = _build_scheduled_waiting_payload(
                        context_command,
                        active_log_path,
                        started_at_ts=started_at_ts,
                    ) or _build_scheduled_waiting_for_log_payload(
                        context_command,
                        active_log_path,
                        started_at_ts=started_at_ts,
                    )
                return jsonify(
                    status="scheduled_waiting" if scheduled_waiting else "running",
                    pid=pid,
                    started_at=started_at,
                    started_at_ts=started_at_ts,
                    elapsed_seconds=elapsed_seconds,
                    cpu_percent=round(cpu_percent, 1) if cpu_percent is not None else None,
                    memory_rss_mb=round(mem_rss_mb, 1),
                    memory_percent=round(mem_percent, 2) if mem_percent is not None else None,
                    disk_read_mb=round(io_stats.get("disk_read_mb"), 1) if io_stats.get("disk_read_mb") is not None else None,
                    disk_write_mb=round(io_stats.get("disk_write_mb"), 1) if io_stats.get("disk_write_mb") is not None else None,
                    disk_read_rate_mb_s=round(io_stats.get("disk_read_rate_mb_s"), 2) if io_stats.get("disk_read_rate_mb_s") is not None else None,
                    disk_write_rate_mb_s=round(io_stats.get("disk_write_rate_mb_s"), 2) if io_stats.get("disk_write_rate_mb_s") is not None else None,
                    system_cpu_percent=round(system_cpu_percent, 1) if system_cpu_percent is not None else None,
                    system_memory_percent=round(vm.percent, 1),
                    system_memory_used_mb=round(system_mem_used_mb, 1),
                    system_memory_total_mb=round(system_mem_total_mb, 1),
                    maintenance_active=maintenance_active,
                    maintenance_paused=maintenance_paused,
                    maintenance_window=maintenance_window,
                    maintenance_paused_since=maintenance_paused_since,
                    queued_started_at=queued_started_at,
                    window_unavailable=window_unavailable,
                    window_unavailable_since=window_unavailable_since,
                    pending_start=pending_start,
                    pending_requested_at=pending_requested_at,
                    start_mode=_normalize_kometa_start_mode(ctx.get("start_mode")),
                    active_command=active_command,
                    scheduled_waiting=bool(scheduled_waiting),
                    **(scheduled_waiting or {}),
                )
        # If we're here, it likely ended; try to get a return code
        try:
            from modules.process_lifecycle import get_launched_process

            # Share the Popen handle with the completion monitor. On POSIX,
            # psutil.wait() would otherwise consume its child's exit status.
            owned_proc = get_launched_process(pid)
            rc = (owned_proc if owned_proc is not None else proc).wait(timeout=0.1)
        except (psutil.TimeoutExpired, subprocess.TimeoutExpired):
            rc = None
        finally:
            # Clean PID if no longer an active kometa proc
            try:
                os.remove(helpers.get_kometa_pid_file())
            except Exception:
                pass
        _start_logscan_live_ingest("kometa")
        _clear_process_metric_cache(pid, "kometa")
        _clear_run_context()
        with MAINTENANCE_STATE_LOCK:
            maintenance_active = MAINTENANCE_STATE["active"]
            maintenance_paused = MAINTENANCE_STATE["paused"]
            maintenance_window = MAINTENANCE_STATE["window"]
            maintenance_paused_since = MAINTENANCE_STATE["paused_since"]
            queued_started_at = MAINTENANCE_STATE["queued_started_at"]
            window_unavailable = MAINTENANCE_STATE["window_unavailable"]
            window_unavailable_since = MAINTENANCE_STATE["window_unavailable_since"]
        return jsonify(
            status="done",
            return_code=rc if rc is not None else -1,
            maintenance_active=maintenance_active,
            maintenance_paused=maintenance_paused,
            maintenance_window=maintenance_window,
            maintenance_paused_since=maintenance_paused_since,
            queued_started_at=queued_started_at,
            window_unavailable=window_unavailable,
            window_unavailable_since=window_unavailable_since,
            pending_start=pending_start,
            pending_requested_at=pending_requested_at,
            start_mode=_normalize_kometa_start_mode(ctx.get("start_mode")),
            active_command=ctx.get("command"),
        )
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        _clear_process_metric_cache(pid, "kometa")
        try:
            os.remove(helpers.get_kometa_pid_file())
        except Exception:
            pass
        if not pending_start:
            _clear_run_context()
        with MAINTENANCE_STATE_LOCK:
            maintenance_active = MAINTENANCE_STATE["active"]
            maintenance_paused = MAINTENANCE_STATE["paused"]
            maintenance_window = MAINTENANCE_STATE["window"]
            maintenance_paused_since = MAINTENANCE_STATE["paused_since"]
            queued_started_at = MAINTENANCE_STATE["queued_started_at"]
            window_unavailable = MAINTENANCE_STATE["window_unavailable"]
            window_unavailable_since = MAINTENANCE_STATE["window_unavailable_since"]
        return jsonify(
            status="queued" if pending_start else "not started",
            maintenance_active=maintenance_active,
            maintenance_paused=maintenance_paused,
            maintenance_window=maintenance_window,
            maintenance_paused_since=maintenance_paused_since,
            queued_started_at=queued_started_at,
            window_unavailable=window_unavailable,
            window_unavailable_since=window_unavailable_since,
            pending_start=pending_start,
            pending_requested_at=pending_requested_at,
            pending_start_mode=pending_start_mode,
            pending_command=pending_command,
            **pending_timing,
        )


def _get_active_kometa_started_at_ts():
    pid = helpers.get_kometa_pid()
    candidates = []
    if pid:
        try:
            candidates.append(psutil.Process(pid))
        except Exception:
            pass
    try:
        proc = _find_running_kometa_process()
        if proc:
            candidates.append(proc)
    except Exception:
        pass
    for proc in candidates:
        try:
            if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                cmdline = " ".join(proc.cmdline() or [])
                if "kometa.py" in cmdline:
                    return proc.create_time()
        except Exception:
            continue
    return None


def _build_waiting_for_kometa_log_payload(log_path, status="waiting_for_log", started_at_ts=None):
    payload = {
        "status": status,
        "log": "",
        "log_mtime": None,
        "log_age_seconds": None,
        "log_is_stale": True,
        "log_path": str(log_path),
    }
    if status == "queued":
        pending = _peek_pending_kometa_start()
        payload.update(_get_pending_kometa_timing_payload(pending))
        payload.update(
            {
                "pending_start": True,
                "pending_requested_at": pending.get("requested_at") if pending else None,
                "pending_start_mode": _normalize_kometa_start_mode(pending.get("start_mode")) if pending else "current",
                "pending_command": pending.get("command") if pending else None,
                "message": "Kometa is queued and has not started writing a log yet.",
            }
        )
    else:
        ctx = _get_run_context()
        payload.update(_build_kometa_schedule_timing_payload(ctx.get("command"), now=datetime.now()))
        payload["pending_start"] = False
        payload["started_at_ts"] = started_at_ts
        payload["message"] = "Kometa is running but has not written a fresh meta.log for this run yet."
    return payload


def _get_kometa_log_wait_payload(log_path):
    pending = _peek_pending_kometa_start()
    active_started_at = _get_active_kometa_started_at_ts()
    if pending and active_started_at is None:
        return _build_waiting_for_kometa_log_payload(log_path, status="queued")
    if active_started_at is None:
        return None
    try:
        log_stats = log_path.stat()
    except FileNotFoundError:
        return _build_waiting_for_kometa_log_payload(log_path, started_at_ts=active_started_at)
    except Exception:
        return None
    if log_stats.st_mtime < (active_started_at - 30):
        return _build_waiting_for_kometa_log_payload(log_path, started_at_ts=active_started_at)
    return None


@app.route("/tail-log")
def tail_log():
    log_path = helpers.get_kometa_log_dir() / "meta.log"

    wait_payload = _get_kometa_log_wait_payload(log_path)
    if wait_payload:
        return jsonify(wait_payload)

    if not log_path.exists():
        return jsonify({"error": f"Log file not found at: {log_path}"}), 404

    try:
        size_param = request.args.get("size", "2000")
        download = request.args.get("download")
        stats_param = request.args.get("stats", "")
        include_stats = str(stats_param).lower() in ("1", "true", "yes", "on", "total")
        max_lines = None
        if size_param.lower() not in ("all", "full"):
            try:
                max_lines = max(1, min(int(size_param), 20000))
            except Exception:
                max_lines = 2000

        log_stats = None
        try:
            log_stats = log_path.stat()
        except Exception:
            log_stats = None

        if max_lines:
            log_content = _read_text_tail(log_path, max_lines)
        else:
            log_content = _read_text_tail(log_path, None)

        if download:
            return send_file(
                io.BytesIO(log_content.encode("utf-8")),
                mimetype="text/plain",
                as_attachment=True,
                download_name="meta.log",
            )

        def get_log_stats(path):
            try:
                stats = path.stat()
            except Exception:
                return None

            cached = LOG_STATS_CACHE
            if cached.get("mtime") == stats.st_mtime and cached.get("size") == stats.st_size:
                return cached.get("stats")

            counts = {
                "total_lines": 0,
                "cache": 0,
                "debug": 0,
                "info": 0,
                "warning": 0,
                "error": 0,
                "critical": 0,
                "trace": 0,
            }
            try:
                with path.open("r", encoding="utf-8", errors="replace") as handle:
                    for line in handle:
                        counts["total_lines"] += 1
                        upper = line.upper()
                        if "FROM CACHE" in upper or "[CACHE]" in upper:
                            counts["cache"] += 1
                        if "[DEBUG]" in upper:
                            counts["debug"] += 1
                        if "[INFO]" in upper:
                            counts["info"] += 1
                        if "[WARNING]" in upper:
                            counts["warning"] += 1
                        if "[ERROR]" in upper:
                            counts["error"] += 1
                        if "[CRITICAL]" in upper:
                            counts["critical"] += 1
                        if "TRACEBACK" in upper:
                            counts["trace"] += 1
            except Exception:
                return None

            LOG_STATS_CACHE.update({"mtime": stats.st_mtime, "size": stats.st_size, "stats": counts})
            return counts

        log_mtime = log_stats.st_mtime if log_stats else None
        log_age_seconds = None
        if log_mtime is not None:
            log_age_seconds = max(0, int(time.time() - log_mtime))

        kometa_started_at = None
        pid = helpers.get_kometa_pid()
        if pid:
            try:
                proc = psutil.Process(pid)
                if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                    cmdline = " ".join(proc.cmdline() or [])
                    if "kometa.py" in cmdline:
                        kometa_started_at = proc.create_time()
            except Exception:
                kometa_started_at = None

        log_is_stale = False
        if log_mtime is not None and kometa_started_at is not None:
            log_is_stale = log_mtime < (kometa_started_at - 30)
        log_is_previous_run = kometa_started_at is None

        response = {
            "log": log_content,
            "log_mtime": log_mtime,
            "log_age_seconds": log_age_seconds,
            "log_is_stale": log_is_stale,
            "log_is_previous_run": log_is_previous_run,
            "log_path": str(log_path),
        }
        if include_stats:
            stats = get_log_stats(log_path)
            if stats:
                response["stats"] = stats

        return jsonify(response)
    except Exception as e:
        return jsonify({"error": f"Failed to read log: {str(e)}"}), 500


def _read_text_tail(path, max_lines, encoding="utf-8", errors="replace", block_size=64 * 1024):
    if max_lines is None:
        return path.read_text(encoding=encoding, errors=errors)

    max_lines = max(1, int(max_lines))
    chunks = []
    newline_count = 0
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        offset = handle.tell()
        while offset > 0 and newline_count <= max_lines:
            read_size = min(block_size, offset)
            offset -= read_size
            handle.seek(offset)
            chunk = handle.read(read_size)
            if not chunk:
                break
            chunks.append(chunk)
            newline_count += chunk.count(b"\n")

    data = b"".join(reversed(chunks))
    if newline_count > max_lines:
        data = b"".join(data.splitlines(keepends=True)[-max_lines:])
    return data.decode(encoding, errors=errors)


def _json_safe_progress_value(value):
    if isinstance(value, dict):
        return {str(key): _json_safe_progress_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_progress_value(item) for item in value]
    try:
        json.dumps(value)
        return value
    except TypeError:
        if hasattr(value, "isoformat"):
            try:
                return value.isoformat()
            except Exception:
                pass
        return str(value)


def _normalize_progress_identity_value(value):
    if value in (None, ""):
        return None
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            pass
    return str(value)


def _progress_data_matches_run(data, started_at):
    if not isinstance(data, dict):
        return False
    if started_at in (None, ""):
        return True
    return _normalize_progress_identity_value(data.get("run_started_at")) == _normalize_progress_identity_value(started_at)


def _get_logscan_progress_snapshot_path():
    snapshot_dir = _get_logscan_cache_dir() / "progress"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    return snapshot_dir / "kometa-progress.json"


def _build_logscan_progress_snapshot_metadata(log_path, log_stats=None, aux_signature=None, started_at=None, config_path=None, run_mode=None):
    try:
        resolved_log_path = str(Path(log_path).resolve())
    except Exception:
        resolved_log_path = str(log_path)
    return {
        "version": LOGSCAN_PROGRESS_SNAPSHOT_VERSION,
        "log_path": resolved_log_path,
        "log_mtime": float(log_stats.st_mtime) if log_stats else None,
        "log_size": int(log_stats.st_size) if log_stats else None,
        "aux_signature": _json_safe_progress_value(aux_signature or ()),
        "run_started_at": _normalize_progress_identity_value(started_at),
        "config_path": str(config_path or "") or None,
        "run_mode": str(run_mode or "") or None,
    }


def _load_logscan_progress_snapshot(log_path, log_stats=None, started_at=None):
    path = _get_logscan_progress_snapshot_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict) or payload.get("version") != LOGSCAN_PROGRESS_SNAPSHOT_VERSION:
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    try:
        current_log_path = str(Path(log_path).resolve())
    except Exception:
        current_log_path = str(log_path)
    if metadata.get("log_path") != current_log_path:
        return None
    if log_stats and metadata.get("log_size") is not None:
        try:
            if int(metadata.get("log_size")) > int(log_stats.st_size):
                return None
        except Exception:
            return None
    snapshot_started_at = metadata.get("run_started_at") or data.get("run_started_at")
    if started_at not in (None, "") and _normalize_progress_identity_value(snapshot_started_at) != _normalize_progress_identity_value(started_at):
        return None
    return data


def _save_logscan_progress_snapshot(log_path, log_stats=None, aux_signature=None, started_at=None, config_path=None, run_mode=None, data=None):
    if not isinstance(data, dict) or not log_stats:
        return False
    path = _get_logscan_progress_snapshot_path()
    payload = {
        "version": LOGSCAN_PROGRESS_SNAPSHOT_VERSION,
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "metadata": _build_logscan_progress_snapshot_metadata(
            log_path,
            log_stats=log_stats,
            aux_signature=aux_signature,
            started_at=started_at,
            config_path=config_path,
            run_mode=run_mode,
        ),
        "data": _json_safe_progress_value(data),
    }
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp_path.write_text(json.dumps(payload, ensure_ascii=True, separators=(",", ":")) + "\n", encoding="utf-8")
        os.replace(tmp_path, path)
        return True
    except Exception:
        try:
            tmp_path.unlink()
        except Exception:
            pass
        return False


def _clear_logscan_progress_snapshot():
    LOGSCAN_PROGRESS_CACHE.update({"mtime": None, "size": None, "aux_signature": None, "data": None})
    try:
        _get_logscan_progress_snapshot_path().unlink()
    except FileNotFoundError:
        pass
    except Exception:
        pass


@app.route("/logscan/analyze", methods=["GET"])
def logscan_analyze():
    log_path = helpers.get_kometa_log_dir() / "meta.log"
    config_name = session.get("config_name")
    normalized_name = (config_name or "").strip().lower().replace(" ", "_") or "default"
    config_path = helpers.get_kometa_config_dir() / f"{normalized_name}_config.yml"

    wait_payload = _get_kometa_log_wait_payload(log_path)
    if wait_payload:
        wait_payload.update({"cached": False, "ingest_skipped": True, "summary": None, "recommendations": []})
        return jsonify(wait_payload)

    if not log_path.exists():
        return jsonify({"error": f"Log file not found at: {log_path}"}), 404

    try:
        stats = log_path.stat()
    except Exception as e:
        return jsonify({"error": f"Failed to stat log: {str(e)}"}), 500

    cached = LOGSCAN_ANALYSIS_CACHE
    if cached.get("version") == LOGSCAN_ANALYSIS_CACHE_VERSION and cached.get("mtime") == stats.st_mtime and cached.get("size") == stats.st_size:
        data = cached.get("data") or {}
        data["cached"] = True
        return jsonify(data)

    try:
        content = log_path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return jsonify({"error": f"Failed to read log: {str(e)}"}), 500

    analyzer = logscan.LogscanAnalyzer()
    result = analyzer.analyze_log_file(
        log_path,
        config_name=config_name,
        config_path=config_path,
    )
    summary = result.get("summary") if isinstance(result, dict) else None
    if summary:
        is_running = helpers.is_kometa_running()
        has_finish = bool(summary.get("finished_at"))
        run_complete = bool(summary.get("run_complete"))
        can_ingest = run_complete and has_finish and not is_running
        result["ingest_skipped"] = not can_ingest
        if can_ingest:
            if str(summary.get("tool_name") or "kometa").strip().lower() == "kometa":
                summary["progress_snapshot"] = _build_completed_log_progress_snapshot(
                    summary=summary,
                    content=content,
                    analyzer=analyzer,
                )
            ingest_cache = _load_logscan_ingest_cache()
            cache_logs = ingest_cache["logs"]
            cache_key = str(log_path.resolve())
            cached_entry = cache_logs.get(cache_key, {})
            cached_run_key = cached_entry.get("run_key")
            if not (cached_entry.get("run_complete") is True and cached_run_key == summary.get("run_key")):
                database.save_log_run(summary, recommendations=result.get("recommendations"))
            cache_logs[cache_key] = {
                "mtime": stats.st_mtime,
                "size": stats.st_size,
                "run_key": summary.get("run_key"),
                "run_complete": True,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            _save_logscan_ingest_cache(ingest_cache)
            try:
                _archive_finished_live_meta_log_if_idle(log_path.parent)
            except Exception:
                pass
            try:
                _archive_rotated_logs(log_path.parent)
            except Exception:
                pass
            if _logscan_needs_reingest(cache_logs, log_path.parent):
                _start_logscan_auto_reingest(log_path.parent)

    result["cached"] = False
    LOGSCAN_ANALYSIS_CACHE.update({"mtime": stats.st_mtime, "size": stats.st_size, "version": LOGSCAN_ANALYSIS_CACHE_VERSION, "data": dict(result)})
    return jsonify(result)


@app.route("/logscan/progress", methods=["GET"])
def logscan_progress():
    kometa_root = helpers.get_kometa_root_path()
    log_path = helpers.get_kometa_log_dir() / "meta.log"
    sidecar_path = _get_kometa_maintenance_sidecar_path(kometa_root)
    pending_path = _get_kometa_pending_marker_path(kometa_root)

    wait_payload = _get_kometa_log_wait_payload(log_path)
    if wait_payload:
        wait_payload.update({"libraries": [], "total_count": 0, "completed_count": 0})
        return jsonify(wait_payload)

    if not log_path.exists():
        return jsonify({"error": f"Log file not found at: {log_path}"}), 404

    try:
        from copy import deepcopy

        size_arg = request.args.get("size")
        size_param = size_arg if size_arg is not None else "4000"
        max_lines = None
        if size_param.lower() not in ("all", "full"):
            try:
                max_lines = max(1, min(int(size_param), 20000))
            except Exception:
                max_lines = 4000
        force_full_read = max_lines is None
        running = helpers.is_kometa_running()

        if not running:
            try:
                _flush_quickstart_pending_markers(kometa_root, require_process_stopped=True)
            except Exception:
                pass

        log_stats = None
        try:
            log_stats = log_path.stat()
        except Exception:
            log_stats = None

        def _build_aux_signature():
            signature = []
            for aux_path in (pending_path, sidecar_path):
                try:
                    if aux_path.exists() and aux_path.is_file():
                        aux_stats = aux_path.stat()
                        signature.append((aux_path.name.lower(), aux_stats.st_mtime, aux_stats.st_size))
                except Exception:
                    continue
            return tuple(signature)

        aux_signature = _build_aux_signature()

        cached = LOGSCAN_PROGRESS_CACHE

        def _cache_matches_progress_signature():
            if not log_stats:
                return False
            if cached.get("mtime") != log_stats.st_mtime or cached.get("size") != log_stats.st_size:
                return False
            cached_aux_signature = cached.get("aux_signature")
            if not aux_signature and cached_aux_signature in (None, ()):
                return True
            return cached_aux_signature == aux_signature

        def _read_progress_log_content():
            if force_full_read:
                return _read_logscan_text(log_path)
            content = _read_text_tail(log_path, max_lines)
            try:
                aux_content = []
                for aux_path in (pending_path, sidecar_path):
                    if aux_path.exists() and aux_path.is_file():
                        text = aux_path.read_text(encoding="utf-8", errors="replace").strip()
                        if text:
                            aux_content.append(text)
                if aux_content:
                    content = f"{content.rstrip()}\n" + "\n".join(aux_content) + "\n"
            except Exception:
                pass
            return content

        def _coerce_progress_datetime(value):
            if not value:
                return None
            try:
                ts = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                if ts.tzinfo is not None:
                    ts = ts.astimezone().replace(tzinfo=None)
                return ts
            except Exception:
                return None

        def refresh_live_progress_elapsed(data, running, started_at):
            if not isinstance(data, dict) or not running:
                return data
            data = deepcopy(data)
            now_ts = datetime.now()

            prep_locked = data.get("preparation_seconds")
            if not isinstance(prep_locked, (int, float)):
                prep_start = _coerce_progress_datetime(started_at)
                if prep_start and now_ts > prep_start:
                    data["preparation_elapsed_seconds"] = max(0, int((now_ts - prep_start).total_seconds()))

            current_library = data.get("current_library")
            phase_current = data.get("phase_current")
            phase_starts = data.get("phase_starts") or {}
            if current_library and phase_current and isinstance(phase_starts, dict):
                phase_key = f"{current_library}||{phase_current}"
                start_ts = _coerce_progress_datetime(phase_starts.get(phase_key))
                if start_ts:
                    base = 0
                    for entry in data.get("libraries") or []:
                        if entry.get("name") == current_library:
                            durations = entry.get("durations") or {}
                            if isinstance(durations.get(phase_current), (int, float)):
                                base = int(durations.get(phase_current) or 0)
                            break
                    data["current_phase_elapsed_seconds"] = base + max(0, int((now_ts - start_ts).total_seconds()))

            if data.get("playlist_running"):
                playlist_started_at = _coerce_progress_datetime(data.get("playlist_started_at"))
                if playlist_started_at:
                    playlist_total = data.get("playlist_total_seconds")
                    base = int(playlist_total or 0) if isinstance(playlist_total, (int, float)) else 0
                    data["playlist_elapsed_seconds"] = base + max(0, int((now_ts - playlist_started_at).total_seconds()))

            return data

        def normalize_progress_for_stopped(data, running, stopped_requested):
            if not isinstance(data, dict) or running:
                return data
            data = deepcopy(data)
            stopped_library = data.get("current_library")
            data["current_library"] = None
            data["phase_current"] = None
            libraries = data.get("libraries")
            if isinstance(libraries, list):
                for entry in libraries:
                    status = entry.get("status")
                    name = entry.get("name")
                    if status == "In progress":
                        if stopped_requested:
                            entry["status"] = "Stopped"
                    elif stopped_library and name == stopped_library and status not in ("Done", "Skipped"):
                        if stopped_requested:
                            entry["status"] = "Stopped"
            return data

        def normalize_progress_for_finished(data):
            if not isinstance(data, dict) or not data.get("run_finished"):
                return data
            data = deepcopy(data)
            data["current_library"] = None
            data["phase_current"] = None
            data["playlist_running"] = False
            libraries = data.get("libraries")
            if isinstance(libraries, list):
                completed = 0
                for entry in libraries:
                    if not isinstance(entry, dict):
                        continue
                    if entry.get("status") == "Skipped":
                        continue
                    entry["status"] = "Done"
                    completed += 1
                data["completed_count"] = completed
                data["total_count"] = data.get("total_count") or len(libraries)
            return data

        ctx = _get_run_context()
        selected = ctx.get("selected_libraries")
        started_at = ctx.get("started_at")
        config_path = ctx.get("config_path")
        run_mode = ctx.get("run_mode") or "all"
        stopped_requested = bool(ctx.get("stop_requested_at"))
        cached_data = LOGSCAN_PROGRESS_CACHE.get("data")
        cache_matches_run = _progress_data_matches_run(cached_data, started_at)
        if not cache_matches_run:
            persisted_data = _load_logscan_progress_snapshot(log_path, log_stats=log_stats, started_at=started_at)
            if persisted_data:
                cached_data = persisted_data
                LOGSCAN_PROGRESS_CACHE["data"] = cached_data
                cache_matches_run = True

        # Seed progress from the full log when no explicit size was requested and
        # the current run has no matching cached progress state yet. After the
        # cache is warm, later polls can safely use the faster tail parse.
        if size_arg is None and not cache_matches_run:
            max_lines = None
            force_full_read = True

        if not force_full_read and _cache_matches_progress_signature():
            data = cached.get("data") or {}
            data = refresh_live_progress_elapsed(data, running, started_at)
            data = normalize_progress_for_finished(data)
            data = normalize_progress_for_stopped(data, running, stopped_requested)
            return jsonify(data)

        if cached_data and not _progress_data_matches_run(cached_data, started_at):
            LOGSCAN_PROGRESS_CACHE.update({"mtime": None, "size": None, "aux_signature": None, "data": None})
            cached_data = None
        analyzer = logscan.LogscanAnalyzer()
        config_data = _load_progress_config(config_path)
        log_content = _read_progress_log_content()
        progress = analyzer.extract_progress(
            log_content,
            library_list=_get_progress_library_list(
                selected_libraries=selected,
                config_path=config_path,
                config_data=config_data,
            ),
            selected_libraries=selected,
            previous=cached_data,
            run_started_at=started_at,
            now_ts=datetime.now(timezone.utc),
            is_running=running,
        )
        phase_order = _get_progress_run_order(config_data=config_data)
        allowed_phases = phase_order or ["operations", "metadata", "collections", "overlays"]
        playlists_configured = bool(config_data.get("playlists")) if isinstance(config_data, dict) else False
        if run_mode in ("collections", "overlays", "operations", "metadata", "playlists") and not progress.get("run_finished"):
            allowed_phases = [run_mode]
            progress["phase_current"] = run_mode
            progress["phases_completed"] = []
        elif "playlists" not in allowed_phases:
            allowed_phases = allowed_phases + ["playlists"]
        progress["allowed_phases"] = allowed_phases
        progress["phase_order"] = allowed_phases
        progress["playlists_configured"] = playlists_configured
        maintenance_summary = analyzer.extract_maintenance_summary(log_content)
        progress["maintenance_summary"] = maintenance_summary if isinstance(maintenance_summary, dict) else {}
        progress["maintenance_had_pause"] = bool((progress.get("maintenance_summary") or {}).get("had_pause"))
        progress = normalize_progress_for_finished(progress)
        progress = normalize_progress_for_stopped(progress, running, stopped_requested)
        if log_stats:
            progress["last_log_at"] = datetime.fromtimestamp(log_stats.st_mtime, tz=timezone.utc).isoformat()
            progress["run_started_at"] = started_at
            LOGSCAN_PROGRESS_CACHE.update(
                {
                    "mtime": log_stats.st_mtime,
                    "size": log_stats.st_size,
                    "aux_signature": aux_signature,
                    "data": progress,
                }
            )
            _save_logscan_progress_snapshot(
                log_path,
                log_stats=log_stats,
                aux_signature=aux_signature,
                started_at=started_at,
                config_path=config_path,
                run_mode=run_mode,
                data=progress,
            )
        return jsonify(progress)
    except Exception as e:
        return jsonify({"error": f"Failed to analyze log progress: {str(e)}"}), 500


def _update_logscan_trends_request_state(request_id, **updates):
    now = datetime.now(timezone.utc).isoformat()
    with logscan_trends_request_lock:
        current_request_id = logscan_trends_request_state.get("request_id")
        if current_request_id != request_id or updates.get("reset"):
            logscan_trends_request_state.clear()
            logscan_trends_request_state.update(
                {
                    "request_id": request_id,
                    "started_at": now,
                    "started_monotonic": time.perf_counter(),
                }
            )
        updates.pop("reset", None)
        logscan_trends_request_state.update(updates)
        logscan_trends_request_state["updated_at"] = now


def _logscan_trends_request_snapshot(request_id=None):
    with logscan_trends_request_lock:
        snapshot = dict(logscan_trends_request_state)
    if request_id and snapshot.get("request_id") != request_id:
        return {
            "status": "unknown",
            "request_id": request_id,
            "message": "No active Analytics request matches this browser request.",
        }
    started_monotonic = snapshot.pop("started_monotonic", None)
    if isinstance(started_monotonic, (int, float)):
        snapshot["elapsed_seconds"] = max(0, round(time.perf_counter() - started_monotonic, 1))
    return snapshot


@app.route("/logscan/trends/status", methods=["GET"])
def logscan_trends_status():
    request_id = str(request.args.get("request_id") or "").strip() or None
    return jsonify(_logscan_trends_request_snapshot(request_id=request_id))


@app.route("/logscan/trends", methods=["GET"])
def logscan_trends():
    request_started_at = time.perf_counter()
    request_id = str(request.args.get("request_id") or uuid.uuid4()).strip()[:80]
    raw_limit = str(request.args.get("limit", "50")).strip().lower()
    if raw_limit == "all":
        limit = None
    else:
        try:
            limit = int(raw_limit)
        except Exception:
            limit = 50
        limit = max(1, min(limit, 500))

    def _include_flag(name):
        return str(request.args.get(name, "1")).strip().lower() not in {"0", "false", "no", "off"}

    include_ingest_health = _include_flag("include_ingest_health")
    include_archive_storage = _include_flag("include_archive_storage")
    include_incomplete = _include_flag("include_incomplete")
    lightweight_request = not include_ingest_health and not include_archive_storage and not include_incomplete

    def _phase(phase, detail=None, **extra):
        payload = {
            "status": "running",
            "phase": phase,
            "detail": detail,
            "limit": raw_limit,
            "lightweight": lightweight_request,
            "include_ingest_health": include_ingest_health,
            "include_archive_storage": include_archive_storage,
            "include_incomplete": include_incomplete,
        }
        payload.update(extra)
        _update_logscan_trends_request_state(request_id, **payload)

    def _finish(status, **extra):
        _update_logscan_trends_request_state(request_id, status=status, **extra)

    _update_logscan_trends_request_state(
        request_id,
        reset=True,
        status="running",
        phase="starting",
        detail="Preparing Analytics request.",
        limit=raw_limit,
        lightweight=lightweight_request,
        include_ingest_health=include_ingest_health,
        include_archive_storage=include_archive_storage,
        include_incomplete=include_incomplete,
    )

    try:
        _phase("checking_reingest", "Checking whether an Analytics reingest is already running.")
        snapshot = _logscan_reingest_snapshot()
        if logscan_ingest_lock.locked() or snapshot.get("status") == "running":
            _phase("counting_runs", "A reingest is running; counting saved runs before returning progress.")
            total_runs = database.get_log_runs_count()
            running_health = {
                "source": "running",
                "status": snapshot.get("status") or "running",
                "job_id": snapshot.get("job_id"),
                "trigger": snapshot.get("trigger"),
                "migration_level": snapshot.get("migration_level"),
                "total": snapshot.get("total", 0),
                "scanned": snapshot.get("scanned", 0),
                "ingested": snapshot.get("ingested", 0),
                "duplicates": snapshot.get("duplicates", 0),
                "skipped_incomplete": snapshot.get("skipped_incomplete", 0),
                "skipped_invalid": snapshot.get("skipped_invalid", 0),
                "errors": snapshot.get("errors", 0),
                "current_file": snapshot.get("current_file"),
                "needs_reingest": True,
                "pending_active": True,
            }
            _finish("complete", phase="active_reingest", total_runs=total_runs, loaded_runs=0)
            return jsonify(
                {
                    "request_id": request_id,
                    "runs": [],
                    "incomplete_runs": [],
                    "total_runs": total_runs,
                    "total_incomplete_runs": 0,
                    "ingest_health": running_health,
                    "archive_storage": None,
                    "reingest_running": True,
                    "reingest": snapshot,
                }
            )

        if not lightweight_request:
            _phase("archiving_live_logs", "Checking for completed live logs that should be archived before Analytics loads.")
            try:
                _ingest_completed_live_logs("imagemaid")
                _archive_finished_live_meta_log_if_idle()
            except Exception:
                pass
        _phase("counting_runs", "Counting saved Analytics runs in the local database.")
        total_runs = database.get_log_runs_count()
        _phase("loading_runs", "Loading saved run rows from the Analytics database.", total_runs=total_runs)
        raw_runs = database.get_log_runs(limit=limit)
        raw_incomplete_runs = []
        all_incomplete_runs = []
        if include_incomplete:
            _phase("loading_incomplete_runs", "Loading incomplete run records.", total_runs=total_runs, loaded_runs=len(raw_runs))
            raw_incomplete_runs = _get_logscan_incomplete_runs(limit=limit)
            all_incomplete_runs = _get_logscan_incomplete_runs(limit=None)

        visible_run_keys = {run.get("run_key") for run in raw_runs if isinstance(run, dict) and run.get("run_key")}
        visible_run_keys.update(run.get("run_key") for run in raw_incomplete_runs if isinstance(run, dict) and run.get("run_key"))
        full_archive_context = include_archive_storage or include_ingest_health
        _phase(
            "building_resolution_context",
            "Resolving cached log paths for visible rows." if not full_archive_context else "Resolving archived log paths and config references.",
            total_runs=total_runs,
            loaded_runs=len(raw_runs),
        )
        resolution_context = _build_logscan_resolution_context(
            include_candidate_files=full_archive_context,
            run_keys=None if full_archive_context else visible_run_keys,
        )
        _phase(
            "annotating_runs",
            "Annotating saved runs for filters, tables, and chart labels.",
            total_runs=total_runs,
            loaded_runs=len(raw_runs),
        )
        runs = _annotate_logscan_runs(raw_runs, context=resolution_context)
        incomplete_runs = _annotate_logscan_runs(raw_incomplete_runs, context=resolution_context) if include_incomplete else []
        payload = {
            "request_id": request_id,
            "runs": runs,
            "incomplete_runs": incomplete_runs,
            "total_runs": total_runs,
            "total_incomplete_runs": len(all_incomplete_runs),
            "ingest_health": _logscan_ingest_health() if include_ingest_health else None,
            "archive_storage": None,
            "reingest_running": False,
        }
        if include_archive_storage:
            _phase("summarizing_archive_storage", "Calculating archived log storage totals.", total_runs=total_runs, loaded_runs=len(runs))
            all_runs = database.get_log_runs(limit=None) if total_runs else []
            payload["archive_storage"] = _get_logscan_archive_storage_summary(
                all_runs=all_runs,
                incomplete_runs=all_incomplete_runs,
                context=resolution_context,
            )
        elapsed = time.perf_counter() - request_started_at
        _finish("complete", phase="complete", total_runs=total_runs, loaded_runs=len(runs), elapsed_seconds=round(elapsed, 1))
        if elapsed >= 2:
            helpers.ts_log(
                f"Analytics trends request took {elapsed:.2f}s (limit={raw_limit}, lightweight={lightweight_request}, runs={len(runs)}, total={total_runs}).",
                level="WARNING",
            )
        return jsonify(payload)
    except Exception as exc:
        _finish("error", phase="error", error=str(exc))
        raise


@app.route("/logscan/trends/ingest-health", methods=["GET"])
def logscan_trends_ingest_health():
    validate_archives = str(request.args.get("validate_archives", "0")).strip().lower() in {"1", "true", "yes", "on"}
    snapshot = _logscan_reingest_snapshot()
    if logscan_ingest_lock.locked() or snapshot.get("status") == "running":
        return jsonify(
            {
                "source": "running",
                "status": snapshot.get("status") or "running",
                "job_id": snapshot.get("job_id"),
                "trigger": snapshot.get("trigger"),
                "migration_level": snapshot.get("migration_level"),
                "total": snapshot.get("total", 0),
                "scanned": snapshot.get("scanned", 0),
                "ingested": snapshot.get("ingested", 0),
                "duplicates": snapshot.get("duplicates", 0),
                "skipped_incomplete": snapshot.get("skipped_incomplete", 0),
                "skipped_invalid": snapshot.get("skipped_invalid", 0),
                "errors": snapshot.get("errors", 0),
                "current_file": snapshot.get("current_file"),
                "needs_reingest": True,
                "pending_active": True,
            }
        )
    return jsonify(_logscan_ingest_health(validate_archives=validate_archives))


@app.route("/logscan/trends/archive-storage", methods=["GET"])
def logscan_trends_archive_storage():
    snapshot = _logscan_reingest_snapshot()
    if logscan_ingest_lock.locked() or snapshot.get("status") == "running":
        return jsonify({"status": "running", "archive_storage": None, "reingest": snapshot}), 202
    scan_disk = str(request.args.get("scan_disk", "0")).strip().lower() in {"1", "true", "yes", "on"}
    all_runs = database.get_log_runs(limit=None) if database.get_log_runs_count() else []
    all_incomplete_runs = _get_logscan_incomplete_runs(limit=None)
    run_keys = {run.get("run_key") for run in list(all_runs or []) + list(all_incomplete_runs or []) if isinstance(run, dict) and run.get("run_key")}
    resolution_context = _build_logscan_resolution_context(include_candidate_files=scan_disk, run_keys=None if scan_disk else run_keys)
    return jsonify(
        {
            "status": "idle",
            "archive_storage": _get_logscan_archive_storage_summary(
                all_runs=all_runs,
                incomplete_runs=all_incomplete_runs,
                context=resolution_context,
            ),
        }
    )


@app.route("/logscan/trends/incomplete-runs", methods=["GET"])
def logscan_trends_incomplete_runs():
    snapshot = _logscan_reingest_snapshot()
    if logscan_ingest_lock.locked() or snapshot.get("status") == "running":
        return jsonify({"status": "running", "incomplete_runs": [], "total_incomplete_runs": 0, "reingest": snapshot}), 202
    raw_limit = str(request.args.get("limit", "50")).strip().lower()
    if raw_limit == "all":
        limit = None
    else:
        try:
            limit = int(raw_limit)
        except Exception:
            limit = 50
        limit = max(1, min(limit, 500))
    resolution_context = _build_logscan_resolution_context()
    runs = _annotate_logscan_runs(_get_logscan_incomplete_runs(limit=limit), context=resolution_context)
    all_runs = _get_logscan_incomplete_runs(limit=None)
    return jsonify({"status": "idle", "incomplete_runs": runs, "total_incomplete_runs": len(all_runs)})


@app.route("/logscan/trends/recommendations", methods=["GET"])
def logscan_trends_recommendations():
    run_key = request.args.get("run_key")
    if not run_key:
        return jsonify({"error": "run_key required"}), 400
    recommendations = database.get_log_run_recommendations(run_key)
    run_record = database.get_log_run(run_key)
    if not recommendations:
        incomplete_run = _get_logscan_incomplete_run(run_key)
        if incomplete_run:
            recommendations = incomplete_run.get("recommendations") if isinstance(incomplete_run.get("recommendations"), list) else []
            if not run_record:
                run_record = incomplete_run
    return jsonify({"run_key": run_key, "recommendations": recommendations, "run": run_record})


@app.route("/logscan/trends/reset", methods=["POST"])
def logscan_trends_reset():
    database.clear_log_runs()
    _clear_logscan_ingest_cache()
    try:
        missing_log = _get_logscan_cache_dir() / "meta_people_missing.log"
        if missing_log.exists():
            missing_log.unlink()
    except Exception:
        pass
    return jsonify({"success": True})


def _logscan_reingest_snapshot():
    with logscan_reingest_lock:
        active = _get_active_background_job("logscan_reingest")
        if active:
            return active
        last_job_id = logscan_reingest_state.get("job_id")
        if last_job_id:
            payload = _get_background_job(last_job_id)
            if payload:
                return payload
        return dict(logscan_reingest_state)


def _update_logscan_reingest_state(**updates):
    with logscan_reingest_lock:
        job_id = str(updates.get("job_id") or logscan_reingest_state.get("job_id") or "").strip() or None
        status = str(updates.get("status") or "").strip().lower()
        create_if_missing = bool(job_id or status in {"queued", "running", "complete", "error"})
        payload = _ensure_background_job(
            "logscan_reingest",
            job_id=job_id,
            create_if_missing=create_if_missing,
            trigger=str(updates.get("trigger") or "manual").strip() or "manual",
            phase=str(updates.get("phase") or "queued").strip() or "queued",
            status=status or "running",
            target_page=JOB_TARGET_PAGES.get("logscan_reingest"),
        )
        if payload:
            next_job_id = payload.get("job_id")
            shared_updates = dict(updates)
            shared_updates.pop("job_id", None)
            payload = _update_background_job(next_job_id, **shared_updates) or payload
            logscan_reingest_state.clear()
            logscan_reingest_state.update(payload)
            return
        logscan_reingest_state.update(updates)


def _reset_logscan_reingest_state():
    with logscan_reingest_lock:
        job_id = logscan_reingest_state.get("job_id")
        _clear_active_background_job("logscan_reingest", job_id=job_id)
        logscan_reingest_state.clear()
        logscan_reingest_state.update(
            {
                "status": "idle",
                "job_id": None,
                "trigger": None,
                "migration_level": None,
            }
        )


def _get_logscan_archive_size_details(info, archive_paths=None):
    if not isinstance(info, dict):
        return {"size": 0, "original_size": 0, "compressed_size": 0}
    path_key = None
    if info.get("path"):
        try:
            path_key = str(Path(info["path"]).resolve())
        except Exception:
            path_key = None
    archive_entry = archive_paths.get(path_key) if isinstance(archive_paths, dict) and path_key else None
    size = info.get("size")
    if not isinstance(size, int) and isinstance(archive_entry, dict):
        size = archive_entry.get("size")
    size = int(size) if isinstance(size, int) else 0
    is_compressed = bool(info.get("is_compressed"))
    if not is_compressed and info.get("path"):
        is_compressed = _is_logscan_gzip_path(info["path"])
    original_size = info.get("original_size")
    if not isinstance(original_size, int) and isinstance(archive_entry, dict):
        original_size = archive_entry.get("original_size") or archive_entry.get("uncompressed_size")
    if not isinstance(original_size, int) and is_compressed and info.get("path"):
        original_size = _get_logscan_gzip_original_size(info["path"])
    if not isinstance(original_size, int) and not is_compressed:
        original_size = size
    compressed_size = info.get("compressed_size")
    if not isinstance(compressed_size, int) and isinstance(archive_entry, dict):
        compressed_size = archive_entry.get("compressed_size")
    if not isinstance(compressed_size, int):
        compressed_size = size
    return {
        "size": size,
        "original_size": int(original_size) if isinstance(original_size, int) else 0,
        "compressed_size": int(compressed_size) if isinstance(compressed_size, int) else 0,
    }


def _get_logscan_archive_storage_summary(all_runs=None, incomplete_runs=None, context=None):
    context = context or _build_logscan_resolution_context()
    archive_paths = {}
    for entry in context.get("cache_entries", []):
        path = entry.get("path")
        if not path or (entry.get("location") or _classify_logscan_file_location(path)) != "archive":
            continue
        archive_paths[str(path.resolve())] = entry
    for entry in context.get("candidate_files", []):
        path = entry.get("path")
        if not path or _classify_logscan_file_location(path) != "archive":
            continue
        archive_paths[str(path.resolve())] = entry

    tracked_paths = set()
    tracked_bytes = 0
    tracked_original_bytes = 0
    tracked_compressed_bytes = 0
    for run in list(all_runs or []) + list(incomplete_runs or []):
        if not isinstance(run, dict):
            continue
        info = _resolve_logscan_run_log_info(run.get("run_key"), run_record=run, context=context)
        if not info or info.get("location") != "archive" or not info.get("path"):
            continue
        path_key = str(Path(info["path"]).resolve())
        if path_key in tracked_paths:
            continue
        tracked_paths.add(path_key)
        size_info = _get_logscan_archive_size_details(info, archive_paths=archive_paths)
        tracked_bytes += size_info["size"]
        tracked_original_bytes += size_info["original_size"]
        tracked_compressed_bytes += size_info["compressed_size"]

    total_archived_bytes = 0
    total_archived_original_bytes = 0
    total_archived_compressed_bytes = 0
    for entry in archive_paths.values():
        size_info = _get_logscan_archive_size_details(entry, archive_paths=archive_paths)
        total_archived_bytes += size_info["size"]
        total_archived_original_bytes += size_info["original_size"]
        total_archived_compressed_bytes += size_info["compressed_size"]

    total_archived_files = len(archive_paths)
    tracked_archived_files = len(tracked_paths)
    extra_archived_files = max(0, total_archived_files - tracked_archived_files)
    extra_archived_bytes = max(0, total_archived_bytes - tracked_bytes)
    extra_original_bytes = max(0, total_archived_original_bytes - tracked_original_bytes)
    extra_compressed_bytes = max(0, total_archived_compressed_bytes - tracked_compressed_bytes)
    kometa_keep_limit = _get_logscan_keep_limit("kometa")
    imagemaid_keep_limit = _get_logscan_keep_limit("imagemaid")
    return {
        "archived_bytes": tracked_bytes,
        "archived_original_bytes": tracked_original_bytes,
        "archived_compressed_bytes": tracked_compressed_bytes,
        "archived_files": tracked_archived_files,
        "disk_archived_bytes": total_archived_bytes,
        "disk_archived_original_bytes": total_archived_original_bytes,
        "disk_archived_compressed_bytes": total_archived_compressed_bytes,
        "disk_archived_files": total_archived_files,
        "extra_archived_files": extra_archived_files,
        "extra_archived_bytes": extra_archived_bytes,
        "extra_archived_original_bytes": extra_original_bytes,
        "extra_archived_compressed_bytes": extra_compressed_bytes,
        "keep_limit": kometa_keep_limit,
        "retention_label": f"Kometa: {_format_archived_log_retention_label(kometa_keep_limit)} | ImageMaid: {_format_archived_log_retention_label(imagemaid_keep_limit)}",
        "kometa_keep_limit": kometa_keep_limit,
        "imagemaid_keep_limit": imagemaid_keep_limit,
        "kometa_retention_label": _format_archived_log_retention_label(kometa_keep_limit),
        "imagemaid_retention_label": _format_archived_log_retention_label(imagemaid_keep_limit),
        "compression_ready": True,
        "disk_scan_skipped": not bool(context.get("candidate_files_scanned")),
    }


def _normalize_logscan_archive_filenames(archive_dir=None):
    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if not isinstance(cache_logs, dict):
        cache_logs = {}
    renamed = 0
    skipped = 0
    errors = []
    cache_dirty = False

    archive_dirs = []
    if archive_dir:
        archive_dirs.append(Path(archive_dir))
    else:
        archive_dirs.extend([_get_logscan_archive_dir("kometa"), _get_logscan_archive_dir("imagemaid"), _get_logscan_archive_root_dir()])

    for current_archive_dir in archive_dirs:
        if not current_archive_dir.exists():
            continue
        for marker_glob in ("*.quickstart-maintenance.log", "*.quickstart-pending.log"):
            for sidecar_path in current_archive_dir.glob(marker_glob):
                try:
                    source_key = str(sidecar_path.resolve())
                    sidecar_path.unlink()
                    if source_key in cache_logs:
                        cache_logs.pop(source_key, None)
                        cache_dirty = True
                    renamed += 1
                except Exception as exc:
                    errors.append(f"Failed to remove archived Quickstart marker artifact {sidecar_path}: {exc}")

    for path in sorted(_iter_logscan_candidate_files(include_archive=True, include_compressed=True), key=lambda item: item.name.lower()):
        if _classify_logscan_file_location(path) != "archive":
            continue
        try:
            stats = path.stat()
            current_tool = _detect_logscan_tool_from_path(path)
            target_archive_dir = Path(archive_dir) if archive_dir else _get_logscan_archive_dir(current_tool)
            target_archive_dir.mkdir(parents=True, exist_ok=True)
            target = _build_logscan_archive_destination(
                path,
                target_archive_dir,
                stats=stats,
                preferred_suffix=".log.gz" if not _is_logscan_gzip_path(path) else None,
            )
            if target.resolve() == path.resolve():
                skipped += 1
                continue
            source_key = str(path.resolve())
            target_key = str(target.resolve())
            if _is_logscan_gzip_path(path):
                shutil.move(str(path), str(target))
            else:
                archived_path = _archive_log_file(path, target_archive_dir)
                if not archived_path:
                    raise RuntimeError("archive compression failed")
                target = archived_path
                target_key = str(target.resolve())
            if source_key in cache_logs:
                cache_logs[target_key] = cache_logs.pop(source_key)
                cache_dirty = True
            renamed += 1
        except Exception as exc:
            errors.append(f"Failed to normalize archived log {path}: {exc}")
    if cache_dirty:
        ingest_cache["logs"] = cache_logs
        _save_logscan_ingest_cache(ingest_cache)
    return {"renamed": renamed, "skipped": skipped, "errors": errors}


def _logscan_needs_reingest(cache_logs, log_dir):
    return bool(_get_logscan_delta_files(log_dir=log_dir, include_archive=False))


def _get_logscan_invalid_archived_logs(log_dir=None, limit=None):
    log_dir = Path(log_dir) if log_dir else helpers.get_kometa_log_dir()
    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if not isinstance(cache_logs, dict):
        cache_logs = {}

    invalid_logs = []
    kometa_analyzer = None
    for path in _get_logscan_log_files(log_dir=log_dir, include_archive=True):
        if _classify_logscan_file_location(path, log_dir=log_dir) != "archive":
            continue
        cache_key = str(path.resolve())
        cache_entry = cache_logs.get(cache_key)
        if _logscan_cache_entry_matches(path, cache_entry=cache_entry):
            continue

        tool_name = _detect_logscan_tool_from_path(path, log_dir=log_dir)
        reason = "unrecognized"
        reason_detail = None
        try:
            content = _read_logscan_text(path, encoding="utf-8", errors="replace")
            if tool_name == "imagemaid":
                result = _analyze_imagemaid_log_content(content, log_path=path)
            else:
                if kometa_analyzer is None:
                    kometa_analyzer = logscan.LogscanAnalyzer()
                result = kometa_analyzer.analyze_content(content, log_path=path, include_people_scan=False)
            summary = result.get("summary") if isinstance(result, dict) else None
            if summary:
                continue
            if not str(content or "").strip():
                reason = "empty"
        except Exception as exc:
            reason = "read_error"
            reason_detail = str(exc)

        try:
            stats = path.stat()
            size = int(stats.st_size)
            mtime = stats.st_mtime
        except Exception:
            size = None
            mtime = None
        invalid_logs.append(
            {
                "name": path.name,
                "path": cache_key,
                "tool_name": tool_name,
                "reason": reason,
                "reason_detail": reason_detail,
                "size": size,
                "mtime": mtime,
            }
        )

    invalid_logs.sort(key=lambda item: item.get("mtime") or 0, reverse=True)
    if limit is None:
        return invalid_logs
    try:
        safe_limit = max(0, int(limit))
    except (TypeError, ValueError):
        safe_limit = 0
    return invalid_logs[:safe_limit]


def _logscan_ingest_health(log_dir=None, include_archive=False, validate_archives=False):
    log_dir = Path(log_dir) if log_dir else helpers.get_kometa_log_dir()
    log_dir_exists = log_dir.exists()
    imagemaid_log_dir = _get_logscan_live_dir("imagemaid")
    imagemaid_dir_exists = imagemaid_log_dir.exists()
    log_files = _get_logscan_log_files(log_dir=log_dir, include_archive=include_archive) if (log_dir_exists or imagemaid_dir_exists) else []
    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache["logs"]
    missing = []
    incomplete = []
    tracked = 0
    complete = 0
    pending_active = False
    latest_updated = None
    kometa_running = helpers.is_kometa_running()
    imagemaid_running = helpers.is_imagemaid_running()

    for path in log_files:
        tool_name = _detect_logscan_tool_from_path(path, log_dir=log_dir)
        if tool_name == "kometa" and kometa_running and path.name.lower() == "meta.log":
            pending_active = True
            continue
        if tool_name == "imagemaid" and imagemaid_running and _classify_logscan_file_location(path, log_dir=log_dir) == "live":
            pending_active = True
            continue
        entry = cache_logs.get(str(path.resolve()))
        if not entry:
            missing.append(path.name)
            continue
        tracked += 1
        updated_at = entry.get("updated_at")
        if updated_at and (latest_updated is None or updated_at > latest_updated):
            latest_updated = updated_at
        if entry.get("run_complete"):
            complete += 1
        else:
            incomplete.append(path.name)

    total = len(log_files) - (1 if pending_active else 0)
    if total < 0:
        total = 0
    needs_reingest = bool(missing or incomplete)
    invalid_archived = _get_logscan_invalid_archived_logs(log_dir=log_dir) if validate_archives else []

    return {
        "source": "health",
        "log_dir_missing": not log_dir_exists and not imagemaid_dir_exists,
        "total": total,
        "tracked": tracked,
        "complete": complete,
        "missing": len(missing),
        "incomplete": len(incomplete),
        "missing_sample": missing[:5],
        "incomplete_sample": incomplete[:5],
        "invalid_archived_count": len(invalid_archived),
        "invalid_archived_sample": [entry.get("name") for entry in invalid_archived[:5] if entry.get("name")],
        "archive_scan_skipped": not bool(include_archive or validate_archives),
        "needs_reingest": needs_reingest,
        "pending_active": pending_active,
        "last_updated": latest_updated,
    }


def _start_logscan_auto_reingest(log_dir):
    if logscan_ingest_lock.locked():
        return False
    snapshot = _logscan_reingest_snapshot()
    if snapshot.get("status") == "running":
        return False
    job_id = secrets.token_urlsafe(8)
    _update_logscan_reingest_state(
        status="running",
        job_id=job_id,
        trigger="auto",
        started_at=datetime.now(timezone.utc).isoformat(),
        finished_at=None,
        total=0,
        scanned=0,
        ingested=0,
        duplicates=0,
        skipped_incomplete=0,
        skipped_invalid=0,
        errors=0,
        current_file=None,
        missing_people_unique=0,
        missing_people_logs=0,
        missing_people_log_ready=False,
        missing_people_log_lines=0,
        sample_incomplete=[],
        sample_errors=[],
    )
    thread = threading.Thread(target=_run_logscan_reingest_job, args=(job_id, False), daemon=True, name="logscan-auto-reingest")
    thread.start()
    return True


def _logscan_live_ingest_candidates(tool_name="kometa", log_dir=None):
    tool_name = _normalize_logscan_tool_name(tool_name)
    live_dir = _get_logscan_live_dir(tool_name, log_dir=log_dir if tool_name == "kometa" else None)
    if not live_dir.exists():
        return []
    if tool_name == "kometa":
        path = live_dir / "meta.log"
        return [path] if path.exists() and path.is_file() else []
    return [path for path in sorted(live_dir.glob("*.log*"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True) if path.is_file() and ".log" in path.name.lower()]


def _logscan_live_ingest_has_work(tool_name="kometa", log_dir=None):
    try:
        candidates = _logscan_live_ingest_candidates(tool_name, log_dir=log_dir)
        if not candidates:
            return False
        ingest_cache = _load_logscan_ingest_cache()
        cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
        if not isinstance(cache_logs, dict):
            cache_logs = {}
        for path in candidates:
            try:
                stats = path.stat()
                cache_key = str(path.resolve())
                if not _logscan_cache_entry_matches(path, cache_entry=cache_logs.get(cache_key, {}), stats=stats):
                    return True
            except Exception:
                continue
    except Exception:
        return False
    return False


def _start_logscan_live_ingest(tool_name="kometa", log_dir=None):
    tool_name = _normalize_logscan_tool_name(tool_name)
    if logscan_ingest_lock.locked():
        return False
    snapshot = _logscan_reingest_snapshot()
    if snapshot.get("status") == "running":
        return False
    if not _logscan_live_ingest_has_work(tool_name, log_dir=log_dir):
        return False
    job_id = secrets.token_urlsafe(8)
    now = datetime.now(timezone.utc).isoformat()
    current_file = "meta.log" if tool_name == "kometa" else None
    _update_logscan_reingest_state(
        status="running",
        job_id=job_id,
        trigger=f"{tool_name}_run_complete",
        phase="ingesting_live_log",
        started_at=now,
        finished_at=None,
        total=1,
        scanned=0,
        ingested=0,
        archived=0,
        duplicates=0,
        skipped_incomplete=0,
        skipped_invalid=0,
        errors=0,
        current_file=current_file,
        missing_people_unique=0,
        missing_people_logs=0,
        missing_people_log_ready=False,
        missing_people_log_lines=0,
        sample_incomplete=[],
        sample_errors=[],
    )
    raw_log_dir = str(log_dir) if log_dir else None
    thread = threading.Thread(
        target=_run_logscan_live_ingest_job,
        args=(job_id, tool_name, raw_log_dir),
        daemon=True,
        name=f"logscan-live-ingest-{tool_name}",
    )
    thread.start()
    return True


def _run_logscan_live_ingest_job(job_id, tool_name, raw_log_dir=None):
    if not logscan_ingest_lock.acquire(blocking=False):
        _update_logscan_reingest_state(
            status="error",
            job_id=job_id,
            error="Logscan ingest already running.",
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return
    try:
        with app.app_context():
            log_dir = Path(raw_log_dir) if raw_log_dir else None
            current_file = "meta.log" if tool_name == "kometa" else None
            _update_logscan_reingest_state(
                status="running",
                job_id=job_id,
                phase="ingesting_live_log",
                current_file=current_file,
                total=1,
                scanned=0,
            )
            result = _ingest_completed_live_logs(tool_name, log_dir=log_dir, ingest_lock_held=True)
            ingested = int(result.get("ingested") or 0) if isinstance(result, dict) else 0
            archived = int(result.get("archived") or 0) if isinstance(result, dict) else 0
            _update_logscan_reingest_state(
                status="complete",
                job_id=job_id,
                phase="complete",
                scanned=1,
                ingested=ingested,
                archived=archived,
                errors=0,
                current_file=None,
                finished_at=datetime.now(timezone.utc).isoformat(),
                success=True,
            )
    except Exception as exc:
        _update_logscan_reingest_state(
            status="error",
            job_id=job_id,
            error=str(exc),
            errors=1,
            current_file=None,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
    finally:
        logscan_ingest_lock.release()


def _ingest_completed_live_logs(tool_name="kometa", log_dir=None, *, ingest_lock_held=False):
    if not ingest_lock_held and not logscan_ingest_lock.acquire(blocking=False):
        return {"ingested": 0, "archived": 0}
    try:
        return _ingest_completed_live_logs_unlocked(tool_name, log_dir=log_dir)
    finally:
        if not ingest_lock_held:
            logscan_ingest_lock.release()


def _ingest_completed_live_logs_unlocked(tool_name="kometa", log_dir=None):
    tool_name = _normalize_logscan_tool_name(tool_name)
    if tool_name == "kometa" and helpers.is_kometa_running():
        return {"ingested": 0, "archived": 0}
    if tool_name == "imagemaid" and helpers.is_imagemaid_running():
        return {"ingested": 0, "archived": 0}

    live_dir = _get_logscan_live_dir(tool_name, log_dir=log_dir if tool_name == "kometa" else None)
    if not live_dir.exists():
        return {"ingested": 0, "archived": 0}

    if tool_name == "kometa":
        candidates = [live_dir / "meta.log"]
    else:
        candidates = [
            path for path in sorted(live_dir.glob("*.log*"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True) if path.is_file() and ".log" in path.name.lower()
        ]

    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if not isinstance(cache_logs, dict):
        cache_logs = {}
    cache_dirty = False
    ingested = 0
    archived = 0

    analyzer = logscan.LogscanAnalyzer()
    archive_dir = _get_logscan_archive_dir(tool_name)

    for path in candidates:
        try:
            path = Path(path)
            if not path.exists() or not path.is_file():
                continue
            stats = path.stat()
            cache_key = str(path.resolve())
            cached_entry = cache_logs.get(cache_key, {})
            if _logscan_cache_entry_matches(path, cache_entry=cached_entry, stats=stats):
                continue
            content_md5 = _calculate_logscan_file_md5(path)
            _duplicate_key, duplicate_entry = _find_logscan_cache_entry_by_md5(cache_logs, content_md5, exclude_path=path)
            if duplicate_entry:
                cache_logs[cache_key] = {
                    **duplicate_entry,
                    "mtime": stats.st_mtime,
                    "size": stats.st_size,
                    "content_md5": content_md5,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                cache_dirty = True
                continue

            content = _read_logscan_text(path, encoding="utf-8", errors="replace")
            if tool_name == "imagemaid":
                result = _analyze_imagemaid_log_content(content, log_path=path)
            else:
                result = analyzer.analyze_content(content, log_path=path, include_people_scan=False)
            summary = result.get("summary") if isinstance(result, dict) else None
            recommendations = result.get("recommendations") if isinstance(result, dict) else None
            if not isinstance(recommendations, list):
                recommendations = []
            if not isinstance(summary, dict):
                continue
            if not summary.get("run_complete"):
                incomplete_cache_fields = {}
                if tool_name == "kometa":
                    incomplete_cache_fields = _build_incomplete_resume_cache_fields(
                        path,
                        cache_entry={
                            "mtime": stats.st_mtime,
                            "size": stats.st_size,
                            "run_key": summary.get("run_key"),
                            "tool_name": tool_name,
                            "run_complete": False,
                            "summary": summary,
                            "recommendations": recommendations,
                        },
                        config_name=summary.get("config_name"),
                    )
                cache_logs[cache_key] = {
                    "mtime": stats.st_mtime,
                    "size": stats.st_size,
                    "content_md5": content_md5,
                    "run_key": summary.get("run_key"),
                    "tool_name": tool_name,
                    "run_complete": False,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "summary": summary,
                    "recommendations": recommendations,
                    **incomplete_cache_fields,
                }
                cache_dirty = True
                continue

            if tool_name == "kometa":
                summary["progress_snapshot"] = _build_completed_log_progress_snapshot(
                    summary=summary,
                    content=content,
                    analyzer=analyzer,
                )
            cached_run_key = cached_entry.get("run_key")
            saved_complete_run = cached_entry.get("run_complete") is True and cached_run_key == summary.get("run_key")
            if not saved_complete_run:
                if database.save_log_run(summary, recommendations=recommendations):
                    ingested += 1
                    saved_complete_run = True

            cache_logs[cache_key] = {
                "mtime": stats.st_mtime,
                "size": stats.st_size,
                "content_md5": content_md5,
                "run_key": summary.get("run_key"),
                "tool_name": tool_name,
                "run_complete": True,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            cache_dirty = True

            if tool_name == "kometa":
                archived_path = _archive_log_file(path, archive_dir, log_dir=live_dir, allow_live_meta=True)
            else:
                archived_path = _archive_log_file(path, archive_dir, log_dir=live_dir)
            if archived_path:
                try:
                    archived_stats = archived_path.stat()
                    if not path.exists():
                        cache_logs.pop(cache_key, None)
                    archive_entry = {
                        "mtime": archived_stats.st_mtime,
                        "size": archived_stats.st_size,
                        "content_md5": content_md5,
                        "run_key": summary.get("run_key"),
                        "tool_name": tool_name,
                        "run_complete": True,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                    if _is_logscan_gzip_path(archived_path):
                        archive_entry["compressed_size"] = archived_stats.st_size
                        archive_entry["original_size"] = int(stats.st_size)
                    cache_logs[str(archived_path.resolve())] = archive_entry
                    cache_dirty = True
                    archived += 1
                    if saved_complete_run:
                        queue_completed_log(archived_path, summary, tool_name, source_mtime=stats.st_mtime)
                except Exception:
                    pass
        except Exception:
            continue

    if cache_dirty:
        ingest_cache["logs"] = cache_logs
        _save_logscan_ingest_cache(ingest_cache)
        _prune_logscan_archive(archive_dir)
    return {"ingested": ingested, "archived": archived}


def _archive_log_file(path, archive_dir, log_dir=None, allow_live_meta=False):
    try:
        path = Path(path)
        if not path.exists() or not path.is_file():
            return None
        if _is_logscan_maintenance_sidecar(path):
            return None
        current_tool = _detect_logscan_tool_from_path(path)
        if path.name.lower() == "meta.log" and not allow_live_meta:
            return None
        if log_dir and path.resolve().parent != Path(log_dir).resolve():
            return None
        flush_result = None
        if path.name.lower() == "meta.log":
            flush_result = _flush_quickstart_pending_markers(path.parent.parent.parent, require_process_stopped=True)
        elif current_tool == "imagemaid" and path.name.lower() == "imagemaid.log":
            flush_result = _flush_imagemaid_pending_markers(path.parent.parent.parent, log_path=path, require_process_stopped=True)
        if isinstance(flush_result, dict) and not flush_result.get("flushed"):
            helpers.ts_log(
                f"Skipping archive for {path.name} because pending Quickstart markers could not be flushed ({flush_result.get('anchor')}).",
                level="WARNING",
            )
            return None
        archive_dir = Path(archive_dir)
        archive_dir.mkdir(parents=True, exist_ok=True)
        src_stats = path.stat()
        should_compress = not _is_logscan_gzip_path(path)
        preferred_suffix = ".log.gz" if should_compress else None
        copy_source = path.name.lower() == "meta.log" and log_dir and path.resolve().parent == Path(log_dir).resolve()
        dest = _build_logscan_archive_destination(path, archive_dir, stats=src_stats, preferred_suffix=preferred_suffix)
        if dest.exists():
            if not copy_source:
                path.unlink()
            return dest
        if should_compress:
            try:
                with path.open("rb") as source, gzip.open(dest, "wb") as target:
                    shutil.copyfileobj(source, target)
                os.utime(dest, (src_stats.st_atime, src_stats.st_mtime))
                if not copy_source:
                    path.unlink()
            except Exception:
                try:
                    if dest.exists():
                        dest.unlink()
                except Exception:
                    pass
                raise
        else:
            shutil.move(str(path), str(dest))
        return dest
    except Exception:
        return None


logscan_archive_result = _normalize_logscan_archive_filenames()
if logscan_archive_result.get("renamed"):
    helpers.ts_log(
        f"Normalized {logscan_archive_result['renamed']} archived log file(s) to the canonical archive layout.",
        level="INFO",
    )
if logscan_archive_result.get("errors"):
    for msg in logscan_archive_result["errors"]:
        helpers.ts_log(msg, level="WARNING")


def _archive_finished_live_meta_log_if_idle(log_dir=None):
    if not logscan_ingest_lock.acquire(blocking=False):
        return None
    try:
        return _archive_finished_live_meta_log_if_idle_unlocked(log_dir=log_dir)
    finally:
        logscan_ingest_lock.release()


def _archive_finished_live_meta_log_if_idle_unlocked(log_dir=None):
    log_dir = Path(log_dir) if log_dir else helpers.get_kometa_log_dir()
    live_path = (log_dir / "meta.log").resolve()
    if helpers.is_kometa_running():
        return None
    if not live_path.exists() or not live_path.is_file():
        return None

    ingest_cache = _load_logscan_ingest_cache()
    cache_logs = ingest_cache.get("logs", {}) if isinstance(ingest_cache, dict) else {}
    if not isinstance(cache_logs, dict):
        return None

    live_key = str(live_path)
    live_entry = cache_logs.get(live_key)
    if not isinstance(live_entry, dict):
        return None
    if live_entry.get("run_complete") is not True:
        return None
    if not live_entry.get("run_key"):
        return None

    content_md5 = _calculate_logscan_file_md5(live_path)
    existing_archive_key, _existing_archive_entry = _find_logscan_cache_entry_by_md5(cache_logs, content_md5, exclude_path=live_path)
    if existing_archive_key:
        existing_archive_path = Path(existing_archive_key)
        if existing_archive_path.exists() and _classify_logscan_file_location(existing_archive_path) == "archive":
            queue_saved_completed_log(existing_archive_path, live_entry, "kometa")
            return existing_archive_path

    archive_dir = _get_logscan_archive_dir()
    archived_path = _archive_log_file(live_path, archive_dir, log_dir=log_dir, allow_live_meta=True)
    if not archived_path:
        return None

    try:
        archived_stats = archived_path.stat()
        archived_key = str(archived_path.resolve())
    except Exception:
        return None

    updated_entry = dict(live_entry)
    original_size = live_entry.get("original_size") or live_entry.get("size")
    try:
        original_size = int(original_size) if original_size is not None else int(live_path.stat().st_size)
    except Exception:
        original_size = None
    updated_entry["mtime"] = archived_stats.st_mtime
    updated_entry["size"] = archived_stats.st_size
    updated_entry["compressed_size"] = archived_stats.st_size
    if original_size is not None:
        updated_entry["original_size"] = original_size
    updated_entry["content_md5"] = content_md5
    updated_entry["updated_at"] = datetime.now(timezone.utc).isoformat()
    live_entry["content_md5"] = content_md5
    if original_size is not None:
        live_entry["original_size"] = original_size
    cache_logs[live_key] = live_entry
    cache_logs[archived_key] = updated_entry
    ingest_cache["logs"] = cache_logs
    _save_logscan_ingest_cache(ingest_cache)
    _prune_logscan_archive(archive_dir)
    queue_saved_completed_log(archived_path, live_entry, "kometa")
    return archived_path


def _archive_rotated_logs(log_dir):
    archived = 0
    archive_dir = _get_logscan_archive_dir()
    for path in Path(log_dir).glob("*meta*.log*"):
        if not path.is_file():
            continue
        suffixes = [suffix.lower() for suffix in path.suffixes]
        if suffixes and suffixes[-1] in (".gz", ".zip", ".7z"):
            continue
        if ".log" not in path.name.lower():
            continue
        if path.name.lower() == "meta.log":
            continue
        if _archive_log_file(path, archive_dir, log_dir=log_dir):
            archived += 1
    _prune_logscan_archive(archive_dir)
    return archived


def _archive_rotated_log_and_update_cache(path, cache_logs, archive_dir, run_key=None, run_complete=False):
    try:
        source_path = Path(path).resolve()
    except Exception:
        return None
    if source_path.name.lower() == "meta.log":
        return None
    archived_path = _archive_log_file(source_path, archive_dir, log_dir=source_path.parent)
    if not archived_path:
        return None
    try:
        archived_stats = archived_path.stat()
        archived_key = str(archived_path.resolve())
    except Exception:
        return None
    source_key = str(source_path)
    existing_entry = cache_logs.get(source_key, {}) if isinstance(cache_logs, dict) else {}
    if not isinstance(existing_entry, dict):
        existing_entry = {}
    updated_entry = dict(existing_entry)
    updated_entry["mtime"] = archived_stats.st_mtime
    updated_entry["size"] = archived_stats.st_size
    if _is_logscan_gzip_path(archived_path):
        updated_entry["compressed_size"] = archived_stats.st_size
        try:
            updated_entry["original_size"] = int(existing_entry.get("original_size") or source_path.stat().st_size)
        except Exception:
            pass
    else:
        updated_entry["original_size"] = archived_stats.st_size
    updated_entry["run_complete"] = bool(run_complete)
    updated_entry["tool_name"] = _detect_logscan_tool_from_path(source_path)
    updated_entry["updated_at"] = datetime.now(timezone.utc).isoformat()
    if run_key:
        updated_entry["run_key"] = run_key
    if isinstance(cache_logs, dict):
        cache_logs.pop(source_key, None)
        cache_logs[archived_key] = updated_entry
    return archived_path


def _prune_logscan_archive(archive_dir):
    tool_name = _detect_logscan_tool_from_path(Path(archive_dir))
    keep_limit = _get_logscan_keep_limit(tool_name)
    if keep_limit <= 0:
        return 0
    archive_dir = Path(archive_dir)
    if not archive_dir.exists():
        return 0
    candidates = []
    for path in archive_dir.glob("*.log*"):
        if not path.is_file():
            continue
        if _is_logscan_maintenance_sidecar(path):
            continue
        suffixes = [suffix.lower() for suffix in path.suffixes]
        if suffixes and suffixes[-1] in (".zip", ".7z"):
            continue
        if ".log" not in path.name.lower():
            continue
        candidates.append(path)
    if len(candidates) <= keep_limit:
        return 0
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    to_remove = candidates[keep_limit:]
    removed = 0
    for path in to_remove:
        try:
            path.unlink()
            removed += 1
        except Exception:
            continue
    if removed:
        cache = _load_logscan_ingest_cache()
        logs = cache.get("logs", {})
        changed = False
        for path in to_remove:
            key = str(path.resolve())
            if key in logs:
                logs.pop(key, None)
                changed = True
        if changed:
            cache["logs"] = logs
            _save_logscan_ingest_cache(cache)
    return removed


def _extract_logscan_missing_people_header(text, max_lines=200):
    header_lines = []
    for line in text.splitlines():
        header_lines.append(line)
        if "Locating config..." in line:
            break
        if len(header_lines) >= max_lines:
            break
    return "\n".join(header_lines).rstrip()


def _iter_logscan_missing_people_export_paths(cache_logs):
    if not isinstance(cache_logs, dict):
        return []
    candidates = []
    seen_paths = set()
    seen_md5s = set()
    for raw_path, entry in cache_logs.items():
        if not isinstance(entry, dict):
            continue
        if entry.get("run_complete") is not True:
            continue
        if _normalize_logscan_tool_name(entry.get("tool_name") or _detect_logscan_tool_from_path(raw_path)) != "kometa":
            continue
        content_md5 = str(entry.get("content_md5") or "").strip()
        if content_md5:
            if content_md5 in seen_md5s:
                continue
            seen_md5s.add(content_md5)
        try:
            path = Path(raw_path)
            resolved = path.resolve()
        except Exception:
            continue
        if resolved in seen_paths:
            continue
        seen_paths.add(resolved)
        try:
            if not resolved.exists() or not resolved.is_file():
                continue
            stats = resolved.stat()
        except Exception:
            continue
        candidates.append((stats.st_mtime, resolved))
    candidates.sort(key=lambda item: item[0])
    return [path for _mtime, path in candidates]


def _rebuild_logscan_missing_people_export(cache_logs, analyzer=None):
    cache_dir = _get_logscan_cache_dir()
    missing_people_log = cache_dir / "meta_people_missing.log"
    missing_people_meta = cache_dir / "meta_people_missing.json"
    missing_people_unique = set()
    missing_people_logs = 0
    missing_people_blocks = []
    missing_people_seen_blocks = set()
    missing_people_seen_names = set()
    missing_people_header = None
    sample_errors = []

    analyzer = analyzer or logscan.LogscanAnalyzer()
    for path in _iter_logscan_missing_people_export_paths(cache_logs):
        try:
            content = _read_logscan_text(path, encoding="utf-8", errors="replace")
            people_items = analyzer.collect_missing_people_lines(
                content,
                available_index=getattr(analyzer, "_people_index", None),
                log_path=path,
            )
        except Exception as exc:
            if len(sample_errors) < 5:
                sample_errors.append(f"{path.name}: {exc}")
            continue
        if not people_items:
            continue
        log_names = set()
        for item in people_items:
            names = {str(name).strip().lower() for name in item.get("names", set()) if str(name).strip()}
            if not names:
                continue
            log_names.update(names)
            if names.issubset(missing_people_seen_names):
                continue
            block = item.get("block")
            if block and block not in missing_people_seen_blocks:
                missing_people_blocks.append(block)
                missing_people_seen_blocks.add(block)
            missing_people_seen_names.update(names)
        if log_names:
            missing_people_logs += 1
            missing_people_unique.update(log_names)
            if missing_people_header is None:
                missing_people_header = _extract_logscan_missing_people_header(content)

    missing_people_log_ready = False
    missing_people_log_lines = 0
    if missing_people_blocks:
        try:
            missing_people_log_lines = sum(len(block.splitlines()) for block in missing_people_blocks)
            output_parts = []
            if missing_people_header:
                output_parts.append(missing_people_header)
                missing_people_log_lines += len(missing_people_header.splitlines())
            output_parts.extend(missing_people_blocks)
            missing_people_log.write_text("\n".join(output_parts).rstrip() + "\n", encoding="utf-8")
            missing_people_log_ready = True
            try:
                missing_people_meta.write_text(
                    json.dumps(
                        {
                            "missing_people_unique": len(missing_people_unique),
                            "missing_people_logs": missing_people_logs,
                            "missing_people_log_lines": missing_people_log_lines,
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                        },
                        ensure_ascii=True,
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
            except Exception:
                pass
        except Exception as exc:
            if len(sample_errors) < 5:
                sample_errors.append(f"{missing_people_log.name}: {exc}")
    else:
        try:
            if missing_people_log.exists():
                missing_people_log.unlink()
            if missing_people_meta.exists():
                missing_people_meta.unlink()
        except Exception:
            pass

    return {
        "missing_people_unique": len(missing_people_unique),
        "missing_people_logs": missing_people_logs,
        "missing_people_log_ready": missing_people_log_ready,
        "missing_people_log_lines": missing_people_log_lines,
        "sample_errors": sample_errors,
    }


def _perform_logscan_reingest(reset, job_id=None, update_state=True):
    if not logscan_ingest_lock.acquire(blocking=False):
        message = "Logscan ingest already running."
        if update_state:
            _update_logscan_reingest_state(status="error", error=message, finished_at=datetime.now(timezone.utc).isoformat())
        return {"success": False, "error": message}
    started_at = datetime.now(timezone.utc).isoformat()
    if update_state:
        _update_logscan_reingest_state(
            status="running",
            job_id=job_id,
            started_at=started_at,
            finished_at=None,
            total=0,
            scanned=0,
            ingested=0,
            duplicates=0,
            skipped_incomplete=0,
            skipped_invalid=0,
            errors=0,
            current_file=None,
            missing_people_unique=0,
            missing_people_logs=0,
            missing_people_log_ready=False,
            missing_people_log_lines=0,
            sample_incomplete=[],
            sample_errors=[],
        )

    try:
        ingest_cache = _load_logscan_ingest_cache()
        cache_dirty = False
        if reset:
            database.clear_log_runs()
            ingest_cache = {"version": 1, "logs": {}}
            _clear_logscan_ingest_cache()
            cache_dirty = True
        cache_logs = ingest_cache["logs"]

        kometa_log_dir = helpers.get_kometa_log_dir()
        imagemaid_log_dir = _get_logscan_live_dir("imagemaid")
        if not kometa_log_dir.exists() and not imagemaid_log_dir.exists():
            message = f"Log folders not found at: {kometa_log_dir} or {imagemaid_log_dir}"
            if update_state:
                _update_logscan_reingest_state(status="error", error=message, finished_at=datetime.now(timezone.utc).isoformat())
            return {"success": False, "error": message}

        log_files = _get_logscan_log_files(log_dir=kometa_log_dir, include_archive=True) if reset else _get_logscan_delta_files(log_dir=kometa_log_dir, include_archive=True)
        total_files = len(log_files)
        if update_state:
            _update_logscan_reingest_state(total=total_files)

        analyzer = logscan.LogscanAnalyzer()
        preload_path = next((path for path in log_files if _detect_logscan_tool_from_path(path, log_dir=kometa_log_dir) == "kometa"), None)
        if preload_path:
            analyzer.preload_people_index(preload_path)
        ingested = 0
        duplicates = 0
        skipped_incomplete = 0
        skipped_invalid = 0
        errors = 0
        sample_incomplete = []
        sample_errors = []

        def _flush_ingest_cache_progress(force=False):
            nonlocal cache_dirty
            if not cache_dirty:
                return
            if force:
                ingest_cache["logs"] = cache_logs
                _save_logscan_ingest_cache(ingest_cache)
                cache_dirty = False

        for idx, path in enumerate(log_files, start=1):
            if update_state:
                _update_logscan_reingest_state(current_file=path.name, scanned=max(0, idx - 1))
            try:
                stats = path.stat()
                cache_key = str(path.resolve())
                cached_entry = cache_logs.get(cache_key, {})
                cached_run_key = cached_entry.get("run_key")
                content_md5 = _calculate_logscan_file_md5(path)
                _duplicate_key, duplicate_entry = _find_logscan_cache_entry_by_md5(cache_logs, content_md5, exclude_path=path)
                if duplicate_entry:
                    cache_logs[cache_key] = {
                        **duplicate_entry,
                        "mtime": stats.st_mtime,
                        "size": stats.st_size,
                        "content_md5": content_md5,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                    cache_dirty = True
                    duplicates += 1
                    if update_state:
                        _update_logscan_reingest_state(
                            scanned=idx,
                            ingested=ingested,
                            duplicates=duplicates,
                            skipped_incomplete=skipped_incomplete,
                            skipped_invalid=skipped_invalid,
                            errors=errors,
                        )
                    if idx % LOGSCAN_INGEST_CACHE_FLUSH_INTERVAL == 0:
                        _flush_ingest_cache_progress(force=True)
                    continue
                skip_save_if_cached = cached_entry.get("run_complete") is True and cached_run_key
                tool_name = _detect_logscan_tool_from_path(path, log_dir=kometa_log_dir)
                live_dir = _get_logscan_live_dir(tool_name, log_dir=kometa_log_dir if tool_name == "kometa" else None)
                archive_dir = _get_logscan_archive_dir(tool_name)

                content = _read_logscan_text(path, encoding="utf-8", errors="replace")
                if tool_name == "imagemaid":
                    result = _analyze_imagemaid_log_content(content, log_path=path)
                else:
                    result = analyzer.analyze_content(
                        content,
                        log_path=path,
                        include_people_scan=True,
                    )
                summary = result.get("summary") if isinstance(result, dict) else None
                if not summary:
                    skipped_invalid += 1
                    if path.parent.resolve() == live_dir.resolve() and path.name.lower() != "meta.log":
                        archived_path = _archive_rotated_log_and_update_cache(
                            path,
                            cache_logs,
                            archive_dir,
                            run_key=cached_run_key,
                            run_complete=False,
                        )
                        if archived_path:
                            cache_dirty = True
                    continue
                if not summary.get("started_at"):
                    first_log_timestamp = _extract_first_log_timestamp(content)
                    if first_log_timestamp:
                        summary["started_at"] = first_log_timestamp
                if not summary.get("run_complete"):
                    skipped_incomplete += 1
                    if len(sample_incomplete) < 5:
                        sample_incomplete.append(path.name)
                    incomplete_recommendations = result.get("recommendations") if isinstance(result, dict) else None
                    if not isinstance(incomplete_recommendations, list):
                        incomplete_recommendations = []
                    incomplete_cache_fields = {}
                    if tool_name == "kometa":
                        incomplete_cache_fields = _build_incomplete_resume_cache_fields(
                            path,
                            cache_entry={
                                "mtime": stats.st_mtime,
                                "size": stats.st_size,
                                "run_key": summary.get("run_key"),
                                "tool_name": tool_name,
                                "run_complete": False,
                                "summary": summary,
                                "recommendations": incomplete_recommendations,
                                "start_mode": summary.get("start_mode"),
                            },
                            config_name=summary.get("config_name"),
                        )
                    cache_logs[cache_key] = {
                        "mtime": stats.st_mtime,
                        "size": stats.st_size,
                        "content_md5": content_md5,
                        "run_key": summary.get("run_key"),
                        "tool_name": tool_name,
                        "run_complete": False,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "summary": {
                            "run_key": summary.get("run_key"),
                            "tool_name": tool_name,
                            "started_at": summary.get("started_at"),
                            "finished_at": summary.get("finished_at"),
                            "run_time_seconds": summary.get("run_time_seconds"),
                            "kometa_version": summary.get("kometa_version"),
                            "kometa_newest_version": summary.get("kometa_newest_version"),
                            "config_name": summary.get("config_name"),
                            "config_hash": summary.get("config_hash"),
                            "run_command": summary.get("run_command"),
                            "command_signature": summary.get("command_signature"),
                            "section_runtimes": summary.get("section_runtimes") if isinstance(summary.get("section_runtimes"), dict) else {},
                            "log_size": summary.get("log_size"),
                            "log_counts": summary.get("log_counts") if isinstance(summary.get("log_counts"), dict) else {},
                            "analysis_counts": summary.get("analysis_counts") if isinstance(summary.get("analysis_counts"), dict) else {},
                            "library_counts": summary.get("library_counts") if isinstance(summary.get("library_counts"), dict) else {},
                            "maintenance_summary": summary.get("maintenance_summary") if isinstance(summary.get("maintenance_summary"), dict) else {},
                            "quiet_period_summary": summary.get("quiet_period_summary") if isinstance(summary.get("quiet_period_summary"), dict) else {},
                            "progress_snapshot": summary.get("progress_snapshot") if isinstance(summary.get("progress_snapshot"), dict) else {},
                            "quickstart_run_marker": bool(summary.get("quickstart_run_marker")),
                            "start_mode": summary.get("start_mode"),
                            "config_line_count": summary.get("config_line_count"),
                            "cache_line_count": summary.get("cache_line_count"),
                            "created_at": summary.get("created_at"),
                        },
                        "start_mode": summary.get("start_mode"),
                        "recommendations": incomplete_recommendations,
                        **incomplete_cache_fields,
                    }
                    cache_dirty = True
                    if path.parent.resolve() == live_dir.resolve() and path.name.lower() != "meta.log":
                        archived_path = _archive_rotated_log_and_update_cache(
                            path,
                            cache_logs,
                            archive_dir,
                            run_key=summary.get("run_key"),
                            run_complete=False,
                        )
                        if archived_path:
                            cache_dirty = True
                    continue
                if skip_save_if_cached and cached_run_key == summary.get("run_key"):
                    duplicates += 1
                else:
                    if tool_name == "kometa":
                        summary["progress_snapshot"] = _build_completed_log_progress_snapshot(
                            summary=summary,
                            content=content,
                            analyzer=analyzer,
                        )
                    if database.save_log_run(summary, recommendations=result.get("recommendations")):
                        ingested += 1
                    else:
                        duplicates += 1
                cache_logs[cache_key] = {
                    "mtime": stats.st_mtime,
                    "size": stats.st_size,
                    "content_md5": content_md5,
                    "run_key": summary.get("run_key"),
                    "tool_name": tool_name,
                    "run_complete": True,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                cache_dirty = True
                is_live_source = path.parent.resolve() == live_dir.resolve()
                should_archive_live = (
                    is_live_source and not (tool_name == "kometa" and path.name.lower() == "meta.log") and not (tool_name == "imagemaid" and helpers.is_imagemaid_running())
                )
                if should_archive_live:
                    archived_path = _archive_log_file(path, archive_dir, log_dir=live_dir)
                    if archived_path:
                        try:
                            archived_stats = archived_path.stat()
                            archive_entry = {
                                "mtime": archived_stats.st_mtime,
                                "size": archived_stats.st_size,
                                "content_md5": content_md5,
                                "run_key": summary.get("run_key"),
                                "tool_name": tool_name,
                                "run_complete": True,
                                "updated_at": datetime.now(timezone.utc).isoformat(),
                            }
                            if _is_logscan_gzip_path(archived_path):
                                archive_entry["compressed_size"] = archived_stats.st_size
                                archive_entry["original_size"] = int(stats.st_size)
                            cache_logs[str(archived_path.resolve())] = archive_entry
                            cache_dirty = True
                        except Exception:
                            pass
            except Exception as exc:
                errors += 1
                if len(sample_errors) < 5:
                    sample_errors.append(f"{path.name}: {exc}")
            if update_state:
                _update_logscan_reingest_state(
                    scanned=idx,
                    ingested=ingested,
                    duplicates=duplicates,
                    skipped_incomplete=skipped_incomplete,
                    skipped_invalid=skipped_invalid,
                    errors=errors,
                    sample_incomplete=sample_incomplete,
                    sample_errors=sample_errors,
                )
            if idx % LOGSCAN_INGEST_CACHE_FLUSH_INTERVAL == 0:
                _flush_ingest_cache_progress(force=True)

        missing_people_export = _rebuild_logscan_missing_people_export(cache_logs, analyzer=analyzer)
        missing_export_errors = missing_people_export.get("sample_errors") if isinstance(missing_people_export, dict) else []
        if missing_export_errors:
            errors += len(missing_export_errors)
            sample_errors.extend(error for error in missing_export_errors if len(sample_errors) < 5)

        result = {
            "success": True,
            "scanned": len(log_files),
            "ingested": ingested,
            "duplicates": duplicates,
            "skipped_incomplete": skipped_incomplete,
            "skipped_invalid": skipped_invalid,
            "errors": errors,
            "missing_people_unique": missing_people_export.get("missing_people_unique", 0),
            "missing_people_logs": missing_people_export.get("missing_people_logs", 0),
            "missing_people_log_ready": missing_people_export.get("missing_people_log_ready", False),
            "missing_people_log_lines": missing_people_export.get("missing_people_log_lines", 0),
            "sample_incomplete": sample_incomplete,
            "sample_errors": sample_errors,
        }
        if update_state:
            _update_logscan_reingest_state(
                status="complete",
                finished_at=datetime.now(timezone.utc).isoformat(),
                current_file=None,
                **result,
            )
        _flush_ingest_cache_progress(force=True)
        return result
    finally:
        logscan_ingest_lock.release()


def _logscan_startup_migrations_enabled():
    raw = str(os.getenv(LOGSCAN_STARTUP_MIGRATIONS_ENV, "1") or "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _get_logscan_migration_level_done():
    raw = str(os.getenv(LOGSCAN_MIGRATION_LEVEL_DONE_ENV, "0") or "").strip()
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 0


def _set_logscan_migration_level_done(level):
    normalized = str(max(0, int(level)))
    helpers.update_env_variable(LOGSCAN_MIGRATION_LEVEL_DONE_ENV, normalized)
    os.environ[LOGSCAN_MIGRATION_LEVEL_DONE_ENV] = normalized


def _get_pending_logscan_startup_migration():
    enabled = _logscan_startup_migrations_enabled()
    completed_level = _get_logscan_migration_level_done()
    required_level = max(0, int(REQUIRED_LOGSCAN_MIGRATION_LEVEL or 0))
    state = {
        "enabled": enabled,
        "completed_level": completed_level,
        "required_level": required_level,
        "should_run": False,
        "reason": "up_to_date",
    }
    if not enabled:
        state["reason"] = "disabled"
        return state
    if required_level <= 0:
        state["reason"] = "not_configured"
        return state
    if completed_level >= required_level:
        state["reason"] = "up_to_date"
        return state
    log_dir = helpers.get_kometa_log_dir()
    if not log_dir.exists():
        state["reason"] = "waiting_for_logs"
        return state
    candidate_files = _get_logscan_log_files(log_dir=log_dir, include_archive=True)
    if not candidate_files:
        state["reason"] = "waiting_for_logs"
        return state
    state["should_run"] = True
    state["reason"] = "pending"
    state["candidate_files"] = len(candidate_files)
    return state


def _run_logscan_startup_migration(app_in, required_level, completed_level):
    helpers.ts_log(
        (
            f"Starting one-time Analytics migration level {required_level} "
            f"(completed level: {completed_level}). Quickstart will reset stored "
            "trend data and reingest Kometa logs in the background."
        ),
        level="INFO",
    )
    try:
        with app_in.app_context():
            result = _perform_logscan_reingest(
                reset=True,
                job_id=LOGSCAN_STARTUP_MIGRATION_JOB_ID,
                update_state=True,
            )
        if result.get("success"):
            _set_logscan_migration_level_done(required_level)
            helpers.ts_log(
                (f"Completed Analytics migration level {required_level}. " f"Persisted {LOGSCAN_MIGRATION_LEVEL_DONE_ENV}={required_level}."),
                level="INFO",
            )
        else:
            helpers.ts_log(
                (f"Analytics migration level {required_level} did not complete: " f"{result.get('error', 'Unknown error')}."),
                level="WARNING",
            )
        return result
    except Exception as exc:
        _update_logscan_reingest_state(
            status="error",
            error=f"Startup Analytics migration failed: {exc}",
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        helpers.ts_log(f"Startup Analytics migration failed: {exc}", level="ERROR")
        return {"success": False, "error": str(exc)}


def _start_pending_logscan_startup_migration(app_in):
    state = _get_pending_logscan_startup_migration()
    if not state.get("should_run"):
        reason = state.get("reason")
        required_level = state.get("required_level", 0)
        completed_level = state.get("completed_level", 0)
        if reason == "disabled":
            helpers.ts_log(
                (f"Skipping startup Analytics migration because " f"{LOGSCAN_STARTUP_MIGRATIONS_ENV}=0."),
                level="INFO",
            )
        elif reason == "waiting_for_logs":
            helpers.ts_log(
                (f"Deferring Analytics migration level {required_level} until Kometa " "log files exist. This is expected on a first-time Quickstart setup."),
                level="INFO",
            )
        elif required_level > 0 and completed_level >= required_level:
            helpers.ts_log(f"Analytics migration level {required_level} already applied.", level="DEBUG")
        return state

    started_at = datetime.now(timezone.utc).isoformat()
    _update_logscan_reingest_state(
        status="running",
        job_id=LOGSCAN_STARTUP_MIGRATION_JOB_ID,
        trigger="startup_migration",
        migration_level=state["required_level"],
        started_at=started_at,
        finished_at=None,
        total=0,
        scanned=0,
        ingested=0,
        duplicates=0,
        skipped_incomplete=0,
        skipped_invalid=0,
        errors=0,
        current_file=None,
        missing_people_unique=0,
        missing_people_logs=0,
        missing_people_log_ready=False,
        missing_people_log_lines=0,
        sample_incomplete=[],
        sample_errors=[],
    )
    thread = threading.Thread(
        target=_run_logscan_startup_migration,
        args=(app_in, state["required_level"], state["completed_level"]),
        daemon=True,
        name="logscan-startup-migration",
    )
    thread.start()
    state["started"] = True
    state["job_id"] = LOGSCAN_STARTUP_MIGRATION_JOB_ID
    return state


def _run_logscan_reingest_job(job_id, reset):
    try:
        with app.app_context():
            _perform_logscan_reingest(reset=reset, job_id=job_id, update_state=True)
    except Exception as exc:
        _update_logscan_reingest_state(
            status="error",
            error=str(exc),
            finished_at=datetime.now(timezone.utc).isoformat(),
            current_file=None,
        )


@app.route("/logscan/trends/reingest/status", methods=["GET"])
def logscan_trends_reingest_status():
    job_id = request.args.get("job")
    snapshot = _logscan_reingest_snapshot()
    if not snapshot or snapshot.get("status") == "idle":
        return jsonify({"status": "idle"})
    if job_id and snapshot.get("job_id") != job_id:
        return jsonify({"status": "idle"}), 404
    return jsonify(snapshot)


@app.route("/background-jobs/active", methods=["GET"])
def background_jobs_active():
    job_type = str(request.args.get("job_type", "") or request.args.get("type", "")).strip()
    upload_job = portal_uploader.active_background_job() if not job_type or job_type == "logscan_upload" else None
    if job_type:
        active = upload_job if job_type == "logscan_upload" else _get_active_background_job(job_type)
        return jsonify(success=True, active=bool(active), job=active)
    jobs = sorted(
        _get_active_background_jobs() + ([upload_job] if upload_job else []),
        key=lambda job: str(job.get("started_at") or ""),
        reverse=True,
    )
    return jsonify(success=True, jobs=jobs)


@app.route("/background-jobs/<job_id>", methods=["GET"])
def background_job_status(job_id):
    job = portal_uploader.active_background_job() if job_id == "logscan-web-upload" else _get_background_job(job_id)
    if not job:
        return jsonify(success=False, error="Unknown job_id."), 404
    since = request.args.get("since", "0").strip()
    try:
        start_idx = max(int(since or "0"), 0)
    except ValueError:
        start_idx = 0
    logs = list(job.get("logs") or [])
    return jsonify(
        success=True,
        job=job,
        lines=logs[start_idx:],
        next_index=len(logs),
        done=job.get("status") in {"complete", "error"},
        update_success=bool(job.get("success")),
    )


@app.route("/logscan/trends/reingest", methods=["POST"])
def logscan_trends_reingest():
    data = request.get_json(silent=True) or {}
    reset = data.get("reset") is True
    background = data.get("background") is True
    if logscan_ingest_lock.locked():
        snapshot = _logscan_reingest_snapshot()
        return (
            jsonify(
                {
                    "error": "Reingest already running.",
                    "job_id": snapshot.get("job_id"),
                    "status": snapshot.get("status") or "running",
                    "trigger": snapshot.get("trigger"),
                    "migration_level": snapshot.get("migration_level"),
                }
            ),
            409,
        )
    if background:
        snapshot = _logscan_reingest_snapshot()
        if snapshot.get("status") == "running":
            return (
                jsonify(
                    {
                        "error": "Reingest already running.",
                        "job_id": snapshot.get("job_id"),
                        "status": snapshot.get("status"),
                        "trigger": snapshot.get("trigger"),
                        "migration_level": snapshot.get("migration_level"),
                    }
                ),
                409,
            )
        job_id = secrets.token_urlsafe(8)
        _update_logscan_reingest_state(
            status="running",
            job_id=job_id,
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=None,
            total=0,
            scanned=0,
            ingested=0,
            duplicates=0,
            skipped_incomplete=0,
            skipped_invalid=0,
            errors=0,
            current_file=None,
            missing_people_unique=0,
            missing_people_logs=0,
            missing_people_log_ready=False,
            missing_people_log_lines=0,
            sample_incomplete=[],
            sample_errors=[],
        )
        thread = threading.Thread(target=_run_logscan_reingest_job, args=(job_id, reset), daemon=True)
        thread.start()
        return jsonify({"success": True, "job_id": job_id, "status": "running"})

    result = _perform_logscan_reingest(reset=reset, job_id=None, update_state=True)
    status_code = 200 if result.get("success") else 400
    return jsonify(result), status_code


@app.route("/logscan-trends", methods=["GET"])
def logscan_trends_page():
    persistence.ensure_session_config_name()
    if "shutdown_nonce" not in session:
        session["shutdown_nonce"] = secrets.token_urlsafe(16)
    if "restart_nonce" not in session:
        session["restart_nonce"] = secrets.token_urlsafe(16)

    page_info = {
        "title": "Analytics",
        "template_name": "905-analytics",
        "template_uses_module": "905-analytics" in MODULE_PAGE_SCRIPTS,
        "config_name": session.get("config_name"),
        "running_port": running_port,
        "qs_debug": app.config["QS_DEBUG"],
        "qs_theme": app.config.get("QS_THEME", "kometa"),
        "qs_optimize_defaults": app.config.get("QS_OPTIMIZE_DEFAULTS", True),
        "qs_config_history": app.config.get("QS_CONFIG_HISTORY", 0),
        "qs_kometa_log_keep": app.config.get("QS_KOMETA_LOG_KEEP", 0),
        "qs_imagemaid_log_keep": app.config.get("QS_IMAGEMAID_LOG_KEEP", 0),
        "qs_logscan_auto_upload_kometa": app.config.get("QS_LOGSCAN_AUTO_UPLOAD_KOMETA", False),
        "qs_logscan_auto_upload_imagemaid": app.config.get("QS_LOGSCAN_AUTO_UPLOAD_IMAGEMAID", False),
        "qs_session_lifetime_days": app.config.get("QS_SESSION_LIFETIME_DAYS", 30),
        "qs_flask_session_dir": app.config.get("QS_FLASK_SESSION_DIR", ""),
        "shutdown_nonce": session["shutdown_nonce"],
        "restart_nonce": session["restart_nonce"],
        "hide_step_nav": False,
    }

    template_list = helpers.get_menu_list()
    step_templates = helpers.get_template_list()
    _, num, _ = helpers.get_bits(page_info["template_name"])
    item = step_templates.get(num)
    if item:
        page_info["next_page"] = item["next"]
        page_info["prev_page"] = item["prev"]
        if page_info["next_page"]:
            next_num = page_info["next_page"].split("-")[0]
            page_info["next_page_name"] = step_templates.get(next_num, {}).get("name", "Next")
        else:
            page_info["next_page_name"] = "Next"

        if page_info["prev_page"]:
            prev_num = page_info["prev_page"].split("-")[0]
            page_info["prev_page_name"] = step_templates.get(prev_num, {}).get("name", "Previous")
        else:
            page_info["prev_page_name"] = "Previous"

    progress_excludes = {"sponsor", "analytics"}
    progress_keys = [key for key in step_templates if step_templates[key].get("raw_name") not in progress_excludes]
    total_steps = len(progress_keys)
    if num in progress_keys and total_steps:
        progress_index = progress_keys.index(num)
    else:
        progress_index = max(total_steps - 1, 0)
    page_info["progress"] = round(((progress_index + 1) / total_steps) * 100) if total_steps else 0
    available_configs = database.get_unique_config_names() or []
    page_info.update(_build_kometa_install_context(page_info.get("config_name")))
    workspace_status = _build_workspace_status_context(page_info.get("config_name"), template_list, available_configs=available_configs)
    return render_template(
        "905-analytics.html",
        page_info=page_info,
        template_list=template_list,
        available_configs=available_configs,
        jump_to_validations=workspace_status.get("jump_to_validations", {}),
        step_statuses=workspace_status.get("step_statuses", {}),
        section_statuses=workspace_status.get("section_statuses", {}),
        required_keys=workspace_status.get("required_keys", []),
        optional_keys=workspace_status.get("optional_keys", []),
        review_keys=workspace_status.get("review_keys", []),
        tautulli_requirement_reasons=workspace_status.get("tautulli_requirement_reasons", []),
        tracearr_requirement_reasons=workspace_status.get("tracearr_requirement_reasons", []),
        omdb_requirement_reasons=workspace_status.get("omdb_requirement_reasons", []),
        mdblist_requirement_reasons=workspace_status.get("mdblist_requirement_reasons", []),
        floppy_requirement_reasons=workspace_status.get("floppy_requirement_reasons", []),
        anidb_requirement_reasons=workspace_status.get("anidb_requirement_reasons", []),
        radarr_requirement_reasons=workspace_status.get("radarr_requirement_reasons", []),
        sonarr_requirement_reasons=workspace_status.get("sonarr_requirement_reasons", []),
        mal_requirement_reasons=workspace_status.get("mal_requirement_reasons", []),
        workspace_readiness=workspace_status.get("readiness", {}),
    )


@app.route("/logscan/trends/preferences", methods=["GET"])
def logscan_trends_preferences():
    config_name = request.args.get("config_name", "").strip() or "all"
    preferences = database.get_analytics_preferences(config_name)
    return jsonify({"success": True, "config_name": config_name, "preferences": preferences})


@app.route("/logscan/trends/preferences", methods=["POST"])
def logscan_trends_preferences_update():
    payload = request.get_json(silent=True) or {}
    config_name = str(payload.get("config_name", "")).strip() or "all"
    preferences = payload.get("preferences")
    saved = database.save_analytics_preferences(config_name, preferences)
    result = database.get_analytics_preferences(config_name)
    status_code = 200 if saved else 400
    return jsonify({"success": saved, "config_name": config_name, "preferences": result}), status_code


@app.route("/logscan/trends/people-missing", methods=["GET"])
def logscan_trends_people_missing():
    missing_log = _get_logscan_cache_dir() / "meta_people_missing.log"
    if not missing_log.exists():
        return jsonify({"error": "Missing people log not found."}), 404
    return send_file(
        missing_log,
        mimetype="text/plain",
        as_attachment=True,
        download_name="meta_people_missing.log",
    )


@app.route("/logscan/trends/people-missing/status", methods=["GET"])
def logscan_trends_people_missing_status():
    cache_dir = _get_logscan_cache_dir()
    missing_log = cache_dir / "meta_people_missing.log"
    if not missing_log.exists():
        return jsonify({"exists": False, "missing_people_unique": 0})
    meta_path = cache_dir / "meta_people_missing.json"
    meta = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8")) or {}
        except Exception:
            meta = {}
    return jsonify(
        {
            "exists": True,
            "missing_people_unique": meta.get("missing_people_unique"),
            "missing_people_logs": meta.get("missing_people_logs"),
            "missing_people_log_lines": meta.get("missing_people_log_lines"),
            "updated_at": meta.get("updated_at"),
        }
    )


@app.route("/support-info")
def support_info():
    def format_mb(value):
        return int(value / (1024 * 1024))

    def normalize_config_name(name):
        cleaned = (name or "").strip().lower().replace(" ", "_")
        return cleaned or "default"

    config_name = session.get("config_name") or "default"
    normalized_name = normalize_config_name(config_name)
    config_path = Path(helpers.CONFIG_DIR) / f"{normalized_name}_config.yml"

    if config_path.exists():
        created_ts = datetime.fromtimestamp(config_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        created_line = f"# {config_name} config created by Quickstart on {created_ts}"
    else:
        created_line = f"# {config_name} config created by Quickstart on Unavailable"

    version_info = app.config.get("VERSION_CHECK") or helpers.check_for_update()
    quickstart_version = version_info.get("local_version", "unknown")
    quickstart_branch = version_info.get("branch", "unknown")
    quickstart_environment = version_info.get("running_on", "unknown")

    system_name = platform.system() or "Unknown OS"
    system_release = platform.release() or ""
    cpu_name = platform.processor() or platform.uname().processor or "Unknown CPU"
    cpu_cores = psutil.cpu_count(logical=True) or 0
    vm = psutil.virtual_memory()
    mem_total = format_mb(vm.total)
    mem_available = format_mb(vm.available)
    mem_used = format_mb(vm.total - vm.available)
    mem_percent = int(vm.percent)
    is_docker = bool(app.config.get("QUICKSTART_DOCKER")) or "Docker" in str(quickstart_environment)
    python_version = platform.python_version() or sys.version.split()[0]
    git_version = "Unavailable"
    git_path = shutil.which("git")
    if git_path:
        try:
            git_result = subprocess.run(
                [git_path, "--version"],
                capture_output=True,
                text=True,
                check=False,
            )
            git_output = (git_result.stdout or git_result.stderr or "").strip()
            if git_output:
                git_version = git_output
        except Exception:
            git_version = "Unavailable"

    ua = request.user_agent
    browser_name = ua.browser or ""
    browser_version = ua.version or ""
    browser_platform = ua.platform or ""
    browser_line = browser_name
    if browser_name:
        if browser_version:
            browser_line = f"{browser_line} {browser_version}"
        if browser_platform:
            browser_line = f"{browser_line} ({browser_platform})"
    else:
        browser_line = request.headers.get("User-Agent", "") or session.get("qs_user_agent_raw") or session.get("qs_user_agent") or "Unknown"

    plex_summary = helpers.get_plex_summary()
    if not plex_summary or plex_summary.lower().startswith("plex summary unavailable"):
        plex_summary = "Plex info unavailable."

    library_settings = (persistence.retrieve_settings("025-libraries") or {}).get("libraries", {})
    lib_name_map = persistence.get_library_names("010-plex") or {}

    selected_library_id_map = {}
    movie_libraries = []
    show_libraries = []
    for key, value in library_settings.items():
        if not isinstance(key, str) or not key.endswith("-library"):
            continue
        if value in [None, "", False]:
            continue
        lib_id = None
        if key.startswith("mov-library_"):
            lib_id = key[len("mov-library_") : -len("-library")]
            movie_libraries.append(str(lib_id))
        elif key.startswith("sho-library_"):
            lib_id = key[len("sho-library_") : -len("-library")]
            show_libraries.append(str(lib_id))
        if not lib_id:
            continue
        selected_library_id_map[str(lib_id)] = lib_name_map.get(str(lib_id), str(lib_id))

    library_names = dict(sorted(selected_library_id_map.items(), key=lambda item: str(item[1]).casefold()))
    if library_names:
        library_details = helpers.get_library_summaries(library_names)
        if library_details.lower().startswith("plex library summary unavailable"):
            helpers.ts_log(
                f"Support-info library summary unavailable for config '{config_name}' " f"with libraries {list(library_names.keys())}: {library_details}",
                level="WARNING",
            )
            library_details = "Library details unavailable."
    else:
        library_details = "No libraries configured."

    lines = []
    lines.append(f"#==================== {config_name} ====================#")
    lines.append(created_line)
    lines.append("# System Information")
    lines.append(f"# OS: {system_name} {system_release}".strip())
    lines.append(f"# Docker: {is_docker}")
    lines.append(f"# CPU: {cpu_name} ({cpu_cores} cores)")
    lines.append(f"# Memory: {mem_used} MB / {mem_total} MB ({mem_percent}%) | {mem_available} MB Free")
    lines.append(f"# Python: {python_version}")
    lines.append(f"# Git: {git_version}")
    lines.append(f"# Browser: {browser_line}")
    lines.append("# Viewers: enhanced line numbers and section jump controls enabled")
    lines.extend(helpers.get_quickstart_settings_summary())
    lines.extend([f"# {line}" for line in plex_summary.splitlines()])
    lines.append(f"# Quickstart: {quickstart_version} | Branch: {quickstart_branch} | Environment: {quickstart_environment}")
    lines.extend(integrity_comments(current_integrity()).splitlines())
    lines.append("###")
    lines.append(f"# Libraries configured with Quickstart: {len(movie_libraries)} movie, {len(show_libraries)} show")
    if library_details:
        for line in library_details.splitlines():
            if line.strip():
                lines.append(f"# {line}")
            else:
                lines.append("#")
    lines.append("###")

    if request.args.get("include_logs") == "1":
        log_path = Path(helpers.LOG_FILE).resolve()
        log_lines = []

        if log_path.exists():
            try:
                with log_path.open("r", encoding="utf-8", errors="replace") as f:
                    tail = deque(f, maxlen=200)
                for line in tail:
                    log_lines.append(helpers.redact_string(line.rstrip("\n")))
                if not log_lines:
                    log_lines.append("Quickstart log is empty.")
            except Exception:
                log_lines.append("Quickstart log unavailable.")
        else:
            log_lines.append("Quickstart log unavailable.")

        lines.append("# Quickstart log tail (last 200 lines)")
        lines.append("")
        lines.extend(log_lines)

    text = "\n".join(lines)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return jsonify({"text": text, "generated_at": generated_at})


@app.route("/update-quickstart-settings", methods=["POST"])
def update_quickstart_settings():
    data = request.get_json(silent=True) or {}
    errors = []
    restart_required = False
    changes_applied = False
    theme_changed = False

    allowed_themes = {
        "kometa",
        "dark",
        "plex",
        "jellyfin",
        "emby",
        "seerr",
        "mind",
        "power",
        "reality",
        "soul",
        "space",
        "time",
    }

    new_port = None
    if "port" in data:
        try:
            new_port = int(str(data.get("port", "")).strip())
        except (TypeError, ValueError):
            new_port = None
        if not new_port or new_port < 1 or new_port > 65535:
            errors.append("Port must be a number between 1 and 65535.")

    debug_raw = data.get("debug")
    debug_value = None
    if debug_raw is not None:
        debug_value = helpers.booler(str(debug_raw))

    auto_open_value = data.get("auto_open")
    if "auto_open" in data and not isinstance(auto_open_value, bool):
        errors.append("Open browser on startup must be enabled or disabled.")

    optimize_raw = data.get("optimize_defaults")
    optimize_value = None
    if optimize_raw is not None:
        optimize_value = helpers.booler(str(optimize_raw))

    auto_upload_values = {}
    for tool in AUTO_UPLOAD_KEYS:
        field = f"logscan_auto_upload_{tool}"
        if field in data:
            if not isinstance(data[field], bool):
                errors.append(f"{tool.title()} automatic log upload must be enabled or disabled.")
            else:
                auto_upload_values[tool] = data[field]

    history_raw = data.get("config_history")
    history_value = None
    if history_raw is not None:
        try:
            history_value = int(str(history_raw).strip())
        except (TypeError, ValueError):
            errors.append("Config history must be a non-negative number.")
            history_value = None
        if history_value is not None and history_value < 0:
            errors.append("Config history must be a non-negative number.")

    log_keep_raw = data.get("kometa_log_keep")
    log_keep_value = None
    if log_keep_raw is not None:
        try:
            log_keep_value = int(str(log_keep_raw).strip())
        except (TypeError, ValueError):
            errors.append("Kometa log retention must be a non-negative number.")
            log_keep_value = None
        if log_keep_value is not None and log_keep_value < 0:
            errors.append("Kometa log retention must be a non-negative number.")

    imagemaid_log_keep_raw = data.get("imagemaid_log_keep")
    imagemaid_log_keep_value = None
    if imagemaid_log_keep_raw is not None:
        try:
            imagemaid_log_keep_value = int(str(imagemaid_log_keep_raw).strip())
        except (TypeError, ValueError):
            errors.append("ImageMaid log retention must be a non-negative number.")
            imagemaid_log_keep_value = None
        if imagemaid_log_keep_value is not None and imagemaid_log_keep_value < 0:
            errors.append("ImageMaid log retention must be a non-negative number.")

    session_lifetime_raw = data.get("session_lifetime_days")
    session_lifetime_value = None
    if session_lifetime_raw is not None:
        try:
            session_lifetime_value = int(str(session_lifetime_raw).strip())
        except (TypeError, ValueError):
            errors.append("Session lifetime must be a positive number of days.")
            session_lifetime_value = None
        if session_lifetime_value is not None and session_lifetime_value < 1:
            errors.append("Session lifetime must be at least 1 day.")

    session_dir_raw = data.get("session_dir")
    session_dir_value = None
    if session_dir_raw is not None:
        session_dir_value = str(session_dir_raw).strip()

    regenerate_secret = data.get("regenerate_secret") is True

    theme_raw = data.get("theme")
    theme_value = None
    if theme_raw is not None:
        theme_value = str(theme_raw).strip().lower()
        if not theme_value:
            theme_value = "kometa"
        if theme_value not in allowed_themes:
            errors.append("Theme must be one of: " + ", ".join(sorted(allowed_themes)) + ".")

    if errors:
        return jsonify(success=False, message=" ".join(errors)), 400

    if new_port and new_port != running_port:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if sock.connect_ex(("localhost", new_port)) == 0:
                return jsonify(success=False, message=f"Port {new_port} is already in use."), 409
        finally:
            sock.close()

        helpers.update_env_variable("QS_PORT", str(new_port))
        app.config["QS_PORT"] = new_port
        restart_required = True
        changes_applied = True

    if debug_value is not None and debug_value != app.config["QS_DEBUG"]:
        helpers.update_env_variable("QS_DEBUG", "1" if debug_value else "0")
        app.config["QS_DEBUG"] = debug_value
        changes_applied = True

    if auto_open_value is not None and auto_open_value != app.config.get("QS_AUTO_OPEN", True):
        helpers.update_env_variable("QS_AUTO_OPEN", "1" if auto_open_value else "0")
        app.config["QS_AUTO_OPEN"] = auto_open_value
        changes_applied = True

    if theme_value and theme_value != app.config.get("QS_THEME", "kometa"):
        helpers.update_env_variable("QS_THEME", theme_value)
        app.config["QS_THEME"] = theme_value
        changes_applied = True
        theme_changed = True

    if optimize_value is not None and optimize_value != app.config.get("QS_OPTIMIZE_DEFAULTS", True):
        helpers.update_env_variable("QS_OPTIMIZE_DEFAULTS", "1" if optimize_value else "0")
        app.config["QS_OPTIMIZE_DEFAULTS"] = optimize_value
        changes_applied = True

    for tool, enabled in auto_upload_values.items():
        if update_auto_upload_setting(tool, enabled):
            changes_applied = True

    if history_value is not None and history_value != app.config.get("QS_CONFIG_HISTORY", 0):
        helpers.update_env_variable("QS_CONFIG_HISTORY", str(history_value))
        app.config["QS_CONFIG_HISTORY"] = history_value
        changes_applied = True

    if log_keep_value is not None and log_keep_value != app.config.get("QS_KOMETA_LOG_KEEP", 0):
        helpers.update_env_variable("QS_KOMETA_LOG_KEEP", str(log_keep_value))
        app.config["QS_KOMETA_LOG_KEEP"] = log_keep_value
        changes_applied = True

    if imagemaid_log_keep_value is not None and imagemaid_log_keep_value != app.config.get("QS_IMAGEMAID_LOG_KEEP", 0):
        helpers.update_env_variable("QS_IMAGEMAID_LOG_KEEP", str(imagemaid_log_keep_value))
        app.config["QS_IMAGEMAID_LOG_KEEP"] = imagemaid_log_keep_value
        changes_applied = True

    if session_lifetime_value is not None and session_lifetime_value != app.config.get("QS_SESSION_LIFETIME_DAYS", 30):
        helpers.update_env_variable("QS_SESSION_LIFETIME_DAYS", str(session_lifetime_value))
        app.config["QS_SESSION_LIFETIME_DAYS"] = session_lifetime_value
        app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=session_lifetime_value)
        cache_dir = app.config.get("QS_FLASK_SESSION_DIR", flask_cache_dir)
        app.config["SESSION_CACHELIB"] = FileSystemCache(
            cache_dir=cache_dir,
            threshold=500,
            default_timeout=int(timedelta(days=session_lifetime_value).total_seconds()),
        )
        changes_applied = True

    if session_dir_value is not None:
        default_session_dir = os.path.abspath(os.path.expanduser(os.path.join(helpers.CONFIG_DIR, "flask_session")))
        desired_session_dir = os.path.abspath(os.path.expanduser(session_dir_value or default_session_dir))
        current_session_dir = app.config.get("QS_FLASK_SESSION_DIR", default_session_dir)
        if desired_session_dir != current_session_dir:
            try:
                os.makedirs(desired_session_dir, exist_ok=True)
            except Exception:
                return jsonify(success=False, message="Failed to create the session storage directory."), 500
            helpers.update_env_variable("QS_FLASK_SESSION_DIR", desired_session_dir)
            app.config["QS_FLASK_SESSION_DIR"] = desired_session_dir
            app.config["SESSION_CACHELIB"] = FileSystemCache(
                cache_dir=desired_session_dir,
                threshold=500,
                default_timeout=int(timedelta(days=app.config.get("QS_SESSION_LIFETIME_DAYS", 30)).total_seconds()),
            )
            changes_applied = True

    if regenerate_secret:
        new_secret = secrets.token_hex(32)
        helpers.update_env_variable("QS_SECRET_KEY", new_secret)
        app.config["SECRET_KEY"] = new_secret
        app.secret_key = new_secret
        try:
            with open(os.path.join(helpers.CONFIG_DIR, ".secret_key"), "w", encoding="utf-8") as handle:
                handle.write(new_secret)
        except Exception:
            pass
        changes_applied = True

    if not changes_applied:
        return jsonify(
            success=True,
            message="No changes applied.",
            restart=False,
            auto_open=app.config.get("QS_AUTO_OPEN", True),
            theme=app.config.get("QS_THEME", "kometa"),
            optimize_defaults=app.config.get("QS_OPTIMIZE_DEFAULTS", True),
            config_history=app.config.get("QS_CONFIG_HISTORY", 0),
            kometa_log_keep=app.config.get("QS_KOMETA_LOG_KEEP", 0),
            imagemaid_log_keep=app.config.get("QS_IMAGEMAID_LOG_KEEP", 0),
            logscan_auto_upload_kometa=app.config.get("QS_LOGSCAN_AUTO_UPLOAD_KOMETA", False),
            logscan_auto_upload_imagemaid=app.config.get("QS_LOGSCAN_AUTO_UPLOAD_IMAGEMAID", False),
            session_lifetime_days=app.config.get("QS_SESSION_LIFETIME_DAYS", 30),
            session_dir=app.config.get("QS_FLASK_SESSION_DIR", ""),
        )

    if restart_required:
        return jsonify(
            success=True,
            message="Settings updated. Restarting Quickstart...",
            restart=True,
            auto_open=app.config.get("QS_AUTO_OPEN", True),
            new_port=new_port or running_port,
            theme=app.config.get("QS_THEME", "kometa"),
            theme_changed=theme_changed,
            optimize_defaults=app.config.get("QS_OPTIMIZE_DEFAULTS", True),
            config_history=app.config.get("QS_CONFIG_HISTORY", 0),
            kometa_log_keep=app.config.get("QS_KOMETA_LOG_KEEP", 0),
            imagemaid_log_keep=app.config.get("QS_IMAGEMAID_LOG_KEEP", 0),
            logscan_auto_upload_kometa=app.config.get("QS_LOGSCAN_AUTO_UPLOAD_KOMETA", False),
            logscan_auto_upload_imagemaid=app.config.get("QS_LOGSCAN_AUTO_UPLOAD_IMAGEMAID", False),
            session_lifetime_days=app.config.get("QS_SESSION_LIFETIME_DAYS", 30),
            session_dir=app.config.get("QS_FLASK_SESSION_DIR", ""),
        )

    return jsonify(
        success=True,
        message="Settings updated.",
        restart=False,
        auto_open=app.config.get("QS_AUTO_OPEN", True),
        theme=app.config.get("QS_THEME", "kometa"),
        theme_changed=theme_changed,
        optimize_defaults=app.config.get("QS_OPTIMIZE_DEFAULTS", True),
        config_history=app.config.get("QS_CONFIG_HISTORY", 0),
        kometa_log_keep=app.config.get("QS_KOMETA_LOG_KEEP", 0),
        imagemaid_log_keep=app.config.get("QS_IMAGEMAID_LOG_KEEP", 0),
        logscan_auto_upload_kometa=app.config.get("QS_LOGSCAN_AUTO_UPLOAD_KOMETA", False),
        logscan_auto_upload_imagemaid=app.config.get("QS_LOGSCAN_AUTO_UPLOAD_IMAGEMAID", False),
        session_lifetime_days=app.config.get("QS_SESSION_LIFETIME_DAYS", 30),
        session_dir=app.config.get("QS_FLASK_SESSION_DIR", ""),
    )


@app.route("/header-style-preview", methods=["GET"])
def header_style_preview():
    font = str(request.args.get("font", "") or "").strip()
    available_fonts = helpers.get_pyfiglet_fonts()
    if not font:
        font = "single line"
    if font == "single_line":
        font = "single line"
    if font not in available_fonts:
        return jsonify(success=False, message="Unknown header style."), 404

    preview = _render_header_style_preview(font)

    return jsonify(success=True, font=font, preview=preview)


@app.route("/header-style-previews", methods=["POST"])
def header_style_previews():
    data = request.get_json(silent=True) or {}
    fonts = data.get("fonts") or []
    if not isinstance(fonts, list):
        return jsonify(success=False, message="Fonts must be a list."), 400

    available = set(helpers.get_pyfiglet_fonts())
    previews = []
    for font in fonts:
        font_name = str(font or "").strip()
        if not font_name or font_name not in available:
            continue
        previews.append({"font": font_name, "preview": _render_header_style_preview(font_name)})

    return jsonify(success=True, previews=previews)


@app.route("/validate_metadata_file", methods=["POST"])
def validate_metadata_file():
    data = request.get_json(silent=True) or {}
    return _validate_and_organize_library_file_request(
        "metadata_files",
        data,
        "metadata_file_type",
        "metadata_file_location",
    )


@app.route("/validate_collection_file", methods=["POST"])
def validate_collection_file():
    data = request.get_json(silent=True) or {}
    return _validate_and_organize_library_file_request(
        "collection_files",
        data,
        "collection_file_type",
        "collection_file_location",
    )


@app.route("/validate_overlay_file", methods=["POST"])
def validate_overlay_file():
    data = request.get_json(silent=True) or {}
    return _validate_and_organize_library_file_request(
        "overlay_files",
        data,
        "overlay_file_type",
        "overlay_file_location",
    )


@app.route("/validate_playlist_file", methods=["POST"])
def validate_playlist_file():
    data = request.get_json(silent=True) or {}
    valid, message, details = validations._normalize_metadata_validation_result(validations.validate_playlist_file_payload(data))
    if not valid:
        payload = {"valid": False, "error": message}
        if details.get("message") or isinstance(details.get("files"), list):
            payload["error_details"] = {
                "text": details.get("message") or message,
                "files": details.get("files") if isinstance(details.get("files"), list) else [],
            }
        if isinstance(details.get("files"), list):
            payload["files"] = details["files"]
        return jsonify(payload), 400

    payload = {"valid": True}
    if details.get("message"):
        payload["message"] = details["message"]
    if "validated_files" in details:
        payload["validated_files"] = details["validated_files"]
    if isinstance(details.get("files"), list):
        payload["files"] = details["files"]

    config_name = _resolve_request_config_name(data if isinstance(data, dict) else {})
    entry_type = str((data or {}).get("playlist_file_type") or "").strip().lower()
    entry_location = str((data or {}).get("playlist_file_location") or "").strip()
    if entry_type in LOCAL_LIBRARY_FILE_TYPES and entry_location and config_name:
        normalized_entry, changed, normalize_error = _normalize_library_external_entry(
            "playlist_files",
            {"type": entry_type, "location": entry_location},
            config_name,
            "shared_playlist_files",
            validate_local=False,
            require_managed_context=True,
        )
        if normalize_error:
            return jsonify({"valid": False, "error": normalize_error}), 400
        payload["normalized_location"] = normalized_entry["location"]
        payload["organized"] = bool(changed)
        if changed:
            payload["message"] = payload.get("message") or "Source validated and organized into Quickstart playlist_files."

    return jsonify(payload)


@app.route("/restart", methods=["POST"])
def restart_quickstart():
    data = request.get_json(silent=True) or {}
    nonce = data.get("nonce")
    session_nonce = session.get("restart_nonce")

    if not nonce or nonce != session_nonce:
        return jsonify(success=False, message="Restart not authorized."), 403

    session.pop("restart_nonce", None)
    reason = data.get("reason")
    if reason == "update":
        helpers.set_restart_notice(
            "update",
            "Update complete. Quickstart restarted.",
        )

    def restart():
        # Give time for the response to complete before restarting
        time.sleep(1)
        python = sys.executable
        os.execv(python, [python] + sys.argv)

    threading.Thread(target=restart).start()
    return jsonify(success=True, message="Quickstart is restarting...")


server_thread = None
update_thread = None
if __name__ == "__main__":

    def start_flask_app():
        serve(app, host="0.0.0.0", port=port, max_request_body_size=16 * 1024 * 1024)

    def start_update_thread(app_in):
        with app_in.app_context():
            while True:
                app_in.config["VERSION_CHECK"] = helpers.check_for_update()
                helpers.ts_log("Checked for updates.", level="INFO")
                time.sleep(86400)

    update_thread = threading.Thread(target=start_update_thread, args=(app,), daemon=True)
    update_thread.start()

    maintenance_thread = threading.Thread(target=_maintenance_guard_loop, args=(app,), daemon=True)
    maintenance_thread.start()

    _start_pending_logscan_startup_migration(app)

    def get_lan_ip():
        try:
            # Connect to a dummy address to get the local IP used
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "localhost"

    try:
        from PyQt5.QtGui import QIcon
        from PyQt5.QtWidgets import (
            QApplication,
            QSystemTrayIcon,
            QMenu,
            QAction,
            QInputDialog,
            QMessageBox,
            QWidget,
        )
        from PyQt5.QtCore import Qt, QTimer

        if app.config["QUICKSTART_DOCKER"]:
            has_tray = False
        elif sys.platform.startswith("linux"):
            has_tray = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
        elif sys.platform == "darwin" or sys.platform.startswith("win"):
            has_tray = True
        else:
            has_tray = False
    except (ModuleNotFoundError, ImportError):
        has_tray = False

    def handle_sigint(signum, frame):
        if app.config["QUICKSTART_DOCKER"]:
            signal.default_int_handler(signum, frame)
            return
        helpers.ts_log("\nShutting down Quickstart...", level="INFO")
        _stop_launched_processes()
        shutdown_event.set()
        if has_tray:
            qt_app = QApplication.instance()
            if qt_app:
                qt_app.quit()
            return
        raise KeyboardInterrupt

    if not app.config["QUICKSTART_DOCKER"]:
        signal.signal(signal.SIGINT, handle_sigint)

    if not has_tray:
        # Headless mode: skip system tray
        helpers.ts_log("Running in headless mode — no system tray will be shown...", level="INFO")
        if app.config["QUICKSTART_DOCKER"]:
            helpers.ts_log("Quickstart is Running inside Docker.", level="INFO")
            helpers.ts_log(f"Access it at http://<your-server-ip>:{running_port}", level="INFO")
            helpers.ts_log("Note: This IP is the HOST machine IP, not the container IP.", level="INFO")
        else:
            ip_address = get_lan_ip()
            helpers.ts_log("Quickstart is Running", level="INFO")
            helpers.ts_log(f"Access it at http://{ip_address}:{running_port}", level="INFO")

        helpers.ts_log(
            f"Port and Debug Settings can be amended via the Settings cog in the UI or by editing your {DOTENV} file",
            level="INFO",
        )
        server_thread = Thread(target=start_flask_app)
        server_thread.daemon = True
        server_thread.start()

        try:
            while not shutdown_event.is_set():
                time.sleep(1)  # Keep main thread alive
        except KeyboardInterrupt:
            helpers.ts_log("\nShutting down Quickstart...", level="INFO")
            _stop_launched_processes()
            sys.exit(0)

        helpers.ts_log("Shutting down Quickstart...", level="INFO")
        _stop_launched_processes()
        sys.exit(0)

    else:
        # GUI mode: show tray

        server_thread = Thread(target=start_flask_app)
        server_thread.daemon = True
        server_thread.start()

        class QuickstartTrayApp:
            def __init__(self):
                self.app = QApplication(sys.argv)
                self.app.setQuitOnLastWindowClosed(False)
                self.app.setApplicationName("Quickstart")

                self.dialog_parent = QWidget()
                self.dialog_parent.setWindowTitle("Quickstart")
                self.dialog_parent.setAttribute(Qt.WA_DontShowOnScreen, True)

                self.tray = QSystemTrayIcon()
                self.icon_path = os.path.join(helpers.MEIPASS_DIR, "static", "favicon.png")

                self.tray.setIcon(QIcon(self.icon_path))
                self.tray.setToolTip(f"Quickstart (Port: {running_port})")

                self.menu = QMenu()

                self.open_action = QAction(f"Open Quickstart (Port: {running_port})")
                self.open_action.triggered.connect(self.open_quickstart)

                self.github_action = QAction("Quickstart GitHub")
                self.github_action.triggered.connect(lambda: webbrowser.open("https://github.com/Kometa-Team/Quickstart"))

                self.toggle_debug_action = QAction(f"{'Disable' if debug_mode else 'Enable'} Debug")
                self.toggle_debug_action.triggered.connect(self.toggle_debug)

                self.change_port_action = QAction("Change Port")
                self.change_port_action.triggered.connect(self.change_port)

                self.quit_action = QAction("Exit")
                self.quit_action.triggered.connect(self.quit_app)

                self.menu.addAction(self.open_action)
                self.menu.addAction(self.github_action)
                self.menu.addSeparator()
                self.menu.addAction(self.toggle_debug_action)
                self.menu.addAction(self.change_port_action)
                self.menu.addSeparator()
                self.menu.addAction(self.quit_action)

                self.tray.setContextMenu(self.menu)
                self.tray.show()

                ip_address = get_lan_ip()

                self.tray.showMessage(
                    "Quickstart is Running",
                    f"Local: http://localhost:{running_port}\nLAN: http://{ip_address}:{running_port}",
                    QSystemTrayIcon.NoIcon,
                    8000,
                )

                helpers.ts_log("Quickstart is Running", level="INFO")
                helpers.ts_log(f"Access it locally at: http://localhost:{running_port}", level="INFO")
                helpers.ts_log(f"Access it from other devices at: http://{ip_address}:{running_port}", level="INFO")
                helpers.ts_log(
                    f"Port and Debug Settings can be amended via the Settings cog in the UI, " f"right-clicking the system tray icon, or by editing your {DOTENV} file",
                    level="INFO",
                )
                helpers.auto_open_browser(f"http://localhost:{running_port}", app.config)

                # Keep the invisible parent alive
                self.dialog_parent.showMinimized()
                self.dialog_parent.hide()

                # Ensure Qt stays alive (important in tray-only apps)
                QTimer.singleShot(0, lambda: None)  # No-op to lock event loop

            def exec(self):
                """Run the Qt app loop."""
                self.app.exec()

            def open_quickstart(self):
                webbrowser.open(f"http://localhost:{running_port}")

            def toggle_debug(self):
                global debug_mode
                debug_mode = not debug_mode
                helpers.update_env_variable("QS_DEBUG", "1" if debug_mode else "0")
                app.config["QS_DEBUG"] = debug_mode
                self.toggle_debug_action.setText(f"{'Disable' if debug_mode else 'Enable'} Debug")

            def show_messagebox(self, box_type, title, text):
                box = QMessageBox(self.dialog_parent)
                box.setWindowTitle(title)
                box.setText(text)
                box.setIcon(box_type)
                box.setStandardButtons(QMessageBox.Ok)
                box.setWindowFlags(box.windowFlags() & ~Qt.WindowContextHelpButtonHint)
                box.setWindowIcon(QIcon(self.icon_path))
                box.exec()

            def change_port(self):
                global port
                try:
                    helpers.ts_log("Launching custom port input dialog...", level="DEBUG")

                    dialog = QInputDialog(self.dialog_parent)
                    dialog.setWindowTitle("Change Port")
                    dialog.setLabelText("Enter a new port number:")
                    dialog.setInputMode(QInputDialog.IntInput)
                    dialog.setIntMinimum(1)
                    dialog.setIntMaximum(65535)
                    dialog.setIntValue(port)

                    # Remove help button and set custom icon
                    dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)
                    dialog.setWindowIcon(QIcon(self.icon_path))

                    # Execute dialog
                    if dialog.exec() != QInputDialog.Accepted:
                        helpers.ts_log("Port change canceled by user.", level="INFO")
                        return

                    new_port = dialog.intValue()
                    helpers.ts_log(f"User entered new port: {new_port}", level="INFO")

                    if new_port == port:
                        self.show_messagebox(
                            QMessageBox.Information,
                            "Port Already Selected",
                            f"Port {new_port} is already selected.",
                        )
                    else:
                        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                            if sock.connect_ex(("localhost", new_port)) == 0:
                                self.show_messagebox(
                                    QMessageBox.Warning,
                                    "Port Conflict",
                                    f"Port {new_port} is already in use.\nClose any conflicting applications or choose another port.",
                                )
                            else:
                                helpers.update_env_variable("QS_PORT", new_port)
                                self.show_messagebox(
                                    QMessageBox.Information,
                                    "Port Updated",
                                    f"Port number updated to {new_port}.\nQuickstart will now restart automatically.",
                                )
                                self.restart_quickstart()

                except Exception as e:
                    helpers.ts_log(f"Port change error: {e}", level="ERROR")

            def quit_app(self):
                global server_thread, update_thread

                helpers.ts_log("Shutting down Quickstart...", level="INFO")
                shutdown_event.set()
                _stop_launched_processes()

                # Stop tray icon
                self.tray.hide()

                # Optionally stop Flask server (if you have added a stop hook)
                # For now, just wait for background threads to finish
                if server_thread and server_thread.is_alive():
                    helpers.ts_log("Waiting for server thread to exit...", level="DEBUG")
                    server_thread.join(timeout=2)

                if update_thread and update_thread.is_alive():
                    helpers.ts_log("Waiting for update thread to exit...", level="DEBUG")
                    update_thread.join(timeout=2)

                # Exit the Qt app loop
                self.app.quit()

            def restart_quickstart(self):
                """Cleanly restart the Quickstart application."""
                helpers.ts_log("Restarting Quickstart...", level="INFO")
                self.tray.hide()

                python = sys.executable
                os.execl(python, python, *sys.argv)

        QuickstartTrayApp().exec()

# TEMP: touch to satisfy CI's build-trigger file match so the macOS arm64 matrix leg runs on this PR - revert before merge
