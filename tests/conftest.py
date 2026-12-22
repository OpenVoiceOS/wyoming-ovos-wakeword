"""Shared fixtures for wyoming-ovos-wakeword tests."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

PLUGIN_DIST = Path(__file__).parent / "plugins"
_FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return _FIXTURES


@pytest.fixture
def server_env(tmp_path):
    """Environment with the test plugins installed and an isolated OVOS configuration."""

    def make(config: dict) -> dict:
        conf = tmp_path / "config" / "mycroft"
        conf.mkdir(parents=True)
        (conf / "mycroft.conf").write_text(json.dumps(config))
        return {
            **os.environ,
            "PYTHONPATH": str(PLUGIN_DIST),
            "XDG_CONFIG_HOME": str(tmp_path / "config"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
            "TMPDIR": str(tmp_path),
        }

    return make


@pytest.fixture
def start_server(server_env, tmp_path):
    """Start ``python -m wyoming_ovos_wakeword`` and return its port once it accepts connections."""
    processes = []

    def start(*args: str, config: dict) -> int:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        log = tmp_path / "server.log"
        with open(log, "wb") as log_file:
            process = subprocess.Popen(
                [sys.executable, "-m", "wyoming_ovos_wakeword",
                 "--uri", f"tcp://127.0.0.1:{port}", *args],
                env=server_env(config), stdout=log_file, stderr=log_file,
            )
        processes.append(process)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and process.poll() is None:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return port
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"the server did not start:\n{log.read_text()}")

    yield start
    for process in processes:
        process.terminate()
        process.wait(timeout=10)
