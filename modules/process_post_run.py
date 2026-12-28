"""Opt-in ImageMaid runs after Quickstart-owned Kometa work completes.

A scheduled Kometa process stays alive between runs. Its completion banners
are observed independently of browser polling, and its process tree is held
until ImageMaid exits so the next scheduled run cannot overlap cleanup.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import psutil
from flask import current_app, has_app_context

from modules import helpers
from modules.process_control_state import MAINTENANCE_STATE, MAINTENANCE_STATE_LOCK

_MONITORS = {}
# The runtime blocker asks is_kometa_held_for_imagemaid while a launch is
# serialized under this lock, so that read must be reentrant.
_MONITORS_LOCK = threading.RLock()
_POLL_INTERVAL = 1.0
_RETRY_INTERVAL = 5.0
_FINISHED_RUN = re.compile(r"\bFinished(?:\s+(?:Libraries|\d{1,2}:\d{2}))?\s+Run\b", re.IGNORECASE)


@dataclass
class KometaPostRun:
    app: object
    config_name: str
    log_path: Path
    scheduled: bool
    started_at: float
    last_finished: str | None = None
    proc: object = None
    cancelled: threading.Event = field(default_factory=threading.Event)
    cleanup_cancelled: threading.Event = field(default_factory=threading.Event)
    cleanup_pending: bool = False
    scheduler_held: bool = False
    imagemaid_pid: int | None = None
    finished: bool = False


def _finished_run_key(log_path, started_at=None):
    import quickstart

    if not quickstart._kometa_log_looks_waiting_after_finished(log_path, started_at_ts=started_at):
        return None
    content = quickstart._read_text_tail(log_path, 4000)
    matches = list(_FINISHED_RUN.finditer(content))
    if not matches:
        return None
    marker = matches[-1]
    line_start = content.rfind("\n", 0, marker.start()) + 1
    line_end = content.find("\n", marker.end())
    # The timestamped banner is stable when later Quickstart markers are added.
    banner = content[line_start : line_end if line_end >= 0 else len(content)].strip()
    if re.search(r"\[\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}", banner):
        return banner
    # Older/plain logs need the dated runtime summary to distinguish the same
    # scheduled time on different days. Wait for it rather than treating its
    # later arrival as another completion of the same run.
    for line in content[marker.end() :].splitlines():
        if "Start Time:" in line and "Finished:" in line and "Run Time:" in line:
            return f"{banner}\n{line.strip()}"
    return None


def prepare_kometa_post_run(command, config_name, kometa_root):
    """Capture the previous banner BEFORE launching, including for fast runs."""
    import quickstart

    if not has_app_context() or not config_name:
        return None
    try:
        _settings, section = quickstart._get_imagemaid_settings_section(config_name)
        if not helpers.booler(section.get("run_after_kometa")):
            return None
        log_path = Path(kometa_root) / "config" / "logs" / "meta.log"
        return KometaPostRun(
            app=current_app._get_current_object(),
            config_name=config_name,
            log_path=log_path,
            scheduled=quickstart._kometa_command_has_schedule(command),
            started_at=time.time(),
            last_finished=_finished_run_key(log_path),
        )
    except Exception:
        helpers.ts_log("Could not prepare automatic ImageMaid completion monitoring.", level="WARNING")
        return None


def start_kometa_post_run(proc, monitor):
    if monitor is None:
        return False
    monitor.proc = proc
    with _MONITORS_LOCK:
        _MONITORS[proc.pid] = monitor
    try:
        threading.Thread(target=_monitor_kometa_post_run, args=(monitor,), daemon=True, name=f"imagemaid-after-kometa-{proc.pid}").start()
        return True
    except Exception:
        with _MONITORS_LOCK:
            _MONITORS.pop(proc.pid, None)
        helpers.ts_log("Could not start automatic ImageMaid completion monitoring.", level="WARNING")
        return False


def cancel_kometa_post_run(pid=None):
    """Cancel pending cleanup before stopping Kometa or shutting down."""
    with _MONITORS_LOCK:
        for owned_pid, monitor in _MONITORS.items():
            if pid is None or owned_pid == pid:
                monitor.cancelled.set()


def cancel_pending_imagemaid_post_run():
    """Stop the current automatic cleanup; future scheduled runs remain enabled."""
    with _MONITORS_LOCK:
        for monitor in _MONITORS.values():
            if monitor.cleanup_pending:
                monitor.cleanup_cancelled.set()


def is_kometa_held_for_imagemaid(pid):
    with _MONITORS_LOCK:
        monitor = _MONITORS.get(pid)
        return bool(monitor and monitor.scheduler_held)


def has_pending_imagemaid_post_run():
    with _MONITORS_LOCK:
        return any(monitor.cleanup_pending and not _cleanup_cancelled(monitor) for monitor in _MONITORS.values())


def _monitor_kometa_post_run(monitor):
    try:
        with monitor.app.app_context():
            while not monitor.cancelled.is_set():
                if _check_kometa_post_run(monitor):
                    break
                monitor.cancelled.wait(_POLL_INTERVAL)
    except Exception:
        helpers.ts_log("Automatic ImageMaid completion monitoring failed.", level="WARNING")
    finally:
        with _MONITORS_LOCK:
            if _MONITORS.get(monitor.proc.pid) is monitor:
                _MONITORS.pop(monitor.proc.pid, None)


def _check_kometa_post_run(monitor):
    """One observation, kept separate from the thread for deterministic tests."""
    if monitor.finished or monitor.cancelled.is_set():
        return True
    return_code = monitor.proc.poll()
    if not monitor.scheduled:
        if return_code is None:
            return False
        monitor.finished = True
        if return_code == 0:
            _run_imagemaid_after_kometa(monitor)
        return True

    if return_code is not None and return_code != 0:
        return True
    try:
        finished = _finished_run_key(monitor.log_path, monitor.started_at)
    except OSError:
        finished = None
    if finished and finished != monitor.last_finished:
        # Consume before running so a rejected or stopped cleanup is not retried
        # on every observation of the same completed run.
        monitor.last_finished = finished
        _run_imagemaid_after_kometa(monitor, expected_key=finished)
    return return_code is not None


def _cleanup_cancelled(monitor):
    return monitor.cancelled.is_set() or monitor.cleanup_cancelled.is_set()


def _enabled_section(monitor):
    import quickstart

    _settings, section = quickstart._get_imagemaid_settings_section(monitor.config_name)
    return section if helpers.booler(section.get("run_after_kometa")) else None


def _maintenance_ready(config_name):
    import quickstart

    start, end, _window = quickstart._resolve_maintenance_window_live(config_name=config_name)
    if start is None or end is None:
        start, end, _window = quickstart._resolve_maintenance_window_from_db(config_name=config_name)
    return start is not None and end is not None and not quickstart._is_within_maintenance_window(datetime.now(), start, end)


def _running_imagemaid_pid():
    import quickstart

    if helpers.is_imagemaid_running():
        return helpers.get_imagemaid_pid()
    proc = quickstart._find_running_imagemaid_process()
    return proc.pid if proc else None


def _hold_scheduler(monitor, expected_key):
    import quickstart

    if monitor.proc.poll() is not None:
        return True
    # Serialize hold acquisition with the maintenance guard's resume decision.
    with MAINTENANCE_STATE_LOCK:
        if _cleanup_cancelled(monitor):
            return False
        with _MONITORS_LOCK:
            monitor.scheduler_held = True
        try:
            if not quickstart._suspend_process_tree(psutil.Process(monitor.proc.pid)):
                return False
            # The scheduler may have begun its next run while we suspended it.
            return _finished_run_key(monitor.log_path, monitor.started_at) == expected_key
        except (OSError, psutil.Error):
            return False


def _release_scheduler(monitor):
    import quickstart

    if not monitor.scheduler_held:
        return
    try:
        ready = _maintenance_ready(monitor.config_name)
    except Exception:
        ready = False
    with MAINTENANCE_STATE_LOCK:
        try:
            if not monitor.cancelled.is_set() and monitor.proc.poll() is None:
                if ready and not MAINTENANCE_STATE["paused"]:
                    if not quickstart._resume_process_tree(psutil.Process(monitor.proc.pid)):
                        MAINTENANCE_STATE["paused"] = True
                        MAINTENANCE_STATE["paused_since"] = MAINTENANCE_STATE.get("paused_since") or datetime.now(timezone.utc).isoformat()
                elif not ready:
                    # Hand off to the maintenance guard rather than resuming
                    # Kometa into an active or unavailable maintenance window.
                    MAINTENANCE_STATE["paused"] = True
                    MAINTENANCE_STATE["paused_since"] = MAINTENANCE_STATE.get("paused_since") or datetime.now(timezone.utc).isoformat()
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied:
            MAINTENANCE_STATE["paused"] = True
            MAINTENANCE_STATE["paused_since"] = MAINTENANCE_STATE.get("paused_since") or datetime.now(timezone.utc).isoformat()
        finally:
            with _MONITORS_LOCK:
                monitor.scheduler_held = False


def _wait_for_cleanup_exit(monitor, pid):
    from modules.process_lifecycle import get_launched_process

    owned = get_launched_process(pid)
    if owned is not None:
        while not monitor.cancelled.is_set() and owned.poll() is None:
            monitor.cancelled.wait(_POLL_INTERVAL)
        return
    proc = None
    while not monitor.cancelled.is_set():
        try:
            if proc is None:
                proc = psutil.Process(pid)
            if not proc.is_running() or proc.status() == psutil.STATUS_ZOMBIE:
                return
        except psutil.NoSuchProcess:
            return
        except psutil.AccessDenied:
            pass
        # A user stop cancels pending work, but the scheduler must remain held
        # until the active ImageMaid process has actually terminated.
        monitor.cancelled.wait(_POLL_INTERVAL)


def _run_imagemaid_after_kometa(monitor, expected_key=None):
    import quickstart

    with _MONITORS_LOCK:
        monitor.cleanup_cancelled.clear()
        monitor.cleanup_pending = True
    launch_attempted = False
    try:
        if _cleanup_cancelled(monitor) or _enabled_section(monitor) is None:
            return
        if expected_key and not _hold_scheduler(monitor, expected_key):
            return
        announced_wait = False
        while not _cleanup_cancelled(monitor):
            section = _enabled_section(monitor)
            if section is None:
                return
            running_pid = _running_imagemaid_pid()
            if running_pid:
                monitor.imagemaid_pid = running_pid
                helpers.ts_log("Automatic ImageMaid skipped because ImageMaid is already running.", level="INFO")
                return
            blocker = quickstart._get_active_work_blocker("imagemaid_run", ignore_kometa_pid=monitor.proc.pid if monitor.scheduler_held else None)
            if blocker or not _maintenance_ready(monitor.config_name):
                if not announced_wait:
                    helpers.ts_log("Automatic ImageMaid is waiting for active work or Plex maintenance to finish.", level="INFO")
                    announced_wait = True
                monitor.cleanup_cancelled.wait(_RETRY_INTERVAL)
                continue

            valid, reason, details = quickstart._validate_imagemaid_settings(section, config_name=monitor.config_name)
            quickstart._persist_imagemaid_validation(monitor.config_name, section, valid, reason=reason, details=details)
            if not valid:
                helpers.ts_log(f"Automatic ImageMaid skipped: {details or reason or 'invalid settings'}", level="WARNING")
                return
            plex_url, plex_token = quickstart._get_stored_plex_credentials_for_config(monitor.config_name)
            command = quickstart._build_imagemaid_command_parts(section, plex_url, plex_token, redact=False)
            # A stop request cannot race past the final cancellation check into
            # a new child launch. Shutdown then sees the registered child too.
            with _MONITORS_LOCK:
                if _cleanup_cancelled(monitor):
                    return
                running_pid = _running_imagemaid_pid()
                if running_pid:
                    monitor.imagemaid_pid = running_pid
                    return
                if quickstart._get_active_work_blocker("imagemaid_run", ignore_kometa_pid=monitor.proc.pid if monitor.scheduler_held else None):
                    return
                launch_attempted = True
                ok, result = quickstart._launch_imagemaid_command(command, mode=section.get("mode"), config_name=monitor.config_name)
                monitor.imagemaid_pid = result if ok else None
            if not ok:
                helpers.ts_log(f"Automatic ImageMaid could not start: {result}", level="WARNING")
                return
            helpers.ts_log(f"ImageMaid started automatically after Kometa for config {monitor.config_name} (PID: {result}).", level="INFO")
            return
    except Exception:
        helpers.ts_log("Automatic ImageMaid could not complete its post-Kometa action.", level="WARNING")
    finally:
        try:
            cleanup_pid = monitor.imagemaid_pid
            if not cleanup_pid and launch_attempted and helpers.is_imagemaid_running():
                # Launch can fail after Popen (for example while writing its
                # marker). Keep the scheduler held for that child as well.
                cleanup_pid = helpers.get_imagemaid_pid()
            if cleanup_pid:
                _wait_for_cleanup_exit(monitor, cleanup_pid)
        finally:
            _release_scheduler(monitor)
            with _MONITORS_LOCK:
                monitor.cleanup_pending = False
                monitor.imagemaid_pid = None
