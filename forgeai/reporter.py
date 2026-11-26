"""
ForgeAI Reporter — Honest quality report generator.

Produces per-iteration scorecards, change logs, and honest failure
analysis.  Outputs Markdown report + JSON scorecard with
visualization-ready data.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Shared model imports (with local fallbacks)
# ---------------------------------------------------------------------------
try:
    from forgeai.models import (  # type: ignore[import-untyped]
        ScoreCard,
        IterationLog,
        JudgeResult,
        QualityReport,
    )
except ImportError:
    # TODO: Remove once forgeai.models is available from core-engine worker.

    class JudgeResult(BaseModel):  # type: ignore[no-redef]
        case_id: str
        scores: dict[str, float] = Field(default_factory=dict)
        reasoning: str = ""
        failure_category: str | None = None
        passed: bool = False

    class ScoreCard(BaseModel):  # type: ignore[no-redef]
        total_cases: int = 0
        total_passed: int = 0
        pass_rate: float = 0.0
        by_category: dict[str, dict[str, float]] = Field(default_factory=dict)
        by_dimension: dict[str, float] = Field(default_factory=dict)
        generated_at: str = ""

    class IterationLog(BaseModel):  # type: ignore[no-redef]
        iteration: int
        changes: list[str] = Field(default_factory=list)
        reasons: list[str] = Field(default_factory=list)
        failures_addressed: list[str] = Field(default_factory=list)
        score_before: float = 0.0
        score_after: float = 0.0
        scorecard: ScoreCard | None = None  # type: ignore[valid-type]
        timestamp: str = Field(
            default_factory=lambda: datetime.now(timezone.utc).isoformat()
        )

    class QualityReport(BaseModel):  # type: ignore[no-redef]
        """Complete quality report for an agent."""

        report_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
        generated_at: str = Field(
            default_factory=lambda: datetime.now(timezone.utc).isoformat()
        )
        final_scorecard: ScoreCard | None = None  # type: ignore[valid-type]
        iteration_logs: list[IterationLog] = Field(default_factory=list)  # type: ignore[valid-type]
        remaining_failures: list[dict[str, Any]] = Field(default_factory=list)
        markdown: str = ""
        json_data: dict[str, Any] = Field(default_factory=dict)


# ═══════════════════════════════════════════════════════════════════════════
# Markdown report generation
# ═══════════════════════════════════════════════════════════════════════════


def _format_percentage(value: float) -> str:
    """Format a 0.0–1.0 value as a percentage string."""
    return f"{value * 100:.1f}%"


def _pass_emoji(rate: float) -> str:
    """Return an emoji indicator for a pass rate."""
    if rate >= 0.9:
        return "🟢"
    elif rate >= 0.7:
        return "🟡"
    elif rate >= 0.5:
        return "🟠"
    return "🔴"


def _build_scorecard_table(scorecard: ScoreCard) -> str:
    """Build a Markdown table summarising a ScoreCard.

    Args:
        scorecard: The ScoreCard to format.

    Returns:
        Markdown table string.
    """
    lines = [
        "| Metric | Value |",
        "|--------|-------|",
        f"| Total Cases | {scorecard.total_cases} |",
        f"| Passed | {scorecard.total_passed} |",
        f"| Pass Rate | {_pass_emoji(scorecard.pass_rate)} {_format_percentage(scorecard.pass_rate)} |",
    ]

    if scorecard.by_dimension:
        lines.append("")
        lines.append("**Per-dimension averages:**")
        lines.append("")
        lines.append("| Dimension | Score |")
        lines.append("|-----------|-------|")
        for dim, val in scorecard.by_dimension.items():
            lines.append(f"| {dim} | {_format_percentage(val)} |")

    if scorecard.by_category:
        lines.append("")
        lines.append("**Per-category breakdown:**")
        lines.append("")
        lines.append("| Category | Total | Passed | Pass Rate | Grounded | Factual | Refusal |")
        lines.append("|----------|-------|--------|-----------|----------|---------|---------|")
        for cat, stats in scorecard.by_category.items():
            lines.append(
                f"| {cat} "
                f"| {int(stats.get('total', 0))} "
                f"| {int(stats.get('passed', 0))} "
                f"| {_format_percentage(stats.get('pass_rate', 0.0))} "
                f"| {_format_percentage(stats.get('grounded', 0.0))} "
                f"| {_format_percentage(stats.get('factual', 0.0))} "
                f"| {_format_percentage(stats.get('refusal_correct', 0.0))} |"
            )

    return "\n".join(lines)


def _build_iteration_section(log: IterationLog) -> str:
    """Build a Markdown section for one optimizer iteration.

    Args:
        log: The IterationLog entry.

    Returns:
        Markdown string.
    """
    lines = [
        f"### Iteration {log.iteration}",
        "",
        f"**Score:** {_format_percentage(log.score_before)} → {_format_percentage(log.score_after)}",
        "",
    ]

    if log.changes:
        lines.append("**Changes applied:**")
        for change in log.changes:
            lines.append(f"- {change}")
        lines.append("")

    if log.reasons:
        lines.append("**Reasons:**")
        for reason in log.reasons:
            lines.append(f"- {reason}")
        lines.append("")

    if log.failures_addressed:
        lines.append(f"**Cases addressed:** {len(log.failures_addressed)}")
        lines.append("")

    if log.scorecard:
        lines.append("**Scorecard after this iteration:**")
        lines.append("")
        lines.append(_build_scorecard_table(log.scorecard))
        lines.append("")

    return "\n".join(lines)


def _build_failure_analysis(
    remaining_failures: list[dict[str, Any]],
) -> str:
    """Build an honest failure analysis section.

    This is the heart of honest reporting: explain what still fails
    and why fixing it is non-trivial.

    Args:
        remaining_failures: List of dicts with keys case_id, question,
                            category, failure_category, scores, reasoning.

    Returns:
        Markdown string.
    """
    if not remaining_failures:
        return (
            "> ⚠️ **All cases passed.** This may indicate the eval set is too easy\n"
            "> or the judge is too lenient. Consider adding harder edge cases.\n"
        )

    lines = [
        "## Remaining Failures — Honest Analysis",
        "",
        f"**{len(remaining_failures)} case(s) still fail.** Here is why:",
        "",
    ]

    # Group by failure category
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for f in remaining_failures:
        cat = f.get("failure_category", "unknown") or "unknown"
        by_cat.setdefault(cat, []).append(f)

    for cat, failures in sorted(by_cat.items()):
        lines.append(f"### {cat} ({len(failures)} cases)")
        lines.append("")

        # Explain why this category is hard to fix
        explanations: dict[str, str] = {
            "retrieval_miss": (
                "The retrieval system cannot find the right document chunk. "
                "This may be due to vocabulary mismatch between the question and "
                "the document, or the relevant information spanning multiple chunks. "
                "Possible improvements: better chunking strategy, hybrid search "
                "(keyword + semantic), or query expansion."
            ),
            "hallucination": (
                "The agent fabricated facts not present in the source documents. "
                "This is an inherent LLM tendency that cannot be fully eliminated. "
                "Mitigations: stricter grounding prompts, citation requirements, "
                "or post-hoc fact verification against retrieved chunks."
            ),
            "prompt_defect": (
                "The system prompt instructions are ambiguous or incomplete for "
                "these cases. Further prompt engineering may help, but some cases "
                "may require architectural changes (e.g., multi-turn clarification)."
            ),
            "wrong_refusal": (
                "The agent is too conservative and refuses questions it should "
                "answer. The refusal rules are either too broad or the agent "
                "misinterprets scope boundaries. Needs careful refusal calibration."
            ),
            "unknown": (
                "These failures don't fit neatly into a single category. They may "
                "involve compound issues or represent genuine ambiguity in the "
                "evaluation criteria."
            ),
        }

        lines.append(f"> {explanations.get(cat, explanations['unknown'])}")
        lines.append("")

        # Show top 3 examples
        for f in failures[:3]:
            lines.append(f"- **Q:** {f.get('question', 'N/A')}")
            scores = f.get("scores", {})
            score_str = ", ".join(f"{k}={v:.2f}" for k, v in scores.items())
            lines.append(f"  - Scores: {score_str}")
            reasoning = f.get("reasoning", "")
            if reasoning:
                lines.append(f"  - Judge: {reasoning[:200]}{'…' if len(reasoning) > 200 else ''}")
            lines.append("")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# Visualization-ready data
# ═══════════════════════════════════════════════════════════════════════════


def _build_viz_data(
    iteration_logs: list[IterationLog],
    remaining_failures: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build visualization-ready data for optional Streamlit UI.

    Args:
        iteration_logs: List of iteration log entries.
        remaining_failures: List of remaining failure dicts.

    Returns:
        Dictionary suitable for JSON serialization and charting.
    """
    # Score progression over iterations
    score_progression = []
    for log in iteration_logs:
        entry: dict[str, Any] = {
            "iteration": log.iteration,
            "score_before": log.score_before,
            "score_after": log.score_after,
        }
        if log.scorecard:
            entry["by_dimension"] = log.scorecard.by_dimension
            entry["by_category"] = {
                cat: stats.get("pass_rate", 0.0)
                for cat, stats in log.scorecard.by_category.items()
            }
        score_progression.append(entry)

    # Failure distribution
    failure_distribution: dict[str, int] = {}
    for f in remaining_failures:
        cat = f.get("failure_category", "unknown") or "unknown"
        failure_distribution[cat] = failure_distribution.get(cat, 0) + 1

    # Changes timeline
    changes_timeline = [
        {
            "iteration": log.iteration,
            "changes": log.changes,
            "cases_addressed": len(log.failures_addressed),
        }
        for log in iteration_logs
    ]

    return {
        "score_progression": score_progression,
        "failure_distribution": failure_distribution,
        "changes_timeline": changes_timeline,
        "total_iterations": len(iteration_logs),
        "final_pass_rate": (
            iteration_logs[-1].score_after if iteration_logs else 0.0
        ),
    }


