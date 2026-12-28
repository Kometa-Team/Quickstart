"""Automatic ImageMaid handoff and scheduler coordination regressions."""

import time
from unittest.mock import Mock

import pytest


class KometaProcess:
    pid = 4321
    return_code = None

    def poll(self):
        return self.return_code


@pytest.fixture
def automatic_run(tmp_path, monkeypatch, qs_module, app):
    from modules import process_post_run as post_run

    events = []
    monitor = post_run.KometaPostRun(app, "original-config", tmp_path / "meta.log", True, time.time() - 1, proc=KometaProcess())
    section = {"run_after_kometa": True, "mode": "report"}
    monkeypatch.setattr(post_run, "_MONITORS", {monitor.proc.pid: monitor})
    monkeypatch.setattr(post_run, "_maintenance_ready", lambda config: True)
    monkeypatch.setattr(qs_module, "_get_imagemaid_settings_section", lambda config: ({}, section))
    monkeypatch.setattr(qs_module.helpers, "is_imagemaid_running", lambda: False)
    monkeypatch.setattr(qs_module, "_find_running_imagemaid_process", lambda: None)
    monkeypatch.setattr(qs_module, "_get_active_work_blocker", lambda *args, **kwargs: None)
    monkeypatch.setattr(qs_module, "_validate_imagemaid_settings", lambda data, config_name: (True, None, None))
    monkeypatch.setattr(qs_module, "_persist_imagemaid_validation", lambda *args, **kwargs: None)
    monkeypatch.setattr(qs_module, "_get_stored_plex_credentials_for_config", lambda config: ("http://plex", "saved-token"))
    monkeypatch.setattr(qs_module, "_build_imagemaid_command_parts", lambda *args, **kwargs: ["imagemaid.py", "--mode", args[0]["mode"]])
    monkeypatch.setattr(qs_module, "_launch_imagemaid_command", lambda command, **kwargs: events.append(("launch", command, kwargs)) or (True, 5678))
    monkeypatch.setattr(post_run, "_wait_for_cleanup_exit", lambda monitor, pid: events.append(("wait", pid)))
    monkeypatch.setattr(post_run.psutil, "Process", lambda pid: monitor.proc)
    monkeypatch.setattr(qs_module, "_suspend_process_tree", lambda proc: events.append(("suspend", proc.pid)) or True)
    monkeypatch.setattr(qs_module, "_resume_process_tree", lambda proc: events.append(("resume", proc.pid)) or True)
    monkeypatch.setitem(post_run.MAINTENANCE_STATE, "paused", False)
    return post_run, monitor, section, events


def finish_log(monitor, timestamp="10:00:01"):
    monitor.log_path.write_text(
        f"[2026-12-27 {timestamp},123] [kometa.py:874] [INFO] | Finished 10:00 Run |\n"
        f"[2026-12-27 {timestamp},123] [kometa.py:874] [INFO] | Start Time: 10:00:00 Finished: {timestamp} Run Time: 0:00:01 |\n",
        encoding="utf-8",
    )


def test_scheduled_cleanup_holds_until_exit_and_runs_once_per_cycle(automatic_run):
    post_run, monitor, _section, events = automatic_run
    finish_log(monitor)

    assert post_run._check_kometa_post_run(monitor) is False
    assert [event[0] for event in events] == ["suspend", "launch", "wait", "resume"]
    assert events[1][2] == {"mode": "report", "config_name": "original-config"}
    assert not post_run.is_kometa_held_for_imagemaid(monitor.proc.pid)
    assert not monitor.cleanup_pending

    post_run._check_kometa_post_run(monitor)
    assert len(events) == 4
    finish_log(monitor, "11:00:01")
    post_run._check_kometa_post_run(monitor)
    assert [event[0] for event in events] == ["suspend", "launch", "wait", "resume"] * 2


def test_old_finished_log_and_new_active_run_do_not_trigger_cleanup(automatic_run):
    post_run, monitor, _section, events = automatic_run
    finish_log(monitor)
    monitor.last_finished = post_run._finished_run_key(monitor.log_path)
    post_run._check_kometa_post_run(monitor)
    assert events == []

    finish_log(monitor, "11:00:01")
    with monitor.log_path.open("a", encoding="utf-8") as log:
        log.write("[INFO] | Mapping Movies Library |\n")
    post_run._check_kometa_post_run(monitor)
    assert events == []


