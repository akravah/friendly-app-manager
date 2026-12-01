"""Small helpers shared by the backends."""

from __future__ import annotations

import os
import subprocess


def run_checked(cmd: list[str], timeout: int = 900) -> tuple[int, str]:
    """Run a command that changes things. Returns (exit code, stdout+stderr); 127 if it can't start."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env={**os.environ, "LC_ALL": "C"},
        )
    except OSError as exc:
        return 127, str(exc)
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    return proc.returncode, proc.stdout + proc.stderr


def run(cmd: list[str], timeout: int = 60) -> str:
    """Run a read-only command and return its stdout, or "" if it is missing or fails.

    Always an argument list, never a shell string. LC_ALL=C keeps the output parseable.
    """
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout
