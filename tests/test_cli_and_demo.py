"""CLI smoke tests using Typer's CliRunner."""

from __future__ import annotations

from typer.testing import CliRunner

from linuxlens.cli import app

runner = CliRunner()


def test_cli_demo_command() -> None:
    result = runner.invoke(app, ["demo"])
    assert result.exit_code == 0
    assert "Section 17 Demonstration Scenario" in result.stdout
    assert "Blocked as expected" in result.stdout


def test_cli_ask_json_demo() -> None:
    result = runner.invoke(app, ["ask", "Is my SSD NVMe?", "--demo", "--offline", "--json"])
    assert result.exit_code == 0
    assert "get_block_devices" in result.stdout
    assert '"transport": "nvme"' in result.stdout


def test_cli_capabilities_demo() -> None:
    result = runner.invoke(app, ["capabilities", "--demo"])
    assert result.exit_code == 0
    assert "get_cpu_info" in result.stdout


def test_cli_doctor_demo() -> None:
    result = runner.invoke(app, ["doctor", "--demo"])
    assert result.exit_code == 0
    assert "LinuxLens Diagnostics" in result.stdout
    assert "7/7" in result.stdout
