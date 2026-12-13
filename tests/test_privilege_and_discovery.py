"""Privilege boundary and startup capability discovery tests."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from linuxlens.config import AppConfig
from linuxlens.discovery import discover_capabilities
from linuxlens.privilege import ALLOWED_HELPER_OPS, query_privilege_helper


def test_privilege_helper_rejects_unapproved_operations() -> None:
    assert ALLOWED_HELPER_OPS == frozenset({"get_dmi_memory", "get_dmi_system"})
    with pytest.raises(PermissionError, match="not permitted"):
        query_privilege_helper("/run/linuxlens/priv-helper.sock", "run_arbitrary_shell")


def test_discovery_excludes_tools_when_binaries_and_fallbacks_missing() -> None:
    with (
        patch("linuxlens.discovery.shutil.which", return_value=None),
        patch("linuxlens.discovery.Path.exists", return_value=False),
    ):
        caps = discover_capabilities(AppConfig(demo_mode=False))

    assert caps.available_tools() == set()
    reasons = caps.unavailable_tool_reasons()
    assert "get_cpu_info" in reasons
    assert "get_gpu_info" in reasons


def test_discovery_demo_mode_enables_all_tools() -> None:
    caps = discover_capabilities(AppConfig(demo_mode=True))
    assert len(caps.available_tools()) == 7


def test_discovery_omits_memory_topology_when_dmidecode_absent() -> None:
    def _which(name: str) -> str | None:
        return None if name == "dmidecode" else f"/usr/bin/{name}"

    with (
        patch("linuxlens.discovery.shutil.which", side_effect=_which),
        patch("linuxlens.discovery.Path.exists", return_value=True),
    ):
        caps = discover_capabilities(AppConfig(demo_mode=False))

    avail = caps.available_tools()
    assert "get_memory_summary" in avail
    assert "get_memory_topology" not in avail
    reasons = caps.unavailable_tool_reasons()
    assert "dmidecode" in reasons["get_memory_topology"]
