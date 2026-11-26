"""
ForgeAI – Groundability Guard.

Before generating an agent we verify that the document corpus actually
*supports* each must-answer topic.  This prevents shipping an agent that
confidently hallucinates because the docs have no relevant content.

Two-stage check per topic:
  1. **Keyword overlap** — fast heuristic that tokenises the topic into
     keywords and counts how many appear in each chunk.
  2. **LLM verification** — for borderline cases, ask the LLM whether
     the chunk genuinely answers the topic.
"""

from __future__ import annotations

import re
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from forgeai.llm import llm_json_call
from forgeai.models import (
    CoverageEntry,
    Document,
    GroundabilityReport,
    Requirements,
)

console = Console(stderr=True)

# ── Prompt templates ──────────────────────────────────────

_VERIFY_SYSTEM = """\
You are a document-grounding verifier.  Given a TOPIC and a CHUNK of text,
decide whether the chunk contains information that could be used to
answer questions about the topic.

Respond with ONLY a JSON object:
{{
  "relevant": true or false,
  "confidence": 0.0 to 1.0,
  "reason": "one-sentence explanation"
}}
"""

_VERIFY_USER = """\
## Topic
{topic}

## Document Chunk (from {doc_name})
{chunk_text}

Is this chunk relevant to the topic?
"""

# ── Keyword heuristic ────────────────────────────────────

_STOPWORDS = frozenset(
    "a an the is are was were be been being have has had do does did "
    "will would shall should may might can could and or but not for to "
    "of in on at by from with about into through during before after "
    "above below between under over up down out off then than that this "
    "these those it its i me my we our they them their he she him her "
    "what which who whom how when where why all each every any some no".split()
)


