#!/usr/bin/env python3
"""
ForgeAI – CLI entry point.

Usage:
    python main.py factory --brief "..." --docs ./docs/ [--interactive] [--output ./output]
    python main.py chat --agent ./output/agent_definition.json --docs ./docs/
    python main.py demo --run demo1|demo2|both
"""

from __future__ import annotations

import os
import sys

import click
from rich.console import Console

console = Console()


@click.group()
def cli():
    """🏭 ForgeAI — Automated Agent Factory"""
    pass


# ── factory ───────────────────────────────────────────────────

@cli.command()
@click.option("--brief", "-b", required=True, help="Plain-text brief describing the desired agent.")
@click.option("--docs", "-d", required=True, type=click.Path(exists=True), help="Path to document folder.")
@click.option("--interactive/--no-interactive", default=True, help="Run intake interview interactively.")
@click.option("--output", "-o", default="output", help="Output directory for artifacts.")
@click.option("--max-iterations", "-n", default=3, help="Max optimisation iterations.")
def factory(brief: str, docs: str, interactive: bool, output: str, max_iterations: int):
    """Run the full ForgeAI factory pipeline."""
    from forgeai.factory import run_factory

    result = run_factory(
        brief=brief,
        doc_folder=docs,
        interactive=interactive,
        output_dir=output,
        max_iterations=max_iterations,
    )

    if result["errors"]:
        console.print(f"\n[yellow]⚠️  Completed with {len(result['errors'])} error(s).[/yellow]")
        sys.exit(1)
    else:
        console.print("\n[bold green]✅ Pipeline completed successfully![/bold green]")


# ── chat ──────────────────────────────────────────────────────

@cli.command()
@click.option("--agent", "-a", required=True, type=click.Path(exists=True), help="Path to agent_definition.json.")
@click.option("--docs", "-d", required=True, type=click.Path(exists=True), help="Path to document folder.")
@click.option("--query", "-q", default=None, help="Single query (non-interactive mode).")
@click.option("--verbose", "-v", is_flag=True, help="Show tool calls and retrieval details.")
def chat(agent: str, docs: str, query: str | None, verbose: bool):
    """Chat with a generated agent."""
    from forgeai.runner import load_agent, build_retrieval, AgentRunner, run_interactive, run_single_query

    console.print("[bold]Loading agent…[/bold]")
    definition = load_agent(agent)
    retrieval = build_retrieval(docs, definition)
    runner = AgentRunner(definition=definition, retrieval=retrieval, verbose=verbose)

    if query:
        run_single_query(runner, query)
    else:
        run_interactive(runner)


# ── demo ──────────────────────────────────────────────────────

@cli.command()
@click.option(
    "--run", "demo_name",
    type=click.Choice(["demo1", "demo2", "both"], case_sensitive=False),
    default="both",
    help="Which demo to run.",
)
@click.option("--output", "-o", default=None, help="Output directory (defaults to output/<demo_name>).")
@click.option("--interactive/--no-interactive", default=False, help="Run intake interactively.")
def demo(demo_name: str, output: str | None, interactive: bool):
    """Run a demo end-to-end using bundled sample data."""
    from forgeai.factory import run_factory

    demos_dir = os.path.join(os.path.dirname(__file__), "demos")

    targets = []
    if demo_name in ("demo1", "both"):
        targets.append("demo1")
    if demo_name in ("demo2", "both"):
        targets.append("demo2")

    for name in targets:
        demo_path = os.path.join(demos_dir, name)
        brief_path = os.path.join(demo_path, "brief.txt")
        docs_path = os.path.join(demo_path, "docs")

        if not os.path.exists(brief_path):
            console.print(f"[red]Demo data not found at {demo_path}[/red]")
            continue

        with open(brief_path) as f:
            brief_text = f.read().strip()

        out = output or os.path.join("output", name)
        console.print(f"\n[bold magenta]{'═' * 60}[/bold magenta]")
        console.print(f"[bold magenta]  Running {name.upper()}: {brief_text[:80]}…[/bold magenta]")
        console.print(f"[bold magenta]{'═' * 60}[/bold magenta]\n")

        run_factory(
            brief=brief_text,
            doc_folder=docs_path,
            interactive=interactive,
            output_dir=out,
        )


if __name__ == "__main__":
    cli()