# ═══════════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════════


def generate_report(
    iteration_logs: list[IterationLog],
    final_results: list[JudgeResult] | None = None,
    final_scorecard: ScoreCard | None = None,
    agent_name: str = "ForgeAI Agent",
) -> QualityReport:
    """Generate a complete quality report.

    Produces both a Markdown report and a JSON scorecard with
    visualization-ready data.

    Args:
        iteration_logs: All iteration logs from the optimizer loop.
        final_results: Optional list of JudgeResults from the final evaluation.
        final_scorecard: Optional final ScoreCard (taken from last log if absent).
        agent_name: Name of the agent being evaluated.

    Returns:
        QualityReport with markdown and json_data fields populated.
    """
    # Determine final scorecard
    if final_scorecard is None and iteration_logs:
        final_scorecard = iteration_logs[-1].scorecard

    if final_scorecard is None:
        final_scorecard = ScoreCard()

    # Collect remaining failures
    remaining_failures: list[dict[str, Any]] = []
    if final_results:
        for r in final_results:
            if not r.passed:
                remaining_failures.append({
                    "case_id": r.case_id,
                    "question": "",  # Caller should enrich if needed
                    "category": "",
                    "failure_category": r.failure_category,
                    "scores": r.scores,
                    "reasoning": r.reasoning,
                })

    # ── Build Markdown ───────────────────────────────────────────────
    md_parts: list[str] = [
        f"# Quality Report: {agent_name}",
        "",
        f"*Generated at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}*",
        "",
        "---",
        "",
        "## Final Scorecard",
        "",
        _build_scorecard_table(final_scorecard),
        "",
        "---",
        "",
        "## Optimization Journey",
        "",
        f"The optimizer ran **{len(iteration_logs)} iteration(s)**.",
        "",
    ]

    for log in iteration_logs:
        md_parts.append(_build_iteration_section(log))
        md_parts.append("---")
        md_parts.append("")

    md_parts.append(_build_failure_analysis(remaining_failures))
    md_parts.append("")
    md_parts.append("---")
    md_parts.append("")

    # Honesty note
    md_parts.extend([
        "## Methodology Notes",
        "",
        "- **LLM-as-judge** with bias defenses: position randomization, "
        "verbosity normalization, separate judge persona.",
        "- **Deterministic checks** blended with LLM scores (40% weight) "
        "for keyword fact matching and citation detection.",
        "- **Failure classification** drives targeted fixes: retrieval "
        "parameters, prompt patches, grounding constraints, refusal "
        "calibration.",
        "- Scores below 100% are expected and honest. Perfect scores "
        "should be treated with suspicion.",
        "",
    ])

    markdown = "\n".join(md_parts)

    # ── Build JSON data ──────────────────────────────────────────────
    viz_data = _build_viz_data(iteration_logs, remaining_failures)

    json_data: dict[str, Any] = {
        "agent_name": agent_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "final_scorecard": final_scorecard.model_dump(),
        "iterations": [log.model_dump() for log in iteration_logs],
        "remaining_failures": remaining_failures,
        "visualization": viz_data,
    }

    return QualityReport(
        final_scorecard=final_scorecard,
        iteration_logs=iteration_logs,
        remaining_failures=remaining_failures,
        markdown=markdown,
        json_data=json_data,
    )