def _extract_keywords(text: str) -> set[str]:
    """Extract meaningful lowercase keywords from text."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 2}


def _keyword_overlap_score(topic_keywords: set[str], chunk_text: str) -> float:
    """Return the fraction of topic keywords found in the chunk."""
    if not topic_keywords:
        return 0.0
    chunk_lower = chunk_text.lower()
    hits = sum(1 for kw in topic_keywords if kw in chunk_lower)
    return hits / len(topic_keywords)


# ── LLM verification ─────────────────────────────────────

def _llm_verify_chunk(
    topic: str,
    chunk_text: str,
    doc_name: str,
) -> tuple[bool, float]:
    """Ask the LLM whether *chunk_text* is relevant to *topic*.

    Returns
    -------
    tuple[bool, float]
        (is_relevant, confidence)
    """
    try:
        result = llm_json_call(
            _VERIFY_SYSTEM,
            _VERIFY_USER.format(
                topic=topic,
                doc_name=doc_name,
                chunk_text=chunk_text[:2000],  # cap context
            ),
            temperature=0.1,
            max_tokens=256,
        )
        return (
            bool(result.get("relevant", False)),
            float(result.get("confidence", 0.0)),
        )
    except Exception:
        return False, 0.0


# ── Core logic ────────────────────────────────────────────

_KEYWORD_THRESHOLD = 0.3   # minimum keyword overlap to consider a chunk
_LLM_VERIFY_TOP_K = 3      # how many candidate chunks to LLM-verify


def check_topic_coverage(
    topic: str,
    documents: list[Document],
    *,
    use_llm: bool = True,
) -> CoverageEntry:
    """Check whether any document chunk supports a given topic.

    Parameters
    ----------
    topic : str
        A must-answer topic from the Requirements.
    documents : list[Document]
        The loaded document corpus.
    use_llm : bool
        If *True*, borderline chunks are verified by the LLM. Set
        *False* for a fast keyword-only pass.

    Returns
    -------
    CoverageEntry
        Coverage status for this topic.
    """
    topic_keywords = _extract_keywords(topic)

    # Collect (score, chunk_index, doc_name, chunk_text) tuples
    candidates: list[tuple[float, int, str, str]] = []

    for doc in documents:
        for chunk in doc.chunks:
            score = _keyword_overlap_score(topic_keywords, chunk.text)
            if score >= _KEYWORD_THRESHOLD:
                candidates.append((score, chunk.index, doc.name, chunk.text))

    # Sort by keyword overlap descending
    candidates.sort(key=lambda c: c[0], reverse=True)

    if not candidates:
        return CoverageEntry(
            topic=topic,
            is_covered=False,
            supporting_chunks=[],
            confidence=0.0,
            notes="No document chunks matched any keywords for this topic.",
        )

    # Optionally LLM-verify top candidates
    supporting_indices: list[int] = []
    best_confidence = 0.0
    notes_parts: list[str] = []

    if use_llm:
        for score, chunk_idx, doc_name, chunk_text in candidates[:_LLM_VERIFY_TOP_K]:
            relevant, conf = _llm_verify_chunk(topic, chunk_text, doc_name)
            if relevant:
                supporting_indices.append(chunk_idx)
                best_confidence = max(best_confidence, conf)
                notes_parts.append(f"Chunk {chunk_idx} in {doc_name} verified (conf={conf:.2f})")
            else:
                notes_parts.append(f"Chunk {chunk_idx} in {doc_name} rejected by LLM")
    else:
        # Keyword-only mode: treat top candidates as supporting
        for score, chunk_idx, doc_name, _ in candidates[:_LLM_VERIFY_TOP_K]:
            supporting_indices.append(chunk_idx)
            best_confidence = max(best_confidence, score)
            notes_parts.append(f"Chunk {chunk_idx} in {doc_name} keyword-matched (score={score:.2f})")

    is_covered = len(supporting_indices) > 0

    return CoverageEntry(
        topic=topic,
        is_covered=is_covered,
        supporting_chunks=supporting_indices,
        confidence=best_confidence,
        notes="; ".join(notes_parts) if notes_parts else "",
    )


def run_groundability_check(
    requirements: Requirements,
    documents: list[Document],
    *,
    use_llm: bool = True,
) -> GroundabilityReport:
    """Check document coverage for all must-answer topics.

    Parameters
    ----------
    requirements : Requirements
        The agent's requirements (specifically ``must_answer_topics``).
    documents : list[Document]
        The loaded document corpus.
    use_llm : bool
        Whether to use LLM verification for borderline chunks.

    Returns
    -------
    GroundabilityReport
        A report detailing coverage and gaps.
    """
    console.print(Panel(
        f"Checking groundability for {len(requirements.must_answer_topics)} topic(s) "
        f"across {len(documents)} document(s)…",
        title="🔍 Groundability Guard",
        border_style="yellow",
    ))

    if not requirements.must_answer_topics:
        console.print("[yellow]No must-answer topics defined — skipping groundability check.[/]")
        return GroundabilityReport(
            coverage_map=[],
            warnings=["No must-answer topics were defined in the requirements."],
            overall_coverage=1.0,
        )

    if not documents:
        console.print("[red]No documents loaded — all topics will be flagged as uncovered.[/]")
        entries = [
            CoverageEntry(
                topic=topic,
                is_covered=False,
                confidence=0.0,
                notes="No documents available.",
            )
            for topic in requirements.must_answer_topics
        ]
        return GroundabilityReport(
            coverage_map=entries,
            warnings=[f"⚠ No documents provided. Topic '{e.topic}' is ungrounded." for e in entries],
            overall_coverage=0.0,
        )

    coverage_map: list[CoverageEntry] = []
    for topic in requirements.must_answer_topics:
        console.print(f"  Checking: [cyan]{topic}[/]")
        entry = check_topic_coverage(topic, documents, use_llm=use_llm)
        coverage_map.append(entry)

    # Compute overall coverage
    covered_count = sum(1 for e in coverage_map if e.is_covered)
    overall = covered_count / len(coverage_map) if coverage_map else 0.0

    # Build warnings
    warnings: list[str] = []
    for entry in coverage_map:
        if not entry.is_covered:
            warnings.append(
                f"⚠ Topic '{entry.topic}' has NO supporting document content. "
                f"The agent may hallucinate on this topic."
            )
        elif entry.confidence < 0.5:
            warnings.append(
                f"⚡ Topic '{entry.topic}' has weak coverage (confidence={entry.confidence:.2f}). "
                f"Consider adding more relevant documents."
            )

    report = GroundabilityReport(
        coverage_map=coverage_map,
        warnings=warnings,
        overall_coverage=overall,
    )

    # Display results
    table = Table(title="Groundability Results", show_lines=True)
    table.add_column("Topic", style="cyan")
    table.add_column("Covered", justify="center")
    table.add_column("Confidence", justify="center")
    table.add_column("Notes")

    for entry in coverage_map:
        status = "[green]✓[/]" if entry.is_covered else "[red]✗[/]"
        conf = f"{entry.confidence:.0%}"
        table.add_row(entry.topic, status, conf, entry.notes[:80])

    console.print(table)
    console.print(f"\n[bold]Overall coverage:[/] {overall:.0%}")

    if warnings:
        console.print(Panel(
            "\n".join(warnings),
            title="⚠ Warnings",
            border_style="red" if overall < 0.5 else "yellow",
        ))

    return report


# Backwards-compatible alias
check_groundability = run_groundability_check
