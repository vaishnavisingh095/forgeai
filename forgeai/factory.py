"""
ForgeAI – Main orchestrator / factory pipeline.

Takes a brief + document folder → produces a fully evaluated agent:
    intake → groundability → generate → eval → judge → optimise → report

All artifacts are saved to output_dir.
"""

from __future__ import annotations

import json
import logging
import os
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.rule import Rule
from rich.table import Table
from rich.markdown import Markdown

from forgeai.models import (
    AgentDefinition,
    IterationLog,
    QualityReport,
    Requirements,
    ScoreCard,
)

logger = logging.getLogger(__name__)
console = Console()


# ═══════════════════════════════════════════════════════════════
#  Pipeline stages — each returns its result or raises
# ═══════════════════════════════════════════════════════════════

def _stage_intake(brief: str, doc_folder: str, interactive: bool) -> Requirements:
    """Run the intake interviewer."""
    from forgeai.intake_interviewer import run_intake

    console.print(Rule("[bold]Stage 1 · Intake Interview[/bold]"))
    return run_intake(brief=brief, document_folder=doc_folder, auto=not interactive)


def _stage_groundability(requirements: Requirements, doc_folder: str):
    """Check document coverage for the requirements."""
    from forgeai.groundability_guard import run_groundability_check
    from forgeai.document_loader import load_documents

    console.print(Rule("[bold]Stage 2 · Groundability Check[/bold]"))
    documents = load_documents(doc_folder)
    return run_groundability_check(requirements=requirements, documents=documents)


def _stage_generate(requirements, groundability_report, doc_folder: str) -> AgentDefinition:
    """Generate the agent definition."""
    from forgeai.agent_generator import generate_agent
    from forgeai.document_loader import load_documents

    console.print(Rule("[bold]Stage 3 · Agent Generation[/bold]"))
    documents = load_documents(doc_folder)
    return generate_agent(
        requirements=requirements,
        documents=documents,
        groundability=groundability_report,
    )


def _stage_eval(agent_def: AgentDefinition, doc_folder: str):
    """Generate evaluation test cases."""
    import asyncio
    from forgeai.eval_generator import generate_eval_set
    from forgeai.document_loader import load_folder

    console.print(Rule("[bold]Stage 4 · Eval Set Generation[/bold]"))
    documents = load_folder(doc_folder)
    doc_dicts = [
        {
            "name": d.name,
            "chunks": [{"doc_name": d.name, "text": c.text} for c in d.chunks],
        }
        for d in documents
    ]
    return asyncio.run(generate_eval_set(documents=doc_dicts, min_cases=20))


def _make_async_agent_factory(doc_folder: str):
    """Create an async factory (AgentDefinition) -> async (question) -> answer."""
    import asyncio
    from forgeai.runner import AgentRunner, build_retrieval

    async def _factory(agent_def: AgentDefinition):
        retrieval = build_retrieval(doc_folder, agent_def)
        runner = AgentRunner(definition=agent_def, retrieval=retrieval, verbose=False)

        async def _ask(question: str) -> str:
            return await asyncio.to_thread(runner.answer, question)

        return _ask

    return _factory


# ═══════════════════════════════════════════════════════════════
#  Artifact saving
# ═══════════════════════════════════════════════════════════════

