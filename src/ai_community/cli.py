"""Command-line interface for the AI office.

Commands:
  doctor   -- check environment (Ollama, models, deps)
  plan     -- plan mode (read-only): research + design + task plan for approval
  execute  -- execute an approved plan (write allowed)
  run      -- plan then optionally auto-approve and execute
  audit    -- show the tool audit trail for a task
  tasks    -- list recent tasks
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import httpx
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .config import AppConfig, load_config
from .errors import AIOfficeError
from .llm.router import LLMRouter
from .memory.store import MemoryStore
from .orchestrator.coordinator import Coordinator

app = typer.Typer(
    add_completion=False,
    help="Local multi-agent software engineering office (Cursor structure + ECC rules, on Ollama).",
)
console = Console()


def _load(project_root: Optional[str]) -> AppConfig:
    root = Path(project_root).resolve() if project_root else None
    return load_config(root)


def _store(config: AppConfig) -> MemoryStore:
    return MemoryStore(config.office.memory_path / "office.db")


@app.command()
def doctor(project_root: Optional[str] = typer.Option(None, help="Project root")) -> None:
    """Check the environment: config, Ollama, models, optional deps."""
    try:
        config = _load(project_root)
    except AIOfficeError as exc:
        console.print(f"[red]Config error:[/red] {exc}")
        raise typer.Exit(1) from exc

    table = Table(title="AI Office Doctor", show_header=True, header_style="bold")
    table.add_column("Check")
    table.add_column("Status")

    table.add_row("project root", str(config.project_root))
    table.add_row("workspace", str(config.office.workspace_path))
    table.add_row("hook profile", config.office.ecc_hook_profile)
    docker_mode = os.environ.get("AI_COMMUNITY_DOCKER", "").lower() in {"1", "true", "yes"}
    table.add_row("runtime", "[cyan]docker[/cyan]" if docker_mode else "native")

    router = LLMRouter(config, dry_run=False)
    if router.available():
        models = router.list_models()
        table.add_row(
            "ollama",
            f"[green]running[/green] ({config.models.ollama.base_url})",
        )
        for role in ["coding", "research", "image"]:
            tag = config.models.models.get(role, "")
            present = any(m == tag or m.startswith(tag.split(":")[0]) for m in models)
            mark = "[green]present[/green]" if present else "[yellow]not pulled[/yellow]"
            table.add_row(f"model:{role} ({tag})", mark)
    else:
        table.add_row(
            "ollama",
            f"[yellow]not running[/yellow] ({config.models.ollama.base_url})",
        )

    browser_url = str(config.models.browser.get("service_url", "") or "").strip()
    if browser_url:
        try:
            with httpx.Client(timeout=3) as client:
                resp = client.get(f"{browser_url.rstrip('/')}/health")
            ok = resp.status_code == 200
            table.add_row(
                "browser service",
                "[green]running[/green] ({})".format(browser_url) if ok else "[yellow]unhealthy[/yellow]",
            )
        except Exception:
            table.add_row("browser service", f"[yellow]unreachable[/yellow] ({browser_url})")
    else:
        table.add_row("browser service", "[dim]local playwright fallback[/dim]")

    for dep in ["duckduckgo_search", "trafilatura", "playwright", "langgraph"]:
        try:
            __import__(dep)
            table.add_row(f"dep:{dep}", "[green]installed[/green]")
        except ImportError:
            table.add_row(f"dep:{dep}", "[dim]optional, missing[/dim]")

    ecc = config.project_root / "ecc"
    table.add_row("ecc/", "[green]present[/green]" if ecc.exists() else "[dim]not linked[/dim]")

    console.print(table)


@app.command()
def plan(
    task: str = typer.Argument(..., help="The task to plan"),
    project_root: Optional[str] = typer.Option(None, help="Project root"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Run without Ollama (echo stubs)"),
) -> None:
    """Plan mode (read-only): produce a task plan for your approval."""
    config = _load(project_root)
    router = _router_or_dry(config, dry_run)
    store = _store(config)
    coord = Coordinator(config, store, router)

    with console.status("[bold]Planning[/bold] (research -> design -> plan)..."):
        result = coord.plan(task)

    tid = result["task_id"]
    plan_obj = result["plan"]
    console.print(Panel.fit(f"Task ID: [bold]{tid}[/bold]", title="Plan created"))
    console.print_json(data=plan_obj)
    console.print(
        f"\nReview the plan, then run:\n  [bold]ai-office execute --task {tid}[/bold]"
    )


@app.command()
def execute(
    task: str = typer.Option(..., "--task", help="Task ID from a prior plan"),
    project_root: Optional[str] = typer.Option(None, help="Project root"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Run without Ollama"),
) -> None:
    """Execute an approved plan (write allowed)."""
    config = _load(project_root)
    router = _router_or_dry(config, dry_run)
    store = _store(config)
    coord = Coordinator(config, store, router)

    with console.status("[bold]Executing[/bold] (develop -> review -> qa -> deliver)..."):
        result = coord.execute(task, auto_approve=True)

    _print_result(result)


@app.command()
def run(
    task: str = typer.Argument(..., help="The task to run end-to-end"),
    auto_approve: bool = typer.Option(False, "--auto-approve", help="Skip manual plan approval"),
    project_root: Optional[str] = typer.Option(None, help="Project root"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Run without Ollama"),
) -> None:
    """Plan, then (with --auto-approve) execute in one shot."""
    config = _load(project_root)
    router = _router_or_dry(config, dry_run)
    store = _store(config)
    coord = Coordinator(config, store, router)

    with console.status("[bold]Running[/bold]..."):
        result = coord.run(task, auto_approve=auto_approve)

    if not auto_approve:
        console.print(Panel.fit(f"Task ID: [bold]{result['task_id']}[/bold]", title="Planned"))
        console.print_json(data=result["plan"])
        console.print(f"\nApprove and run: [bold]ai-office execute --task {result['task_id']}[/bold]")
    else:
        _print_result(result)


@app.command()
def audit(
    task: str = typer.Option(..., "--task", help="Task ID"),
    project_root: Optional[str] = typer.Option(None, help="Project root"),
) -> None:
    """Show the tool audit trail for a task (every read/write/shell)."""
    config = _load(project_root)
    store = _store(config)
    entries = store.get_audit(task)
    if not entries:
        console.print(f"[yellow]No audit entries for task {task}[/yellow]")
        raise typer.Exit(0)

    table = Table(title=f"Audit trail: {task}", header_style="bold")
    table.add_column("When")
    table.add_column("Agent")
    table.add_column("Op")
    table.add_column("Path")
    table.add_column("Detail")
    for e in entries:
        table.add_row(e.when, e.agent, e.operation, e.path, e.detail[:60])
    console.print(table)


@app.command()
def tasks(project_root: Optional[str] = typer.Option(None, help="Project root")) -> None:
    """List recent tasks."""
    config = _load(project_root)
    store = _store(config)
    rows = store.list_tasks()
    if not rows:
        console.print("[yellow]No tasks yet.[/yellow]")
        raise typer.Exit(0)
    table = Table(title="Recent tasks", header_style="bold")
    table.add_column("ID")
    table.add_column("Mode")
    table.add_column("Status")
    table.add_column("Description")
    for r in rows:
        table.add_row(r["id"], r["mode"], r["status"], r["description"][:60])
    console.print(table)


def _router_or_dry(config: AppConfig, dry_run: bool) -> LLMRouter:
    if dry_run:
        console.print("[dim]dry-run: using echo client (no Ollama)[/dim]")
        return LLMRouter(config, dry_run=True)
    router = LLMRouter(config, dry_run=False)
    if not router.available():
        console.print(
            "[yellow]Ollama not reachable; falling back to --dry-run. "
            "Install/start Ollama for real results.[/yellow]"
        )
        return LLMRouter(config, dry_run=True)
    return router


def _print_result(result: dict) -> None:
    if result.get("blocked"):
        console.print(
            Panel(
                f"[red]Blocked:[/red] {result['reason']}\n\n"
                f"[bold]Remediation:[/bold] {result.get('remediation', '')}",
                title="Delivery blocked by hook",
            )
        )
        return
    console.print(Panel.fit("[green]Task complete[/green]", title="Delivery"))
    console.print(f"[bold]Summary:[/bold] {result.get('summary', '')}")
    console.print(f"Files created: {result.get('files_created', [])}")
    console.print(f"Files modified: {result.get('files_modified', [])}")
    console.print(f"Artifacts: {result.get('artifacts', {})}")
    console.print(f"Tests exit code: {result.get('test_exit_code')}")
    console.print(f"Review verdict: {result.get('review_verdict')}")


if __name__ == "__main__":
    app()
