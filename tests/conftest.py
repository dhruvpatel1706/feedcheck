"""Test-wide rules: no network, deterministic hypothesis.

Every test runs with Python's socket layer patched so that any connection or DNS lookup
raises. A test marked ``@pytest.mark.localhost`` may connect to 127.0.0.1 or ::1 only.
The patch covers Python code; native extensions do their own I/O, and the suite only
gives them local paths.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from typing import Any

import pytest
from hypothesis import HealthCheck, settings

settings.register_profile(
    "repro",
    derandomize=True,
    database=None,
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "repro"))

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


class NetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _block_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    allow_local = request.node.get_closest_marker("localhost") is not None
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def _host(address: Any) -> str:
        return str(address[0]) if isinstance(address, tuple) else str(address)

    def connect(self: socket.socket, address: Any) -> None:
        if allow_local and _host(address) in LOCAL_HOSTS:
            return real_connect(self, address)
        raise NetworkBlocked(f"network blocked in tests: connect to {address!r}")

    def connect_ex(self: socket.socket, address: Any) -> int:
        if allow_local and _host(address) in LOCAL_HOSTS:
            return real_connect_ex(self, address)
        raise NetworkBlocked(f"network blocked in tests: connect_ex to {address!r}")

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if allow_local and str(host) in LOCAL_HOSTS:
            return real_getaddrinfo(host, *args, **kwargs)
        raise NetworkBlocked(f"network blocked in tests: DNS lookup of {host!r}")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    yield