def generate_report_enriched(
    iteration_logs: list[IterationLog],
    final_results: list[JudgeResult],
    final_scorecard: ScoreCard,
    eval_cases: list[Any],
    agent_name: str = "ForgeAI Agent",
) -> QualityReport:
    """Generate a report with failure details enriched from eval cases.

    Like `generate_report`, but cross-references failed results with
    their EvalCase to include question text and category in the
    failure analysis.

    Args:
        iteration_logs: All iteration logs from the optimizer loop.
        final_results: JudgeResults from the final evaluation.
        final_scorecard: Final ScoreCard.
        eval_cases: List of EvalCase objects (or any object with id,
                    question, category attributes).
        agent_name: Name of the agent being evaluated.

    Returns:
        QualityReport with enriched failure details.
    """
    case_map = {c.id: c for c in eval_cases}

    remaining_failures: list[dict[str, Any]] = []
    for r in final_results:
        if not r.passed:
            case = case_map.get(r.case_id)
            remaining_failures.append({
                "case_id": r.case_id,
                "question": getattr(case, "question", "N/A") if case else "N/A",
                "category": getattr(case, "category", "N/A") if case else "N/A",
                "failure_category": r.failure_category,
                "scores": r.scores,
                "reasoning": r.reasoning,
            })

    # Determine final scorecard
    sc = final_scorecard or (
        iteration_logs[-1].scorecard if iteration_logs else ScoreCard()
    )

    # Build Markdown
    md_parts: list[str] = [
        f"# Quality Report: {agent_name}",
        "",
        f"*Generated at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}*",
        "",
        "---",
        "",
        "## Final Scorecard",
        "",
        _build_scorecard_table(sc),
        "",
        "---",
        "",
        "## Optimization Journey",
        "",
        f"The optimizer ran **{len(iteration_logs)} iteration(s)**.",
        "",
    ]

    for log in iteration_logs:
        md_parts.append(_build_iteration_section(log))
        md_parts.append("---")
        md_parts.append("")

    md_parts.append(_build_failure_analysis(remaining_failures))
    md_parts.append("")
    md_parts.append("---")
    md_parts.append("")
    md_parts.extend([
        "## Methodology Notes",
        "",
        "- **LLM-as-judge** with bias defenses: position randomization, "
        "verbosity normalization, separate judge persona.",
        "- **Deterministic checks** blended with LLM scores (40% weight) "
        "for keyword fact matching and citation detection.",
        "- **Failure classification** drives targeted fixes: retrieval "
        "parameters, prompt patches, grounding constraints, refusal "
        "calibration.",
        "- Scores below 100% are expected and honest. Perfect scores "
        "should be treated with suspicion.",
        "",
    ])

    markdown = "\n".join(md_parts)

    viz_data = _build_viz_data(iteration_logs, remaining_failures)

    json_data: dict[str, Any] = {
        "agent_name": agent_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "final_scorecard": sc.model_dump(),
        "iterations": [log.model_dump() for log in iteration_logs],
        "remaining_failures": remaining_failures,
        "visualization": viz_data,
    }

    return QualityReport(
        final_scorecard=sc,
        iteration_logs=iteration_logs,
        remaining_failures=remaining_failures,
        markdown=markdown,
        json_data=json_data,
    )


def save_report(
    report: QualityReport,
    output_dir: str | Path,
    prefix: str = "quality_report",
) -> tuple[Path, Path]:
    """Save the report as Markdown and JSON files.

    Args:
        report: The QualityReport to save.
        output_dir: Directory to write files into.
        prefix: Filename prefix.

    Returns:
        Tuple of (markdown_path, json_path).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    md_path = output_dir / f"{prefix}.md"
    json_path = output_dir / f"{prefix}.json"

    md_path.write_text(report.markdown, encoding="utf-8")
    json_path.write_text(
        json.dumps(report.json_data, indent=2, default=str),
        encoding="utf-8",
    )

    return md_path, json_path
