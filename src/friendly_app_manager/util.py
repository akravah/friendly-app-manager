"""Small helpers shared by the backends."""

from __future__ import annotations

import os
import subprocess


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
