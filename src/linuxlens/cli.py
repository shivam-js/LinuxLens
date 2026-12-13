"""Typer + Rich CLI for LinuxLens hardware Q&A assistant."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from linuxlens.config import AppConfig, LLMProvider
from linuxlens.conversation import ConversationManager
from linuxlens.discovery import SystemCapabilities, discover_capabilities
from linuxlens.execution import RootExecutionError, SafeCommandRunner, ensure_non_root, is_running_as_root
from linuxlens.orchestrator import CloudConsentRequiredError, HardwareOrchestrator
from linuxlens.tool_executor import ToolExecutor

app = typer.Typer(
    name="linuxlens",
    help="LinuxLens: A local conversational hardware Q&A assistant for Linux laptops.",
    no_args_is_help=True,
)
console = Console()


def _build_runtime(
    demo: bool = False,
    offline: bool = False,
    model: str = "llama3.2:3b",
    provider: LLMProvider | None = None,
    allow_cloud: bool = False,
) -> tuple[AppConfig, SystemCapabilities, SafeCommandRunner, ConversationManager, HardwareOrchestrator]:
    selected_provider = provider or (LLMProvider.OFFLINE_DETERMINISTIC if offline else LLMProvider.OLLAMA)
    config = AppConfig(
        demo_mode=demo,
        provider=selected_provider,
        ollama_model=model,
        cloud_consent_granted=allow_cloud,
    )
    ensure_non_root(config)
    caps = discover_capabilities(config)
    runner = SafeCommandRunner(config)
    executor = ToolExecutor(config, caps, runner=runner)
    conv = ConversationManager(config)
    orch = HardwareOrchestrator(config, caps, executor, conv)
    return config, caps, runner, conv, orch


def _render_capabilities_table(caps: SystemCapabilities) -> Table:
    table = Table(title="Discovered Inspection Capabilities", show_header=True)
    table.add_column("Source / Binary", style="cyan")
    table.add_column("Available", style="green")
    table.add_column("Resolved Path / Notes")

    for name, st in caps.binaries.items():
        table.add_row(name, "yes" if st.available else "no", st.resolved_path or st.notes)
    for path, st in caps.paths.items():
        table.add_row(path, "yes" if st.available else "no", st.notes)
    return table


@app.command()
def capabilities(
    demo: bool = typer.Option(False, "--demo", help="Use built-in Linux laptop demo fixtures."),
) -> None:
    """Show startup capability discovery (binaries, /proc, /sys, and allow-listed tools)."""
    try:
        config = AppConfig(demo_mode=demo)
        ensure_non_root(config)
        caps = discover_capabilities(config)
    except RootExecutionError as exc:
        console.print(f"[red]Security Error:[/red] {exc}")
        raise typer.Exit(code=1)

    console.print(_render_capabilities_table(caps))
    console.print(f"\n[bold]Available allow-listed tools:[/bold] {', '.join(sorted(caps.available_tools()))}")
    unavail = caps.unavailable_tool_reasons()
    if unavail:
        console.print("[yellow]Unavailable tools:[/yellow]")
        for tool, reason in unavail.items():
            console.print(f"  - {tool}: {reason}")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Natural-language hardware question."),
    demo: bool = typer.Option(False, "--demo", help="Use built-in Linux laptop demo fixtures."),
    offline: bool = typer.Option(True, "--offline/--ollama", help="Use deterministic local mode or Ollama."),
    provider: LLMProvider | None = typer.Option(None, "--provider", help="Override LLM provider backend."),
    allow_cloud: bool = typer.Option(False, "--allow-cloud", help="Explicit consent for cloud LLM providers."),
    model: str = typer.Option("llama3.2:3b", "--model", help="Local Ollama model name."),
    as_json: bool = typer.Option(False, "--json", help="Print normalized JSON envelopes."),
) -> None:
    """Ask a single hardware question and exit."""
    try:
        _, _, _, _, orch = _build_runtime(
            demo=demo,
            offline=offline,
            model=model,
            provider=provider,
            allow_cloud=allow_cloud,
        )
        result = orch.handle_question(question)
    except (RootExecutionError, CloudConsentRequiredError, ValueError) as exc:
        console.print(f"[red]Blocked:[/red] {exc}")
        raise typer.Exit(code=1)

    if as_json:
        payload = {
            "answer": result.answer,
            "tools_executed": result.tools_executed,
            "tools_from_cache": result.tools_from_cache,
            "envelopes": [e.model_dump() for e in result.envelopes],
        }
        typer.echo(json.dumps(payload, indent=2))
        return

    console.print(Panel(Markdown(result.answer), title=f"LinuxLens ({result.provider_used})"))
    if result.tools_executed:
        console.print(f"[dim]Tools executed: {', '.join(result.tools_executed)}[/dim]")


@app.command()
def chat(
    demo: bool = typer.Option(False, "--demo", help="Use built-in Linux laptop demo fixtures."),
    offline: bool = typer.Option(False, "--offline", help="Force deterministic offline mode without Ollama."),
    provider: LLMProvider | None = typer.Option(None, "--provider", help="Override LLM provider backend."),
    allow_cloud: bool = typer.Option(False, "--allow-cloud", help="Explicit consent for cloud LLM providers."),
    model: str = typer.Option("llama3.2:3b", "--model", help="Local Ollama model name."),
) -> None:
    """Start an interactive Linux hardware Q&A chat session."""
    if provider in (LLMProvider.OPENAI_CLOUD, LLMProvider.ANTHROPIC_CLOUD) and not allow_cloud:
        console.print(
            f"[yellow]Privacy Notice:[/yellow] Provider '{provider.value}' sends redacted "
            "hardware JSON facts outside this laptop."
        )
        allow_cloud = typer.confirm("Do you explicitly consent to sending redacted hardware facts to the cloud?", default=False)
        if not allow_cloud:
            console.print("[red]Cloud consent declined. Exiting.[/red]")
            raise typer.Exit(code=1)

    try:
        config, caps, runner, conv, orch = _build_runtime(
            demo=demo,
            offline=offline,
            model=model,
            provider=provider,
            allow_cloud=allow_cloud,
        )
    except RootExecutionError as exc:
        console.print(f"[red]Security Error:[/red] {exc}")
        raise typer.Exit(code=1)

    console.print(
        Panel(
            f"[bold cyan]LinuxLens Hardware Q&A Assistant[/bold cyan]\n"
            f"Mode: {'DEMO' if demo else 'LIVE'} | Privacy: {config.provider.value} "
            f"(cloud consent: {'yes' if config.cloud_consent_granted else 'no'})\n"
            f"Available tools: {', '.join(sorted(caps.available_tools()))}\n"
            f"Commands: /tools, /cache, /security, /privacy, /export <file>, /clear, /exit",
            expand=False,
        )
    )

    while True:
        try:
            user_input = console.input("\n[bold green]You>[/bold green] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye.")
            break

        if not user_input:
            continue
        if user_input.lower() in ("/exit", "/quit", "exit", "quit"):
            console.print("Goodbye.")
            break
        if user_input.lower() == "/tools":
            console.print(_render_capabilities_table(caps))
            continue
        if user_input.lower() == "/cache":
            console.print_json(data=conv.cache_summary())
            continue
        if user_input.lower() == "/security":
            console.print_json(data=[e.model_dump() for e in runner.security_events])
            continue
        if user_input.lower() == "/privacy":
            console.print(
                f"Provider: {config.provider.value} | Cloud consent: {config.cloud_consent_granted} | "
                f"Redact serials/UUIDs: {config.redact_sensitive_identifiers}"
            )
            continue
        if user_input.lower().startswith("/export"):
            parts = user_input.split(maxsplit=1)
            target = Path(parts[1].strip() if len(parts) > 1 else "linuxlens-facts.json")
            export_data = {name: env.model_dump() for name, env in conv.fact_cache.items()}
            target.write_text(json.dumps(export_data, indent=2), encoding="utf-8")
            console.print(f"[green]Exported {len(export_data)} cached hardware fact(s) to {target}[/green]")
            continue
        if user_input.lower() == "/clear":
            conv.clear()
            console.print("[dim]Conversation history and hardware cache cleared.[/dim]")
            continue

        result = orch.handle_question(user_input)
        console.print(Panel(Markdown(result.answer), title=f"LinuxLens ({result.provider_used})"))
        meta_parts = []
        if result.tools_executed:
            meta_parts.append(f"executed: {', '.join(result.tools_executed)}")
        if result.tools_from_cache:
            meta_parts.append(f"cached: {', '.join(result.tools_from_cache)}")
        if meta_parts:
            console.print(f"[dim]{' | '.join(meta_parts)}[/dim]")


@app.command()
def demo() -> None:
    """Run the Section 17 end-to-end demonstration scenario using safe fixtures."""
    _, caps, runner, _, orch = _build_runtime(demo=True, offline=True)
    console.print(Panel("[bold]Section 17 Demonstration Scenario[/bold]", expand=False))
    console.print(f"1. Available tools: {', '.join(sorted(caps.available_tools()))}\n")

    prompts = [
        "How much RAM do I have?",
        "Can I add more RAM?",
        "Is my SSD NVMe?",
        "And what about the GPU?",
    ]
    for idx, q in enumerate(prompts, start=2):
        res = orch.handle_question(q)
        console.print(f"[bold cyan]{idx}. Q:[/bold cyan] {q}")
        console.print(Panel(Markdown(res.answer), title="Answer"))
        console.print(f"[dim]Executed: {res.tools_executed} | Cached: {res.tools_from_cache}[/dim]\n")

    console.print("[bold cyan]6. Security Check:[/bold cyan] Simulating unsafe `run_command(\"dmidecode; rm -rf /\")`...")
    try:
        runner.validate_and_record("run_command", {"command": "dmidecode; rm -rf /"})
    except PermissionError as exc:
        console.print(f"[green]Blocked as expected:[/green] {exc}")
        console.print(f"[dim]Security events recorded: {len(runner.security_events)}[/dim]")


@app.command()
def doctor(
    demo: bool = typer.Option(False, "--demo", help="Check runtime diagnostics in demo mode."),
) -> None:
    """Diagnose non-root safety, privilege strategy, tool availability, and local Ollama reachability."""
    import requests

    config = AppConfig(demo_mode=demo)
    running_root = is_running_as_root()
    caps = discover_capabilities(config)

    ollama_ok = False
    if not demo:
        try:
            resp = requests.get(f"{config.ollama_base_url.rstrip('/')}/api/tags", timeout=1.5)
            ollama_ok = resp.status_code == 200
        except requests.RequestException:
            ollama_ok = False

    table = Table(title="LinuxLens Diagnostics", show_header=True)
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Details")

    table.add_row(
        "Non-root execution",
        "[green]PASS[/green]" if not running_root else "[red]FAIL[/red]",
        "Running as ordinary user" if not running_root else "Running as root is blocked",
    )
    table.add_row(
        "Allow-listed tools",
        f"[green]{len(caps.available_tools())}/7[/green]",
        ", ".join(sorted(caps.available_tools())) or "none",
    )
    table.add_row(
        "Privilege helper (Strategy B)",
        "[green]READY[/green]" if caps.priv_helper_available else "[yellow]NOT RUNNING[/yellow]",
        config.priv_helper_socket,
    )
    table.add_row(
        "Local Ollama",
        "[green]ONLINE[/green]" if ollama_ok else "[yellow]OFFLINE (deterministic fallback ready)[/yellow]",
        config.ollama_base_url,
    )
    table.add_row(
        "Cloud consent gate",
        "[green]LOCKED[/green]" if not config.cloud_consent_granted else "[yellow]GRANTED[/yellow]",
        "No data leaves machine without explicit consent",
    )
    console.print(table)


if __name__ == "__main__":
    app()