def _save_json(data: Any, path: Path) -> None:
    """Serialise *data* to JSON at *path*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(data, "model_dump"):
        payload = data.model_dump(mode="json")
    elif hasattr(data, "dict"):
        payload = data.dict()
    else:
        payload = data
    with open(path, "w") as f:
        json.dump(payload, f, indent=2, default=str)
    console.print(f"  💾 Saved [cyan]{path}[/cyan]")


def _save_text(text: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    console.print(f"  💾 Saved [cyan]{path}[/cyan]")


# ═══════════════════════════════════════════════════════════════
#  Report generation
# ═══════════════════════════════════════════════════════════════

def _generate_report(
    requirements: Requirements | None,
    agent_def: AgentDefinition | None,
    score_card: ScoreCard | None,
    quality_report: QualityReport | None,
    groundability_report=None,
    errors: list[str] | None = None,
) -> str:
    """Build a human-readable Markdown report."""
    lines = [
        "# 🏭 ForgeAI Factory Report",
        "",
        f"**Generated at:** {datetime.utcnow().isoformat()}",
        "",
    ]

    if errors:
        lines.append("## ⚠️ Errors")
        for err in errors:
            lines.append(f"- {err}")
        lines.append("")

    if requirements:
        lines.append("## 📋 Requirements")
        lines.append(f"- **Scope:** {requirements.scope}")
        lines.append(f"- **Audience:** {requirements.audience}")
        lines.append(f"- **Tone:** {requirements.tone}")
        lines.append(f"- **Must-answer topics:** {', '.join(requirements.must_answer_topics)}")
        lines.append(f"- **Must-refuse topics:** {', '.join(requirements.must_refuse_topics)}")
        lines.append(f"- **Tools needed:** {', '.join(requirements.tools_needed)}")
        lines.append("")

    if groundability_report:
        lines.append("## 🔍 Groundability")
        lines.append(f"- **Overall coverage:** {groundability_report.overall_coverage:.0%}")
        if groundability_report.warnings:
            lines.append("- **Warnings:**")
            for w in groundability_report.warnings:
                lines.append(f"  - {w}")
        lines.append("")

    if agent_def:
        lines.append("## 🤖 Agent Definition")
        lines.append(f"- **Name:** {agent_def.name}")
        lines.append(f"- **System prompt length:** {len(agent_def.system_prompt)} chars")
        lines.append(f"- **Tools:** {', '.join(t.name for t in agent_def.tools) or 'none'}")
        lines.append(f"- **Retrieval top_k:** {agent_def.retrieval_config.top_k}")
        lines.append(f"- **Citation required:** {agent_def.output_contract.citation_required}")
        lines.append("")

    if score_card:
        lines.append("## 📊 Final Score Card")
        lines.append(f"- **Total cases:** {score_card.total_cases}")
        lines.append(f"- **Passed:** {score_card.passed}")
        lines.append(f"- **Failed:** {score_card.failed}")
        lines.append(f"- **Average score:** {score_card.average_score:.2f}")
        if score_card.by_tag:
            lines.append("- **Scores by tag:**")
            for tag, s in score_card.by_tag.items():
                lines.append(f"  - {tag}: {s:.2f}")
        lines.append("")

    if quality_report:
        lines.append("## 📈 Quality Trajectory")
        for it_log in quality_report.iterations:
            lines.append(
                f"- Iteration {it_log.iteration}: "
                f"avg={it_log.score_card.average_score:.2f}, "
                f"passed={it_log.score_card.passed}/{it_log.score_card.total_cases}"
            )
            if it_log.changes_made:
                for c in it_log.changes_made:
                    lines.append(f"  - {c}")
        lines.append(f"\n**Final score:** {quality_report.final_score:.2f}")
        lines.append(f"\n{quality_report.summary}")

    lines.append("\n---\n*Report generated by ForgeAI v0.1.0*")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
#  Main factory pipeline
# ═══════════════════════════════════════════════════════════════

def run_factory(
    brief: str,
    doc_folder: str,
    interactive: bool = True,
    output_dir: str = "output",
    max_iterations: int = 3,
) -> dict[str, Any]:
    """Run the full ForgeAI factory pipeline.

    Args:
        brief: The user's plain-text brief describing the desired agent.
        doc_folder: Path to folder containing source documents.
        interactive: Whether to run the intake interview interactively.
        output_dir: Where to save all pipeline artifacts.
        max_iterations: Maximum optimisation iterations.

    Returns:
        A dict summarising what was produced and any errors.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    iterations_dir = out / "iteration_logs"
    iterations_dir.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    requirements = None
    groundability_report = None
    agent_def = None
    eval_set = None
    score_card = None
    quality_report = None

    console.print()
    console.print(
        Panel.fit(
            "[bold green]🏭 ForgeAI Factory Pipeline[/bold green]\n"
            f"[dim]Brief:[/dim] {brief[:120]}{'…' if len(brief) > 120 else ''}\n"
            f"[dim]Docs:[/dim]  {doc_folder}\n"
            f"[dim]Output:[/dim] {output_dir}",
            border_style="green",
        )
    )
    console.print()

    # ── Stage 1: Intake ──────────────────────────────────────
    try:
        requirements = _stage_intake(brief, doc_folder, interactive)
        _save_json(requirements, out / "requirements.json")
        console.print("[green]✓ Intake complete[/green]\n")
    except Exception as exc:
        msg = f"Intake failed: {exc}"
        logger.error(msg, exc_info=True)
        errors.append(msg)
        console.print(f"[red]✗ {msg}[/red]\n")

    # ── Stage 2: Groundability ───────────────────────────────
    if requirements:
        try:
            groundability_report = _stage_groundability(requirements, doc_folder)
            _save_json(groundability_report, out / "groundability_report.json")
            console.print("[green]✓ Groundability check complete[/green]\n")
        except Exception as exc:
            msg = f"Groundability check failed: {exc}"
            logger.error(msg, exc_info=True)
            errors.append(msg)
            console.print(f"[red]✗ {msg}[/red]\n")

    # ── Stage 3: Agent Generation ────────────────────────────
    if requirements:
        try:
            agent_def = _stage_generate(requirements, groundability_report, doc_folder)
            _save_json(agent_def, out / "agent_definition.json")
            console.print("[green]✓ Agent generated[/green]\n")
        except Exception as exc:
            msg = f"Agent generation failed: {exc}"
            logger.error(msg, exc_info=True)
            errors.append(msg)
            console.print(f"[red]✗ {msg}[/red]\n")

    # ── Stage 4: Eval Set ────────────────────────────────────
    if agent_def:
        try:
            eval_set = _stage_eval(agent_def, doc_folder)
            _save_json(eval_set, out / "eval_set.json")
            console.print("[green]✓ Eval set generated[/green]\n")
        except Exception as exc:
            msg = f"Eval generation failed: {exc}"
            logger.error(msg, exc_info=True)
            errors.append(msg)
            console.print(f"[red]✗ {msg}[/red]\n")

    # ── Stage 5+6: Judge & Optimise loop ─────────────────────
    iteration_logs: list[IterationLog] = []
    final_results = []

    if agent_def and eval_set:
        import asyncio
        from forgeai.optimizer_loop import run_optimizer_loop
        from forgeai.judge import judge_eval_set

        console.print(Rule("[bold]Stage 5 & 6 · Judge + Critic-Optimizer Loop[/bold]"))
        agent_factory = _make_async_agent_factory(doc_folder)

        def _on_iter(log: IterationLog) -> None:
            _save_json(log, iterations_dir / f"iteration_{log.iteration}.json")
            sc = log.scorecard
            if sc:
                table = Table(title=f"Iteration {log.iteration} Scores")
                table.add_column("Metric", style="cyan")
                table.add_column("Value", style="green")
                table.add_row("Total Cases", str(sc.total_cases))
                table.add_row("Passed", str(sc.total_passed))
                table.add_row("Pass Rate", f"{sc.pass_rate * 100:.1f}%")
                console.print(table)
                console.print()

        try:
            agent_def, iteration_logs = asyncio.run(
                run_optimizer_loop(
                    agent_def=agent_def,
                    eval_set=eval_set,
                    agent_factory=agent_factory,
                    max_iterations=max_iterations,
                    on_iteration=_on_iter,
                )
            )
            _save_json(agent_def, out / "agent_definition.json")
            if iteration_logs and iteration_logs[-1].scorecard:
                score_card = iteration_logs[-1].scorecard
                _save_json(score_card, out / "scorecard.json")

            # Run final evaluation pass to capture per-case results for honest reporting
            async def _final_eval():
                fn = await agent_factory(agent_def)
                return await judge_eval_set(eval_set.cases, fn)

            final_results, score_card = asyncio.run(_final_eval())
            _save_json(score_card, out / "scorecard.json")
            console.print(
                f"[bold green]✓ Optimisation complete — final pass rate: "
                f"{score_card.pass_rate * 100:.1f}%[/bold green]\n"
            )
        except Exception as exc:
            msg = f"Judge/Optimiser loop failed: {exc}"
            logger.error(msg, exc_info=True)
            errors.append(msg)
            console.print(f"[red]✗ {msg}[/red]\n")

    # ── Build quality report ─────────────────────────────────
    console.print(Rule("[bold]📝 Final Report[/bold]"))
    if score_card and eval_set:
        from forgeai.reporter import generate_report_enriched, save_report

        quality_report = generate_report_enriched(
            iteration_logs=iteration_logs,
            final_results=final_results,
            final_scorecard=score_card,
            eval_cases=eval_set.cases,
            agent_name=agent_def.name if agent_def else "ForgeAI Agent",
        )
        save_report(quality_report, str(out), prefix="quality_report")
        _save_text(quality_report.markdown, out / "report.md")
        report_md = quality_report.markdown
    else:
        quality_report = QualityReport(
            iteration_logs=iteration_logs,
            final_scorecard=score_card,
        )
        _save_json(quality_report, out / "quality_report.json")
        report_md = "# ForgeAI Quality Report\n\nPipeline did not reach the judgement stage."
        if errors:
            report_md += "\n\n## Errors\n" + "\n".join(f"- {e}" for e in errors)
        _save_text(report_md, out / "report.md")

    console.print(Markdown(report_md))

    return {
        "output_dir": str(out),
        "requirements": requirements,
        "agent_definition": agent_def,
        "score_card": score_card,
        "quality_report": quality_report,
        "errors": errors,
    }