@pytest.mark.parametrize("return_code, cancelled, launches", [(0, False, 1), (1, False, 0), (-15, False, 0), (None, False, 0), (0, True, 0)])
def test_one_shot_exit_and_cancellation(automatic_run, return_code, cancelled, launches):
    post_run, monitor, _section, events = automatic_run
    monitor.scheduled = False
    monitor.proc.return_code = return_code
    if cancelled:
        monitor.cancelled.set()

    post_run._check_kometa_post_run(monitor)
    if return_code is not None:
        post_run._check_kometa_post_run(monitor)
    assert sum(event[0] == "launch" for event in events) == launches
    assert not any(event[0] == "suspend" for event in events)


def test_disabling_saved_option_skips_cleanup(automatic_run):
    post_run, monitor, section, events = automatic_run
    finish_log(monitor)
    section["run_after_kometa"] = False
    post_run._check_kometa_post_run(monitor)
    assert events == []


def test_cleanup_waits_through_maintenance_before_launch(automatic_run, monkeypatch):
    post_run, monitor, _section, events = automatic_run
    finish_log(monitor)
    ready = [False]
    monkeypatch.setattr(post_run, "_maintenance_ready", lambda config: ready[0])

    def end_maintenance(_timeout):
        events.append(("maintenance-ended",))
        ready[0] = True

    monkeypatch.setattr(monitor.cleanup_cancelled, "wait", end_maintenance)
    post_run._check_kometa_post_run(monitor)

    assert [event[0] for event in events] == ["suspend", "maintenance-ended", "launch", "wait", "resume"]


def test_cancel_pending_cleanup_resumes_scheduler_and_preserves_future_runs(automatic_run, monkeypatch):
    post_run, monitor, _section, events = automatic_run
    finish_log(monitor)
    monkeypatch.setattr(post_run, "_maintenance_ready", lambda config: False)
    monkeypatch.setattr(monitor.cleanup_cancelled, "wait", lambda _timeout: post_run.cancel_pending_imagemaid_post_run())

    post_run._check_kometa_post_run(monitor)

    assert [event[0] for event in events] == ["suspend"]
    assert not monitor.scheduler_held
    assert post_run.MAINTENANCE_STATE["paused"]  # Maintenance guard now owns the pause.
    assert not monitor.cancelled.is_set()

    monkeypatch.setattr(post_run, "_maintenance_ready", lambda config: True)
    monkeypatch.setitem(post_run.MAINTENANCE_STATE, "paused", False)
    finish_log(monitor, "12:00:01")
    post_run._check_kometa_post_run(monitor)
    assert [event[0] for event in events] == ["suspend", "suspend", "launch", "wait", "resume"]


def test_stop_during_validation_prevents_automatic_launch(automatic_run, monkeypatch, qs_module):
    post_run, monitor, _section, events = automatic_run
    finish_log(monitor)

    def validate(*args, **kwargs):
        post_run.cancel_pending_imagemaid_post_run()
        return True, None, None

    monkeypatch.setattr(qs_module, "_validate_imagemaid_settings", validate)
    post_run._check_kometa_post_run(monitor)
    assert [event[0] for event in events] == ["suspend", "resume"]


def test_prelaunch_baseline_and_saved_config_are_captured(automatic_run, app, qs_module, monkeypatch):
    post_run, monitor, _section, _events = automatic_run
    log_path = monitor.log_path.parent / "config" / "logs" / "meta.log"
    log_path.parent.mkdir(parents=True)
    monitor.log_path = log_path
    finish_log(monitor)
    with app.app_context():
        prepared = post_run.prepare_kometa_post_run("python kometa.py --times 10:00", "original-config", log_path.parents[2])

    assert prepared.scheduled
    assert prepared.config_name == "original-config"
    assert prepared.last_finished == post_run._finished_run_key(log_path)
    assert prepared.app is app


def test_pending_cleanup_blocks_a_new_kometa_run(tmp_path, monkeypatch, qs_module, app):
    from modules import process_post_run

    monitor = process_post_run.KometaPostRun(app, "original-config", tmp_path / "meta.log", False, time.time(), proc=KometaProcess())
    monkeypatch.setattr(process_post_run, "_MONITORS", {monitor.proc.pid: monitor})
    monitor.cleanup_pending = True
    blocker = qs_module._get_active_work_blocker("kometa_run")
    assert blocker["blocked_by"] == "imagemaid_run"


