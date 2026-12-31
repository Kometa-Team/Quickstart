"""Minimum Python version for Quickstart and Kometa. Stdlib only: the startup preflight imports this."""

from __future__ import annotations

import shutil
import subprocess
import sys

MIN_PYTHON = (3, 12)
MIN_PYTHON_TEXT = "3.12"

_NAMED_CANDIDATES = ("python3.14", "python3.13", "python3.12", "python3", "python")


def python_version(command: list[str]) -> tuple[int, int, int] | None:
    """Return the version of the interpreter behind `command`, or None if it cannot be run."""
    try:
        result = subprocess.run(
            [*command, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
            capture_output=True,
            text=True,
            timeout=30,
            shell=False,
        )
        if result.returncode != 0:
            return None
        major, minor, micro = (int(part) for part in result.stdout.strip().split("."))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return major, minor, micro


def find_python() -> tuple[list[str] | None, list[str]]:
    """Find a new enough interpreter to build a venv with.

    Returns (command, rejected) where `rejected` describes the interpreters that were too old.
    """
    if not getattr(sys, "frozen", False):
        candidates = [[sys.executable]]
    else:
        candidates = [["py", "-3"]] if sys.platform.startswith("win") else []
        candidates += [[name] for name in _NAMED_CANDIDATES]

    rejected: list[str] = []
    for command in candidates:
        if command != [sys.executable] and not shutil.which(command[0]):
            continue
        version = python_version(command)
        if version is None:
            continue
        if version[:2] >= MIN_PYTHON:
            return command, rejected
        rejected.append(f"{' '.join(command)} is {'.'.join(map(str, version))}")
    return None, rejected


def missing_python_message(rejected: list[str]) -> str:
    found = f" Found: {', '.join(rejected)}." if rejected else ""
    return f"Kometa needs Python {MIN_PYTHON_TEXT} or newer.{found} Install Python {MIN_PYTHON_TEXT}+ and try again."