def test_status_polling_preserves_owned_process_failure(client, monkeypatch, qs_module, tmp_path):
    from modules import process_lifecycle

    psutil_proc = Mock()
    psutil_proc.is_running.return_value = False
    psutil_proc.wait.side_effect = AssertionError("psutil must not reap an owned process")
    owned_proc = Mock()
    owned_proc.wait.return_value = 37
    monkeypatch.setattr(process_lifecycle, "get_launched_process", lambda pid: owned_proc)
    monkeypatch.setattr(qs_module.psutil, "Process", lambda pid: psutil_proc)
    monkeypatch.setattr(qs_module.helpers, "get_kometa_pid", lambda: 4321)
    monkeypatch.setattr(qs_module.helpers, "get_kometa_pid_file", lambda: str(tmp_path / "kometa.pid"))
    monkeypatch.setattr(qs_module, "_refresh_maintenance_window_availability", lambda **kwargs: None)
    monkeypatch.setattr(qs_module, "_start_logscan_live_ingest", lambda *args: None)

    response = client.get("/kometa-status")

    assert response.status_code == 200
    assert response.get_json()["return_code"] == 37
    owned_proc.wait.assert_called_once_with(timeout=0.1)


@pytest.mark.parametrize("failure", ["invalid", "launch", "exception"])
def test_scheduler_resumes_when_cleanup_cannot_run(automatic_run, monkeypatch, qs_module, failure):
    post_run, monitor, _section, events = automatic_run
    finish_log(monitor)
    if failure == "invalid":
        monkeypatch.setattr(qs_module, "_validate_imagemaid_settings", lambda *args, **kwargs: (False, "invalid_paths", "Missing Plex path"))
    elif failure == "launch":
        monkeypatch.setattr(qs_module, "_launch_imagemaid_command", lambda *args, **kwargs: (False, "imagemaid.py not found"))
    else:
        monkeypatch.setattr(qs_module, "_validate_imagemaid_settings", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("unavailable")))

    post_run._check_kometa_post_run(monitor)
    assert events[0] == ("suspend", monitor.proc.pid)
    assert events[-1] == ("resume", monitor.proc.pid)
    assert not monitor.scheduler_held


def test_stop_kometa_cancels_cleanup_even_after_process_exits(client, monkeypatch, qs_module):
    from modules import process_post_run

    cancelled = []
    monkeypatch.setattr(process_post_run, "cancel_kometa_post_run", lambda: cancelled.append(True))
    monkeypatch.setattr(qs_module.helpers, "get_kometa_pid", lambda: None)
    monkeypatch.setattr(qs_module, "_find_running_kometa_processes", lambda: [])

    assert client.post("/stop-kometa").status_code == 200
    assert cancelled == [True]


@pytest.mark.parametrize("ignored_pid, held, expected", [(None, True, "kometa_run"), (123, True, "kometa_run"), (4321, False, "kometa_run"), (4321, True, None)])
def test_only_automatic_cleanup_can_bypass_its_held_scheduler(monkeypatch, qs_module, ignored_pid, held, expected):
    from modules import process_post_run

    monkeypatch.setattr(qs_module.helpers, "is_kometa_running", lambda: True)
    monkeypatch.setattr(qs_module.helpers, "get_kometa_pid", lambda: 4321)
    monkeypatch.setattr(qs_module, "_get_active_background_job", lambda _job: None)
    monkeypatch.setattr(process_post_run, "is_kometa_held_for_imagemaid", lambda pid: held and pid == 4321)

    blocker = qs_module._get_active_work_blocker("imagemaid_run", ignore_kometa_pid=ignored_pid)

    assert (blocker.get("blocked_by") if blocker else None) == expected


def test_held_scheduler_does_not_bypass_imagemaid_update(monkeypatch, qs_module):
    from modules import process_post_run

    monkeypatch.setattr(qs_module.helpers, "is_kometa_running", lambda: True)
    monkeypatch.setattr(qs_module.helpers, "get_kometa_pid", lambda: 4321)
    monkeypatch.setattr(qs_module, "_get_active_background_job", lambda _job: {"job_id": "update", "status": "running"})
    monkeypatch.setattr(process_post_run, "is_kometa_held_for_imagemaid", lambda pid: pid == 4321)

    assert qs_module._get_active_work_blocker("imagemaid_run", ignore_kometa_pid=4321)["blocked_by"] == "imagemaid_update"


def test_stop_imagemaid_cancels_queued_automatic_cleanup(client, monkeypatch, qs_module):
    from modules import process_post_run

    cancelled = []
    monkeypatch.setattr(process_post_run, "cancel_pending_imagemaid_post_run", lambda: cancelled.append(True))
    monkeypatch.setattr(qs_module.helpers, "get_imagemaid_pid", lambda: None)
    monkeypatch.setattr(qs_module, "_find_running_imagemaid_processes", lambda: [])

    assert client.post("/stop-imagemaid").status_code == 200
    assert cancelled == [True]
