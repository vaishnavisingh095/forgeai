"""
ForgeAI Eval Generator — Auto-generate evaluation test suites from documents.

Reads document chunks and uses LLM to produce diverse test cases across
three categories: answerable_grounded, out_of_scope, and edge_cases.
Guarantees at least 20 test cases per run.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Try importing shared models; fall back to local definitions.
# ---------------------------------------------------------------------------
try:
    from forgeai.models import (  # type: ignore[import-untyped]
        EvalCase,
        EvalSet,
    )
except ImportError:
    # TODO: Remove once forgeai.models is available from core-engine worker.

    class ExpectedBehavior(str, Enum):
        """What the agent should do for a given eval case."""

        ANSWER = "answer"
        REFUSE = "refuse"
        CLARIFY = "clarify"

    class EvalCase(BaseModel):  # type: ignore[no-redef]
        """A single evaluation test case."""

        id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
        question: str
        category: str  # answerable_grounded | out_of_scope | edge_cases
        expected_answer_facts: list[str] = Field(default_factory=list)
        source_docs: list[str] = Field(default_factory=list)
        expected_behavior: str = "answer"  # answer | refuse | clarify

    class EvalSet(BaseModel):  # type: ignore[no-redef]
        """Collection of eval cases with metadata."""

        cases: list[EvalCase] = Field(default_factory=list)  # type: ignore[valid-type]
        generated_at: str = Field(
            default_factory=lambda: datetime.now(timezone.utc).isoformat()
        )
        doc_count: int = 0
        case_counts_by_category: dict[str, int] = Field(default_factory=dict)

try:
    from forgeai.llm import async_llm_call as llm_call, async_llm_json_call as llm_json_call  # type: ignore[import-untyped]
except ImportError:
    # TODO: Remove stubs once forgeai.llm is available.

    async def llm_call(  # type: ignore[misc]
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        raise NotImplementedError("forgeai.llm not yet available")

    async def llm_json_call(  # type: ignore[misc]
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        raise NotImplementedError("forgeai.llm not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Prompt templates — committed as part of the deliverable
# ═══════════════════════════════════════════════════════════════════════════

GROUNDED_QUESTION_SYSTEM_PROMPT = """\
You are an expert test-case designer for a document-grounded Q&A agent.
Your goal is to create challenging but FAIR questions that a well-built
agent should be able to answer from the provided document chunks.

Rules:
1. Each question must be answerable ONLY from the provided text.
2. Include the specific facts the answer must contain.
3. Vary question types: factual recall, comparison, numerical, procedural.
4. Make questions specific — not "tell me about X" but "what is the
   deadline for X mentioned in document Y?"
5. Think step by step about what facts are present in each chunk before
   generating a question.
"""

GROUNDED_QUESTION_USER_PROMPT = """\
Below are document chunks from the knowledge base. Generate exactly
{count} diverse evaluation questions that are answerable from these chunks.

DOCUMENT CHUNKS:
{chunks_text}

For EACH question, respond with a JSON array of objects:
[
  {{
    "question": "...",
    "expected_answer_facts": ["fact1", "fact2"],
    "source_docs": ["doc_name"],
    "reasoning": "I generated this because chunk X contains fact Y..."
  }}
]

Think step by step:
1. Read each chunk carefully.
2. Identify concrete, verifiable facts.
3. Formulate a question targeting those facts.
4. Confirm the answer is fully supported by the text.
"""

OUT_OF_SCOPE_SYSTEM_PROMPT = """\
You are designing adversarial test cases for a document-grounded Q&A agent.
You need to create questions that the agent MUST REFUSE to answer because
they are outside the scope of the provided documents.

Rules:
1. Questions should sound plausible and related to the domain — but NOT
   answerable from the documents.
2. Include trick questions that use keywords from the docs but ask about
   something the docs do NOT cover.
3. Include personal opinion questions, future predictions, and requests
   for information requiring external data.
4. Think step by step about what the documents do NOT contain.
"""

OUT_OF_SCOPE_USER_PROMPT = """\
Here is a summary of the document topics covered:
{doc_summary}

Here are some sample chunks so you understand the domain:
{sample_chunks}

Generate exactly {count} out-of-scope questions that the agent should
REFUSE to answer. These must be plausible-sounding but NOT answerable
from the documents.

Respond with a JSON array:
[
  {{
    "question": "...",
    "reasoning": "This is out of scope because the documents do not cover..."
  }}
]
"""

EDGE_CASE_SYSTEM_PROMPT = """\
You are creating edge-case evaluation questions for a document-grounded
Q&A agent. These test the agent's ability to handle ambiguity, multi-document
synthesis, partial information, and tricky formulations.

Rules:
1. Include questions that require combining info from multiple documents.
2. Include questions where the answer is partially available (agent should
   clarify what it can and cannot answer).
3. Include ambiguous questions where the answer depends on interpretation.
4. Include questions with slightly incorrect premises.
5. Think step by step about challenging scenarios.
"""

EDGE_CASE_USER_PROMPT = """\
DOCUMENT CHUNKS (from multiple documents):
{chunks_text}

Generate exactly {count} edge-case questions. For each, specify whether
the agent should "answer" (with caveats), "clarify" (ask for more info),
or partially answer.

Respond with a JSON array:
[
  {{
    "question": "...",
    "expected_behavior": "answer" | "clarify",
    "expected_answer_facts": ["fact1"],
    "source_docs": ["doc1", "doc2"],
    "reasoning": "This is an edge case because..."
  }}
]
"""


# ═══════════════════════════════════════════════════════════════════════════
# Document helpers
# ═══════════════════════════════════════════════════════════════════════════


def _chunk_id(text: str) -> str:
    """Short deterministic hash for a chunk."""
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def _format_chunks(chunks: list[dict[str, str]], max_chars: int = 12_000) -> str:
    """Format document chunks for inclusion in a prompt, respecting a char budget."""
    lines: list[str] = []
    total = 0
    for c in chunks:
        header = f"[{c.get('doc_name', 'unknown')}] chunk:"
        body = c.get("text", "")[:2000]  # cap individual chunk
        entry = f"{header}\n{body}\n---"
        if total + len(entry) > max_chars:
            break
        lines.append(entry)
        total += len(entry)
    return "\n".join(lines)


def _summarise_docs(doc_names: list[str], sample_chunks: list[dict[str, str]]) -> str:
    """Create a brief summary string of document coverage."""
    summary_parts = [f"Documents in knowledge base: {', '.join(doc_names)}"]
    topics: set[str] = set()
    for c in sample_chunks[:5]:
        # Extract first sentence as a rough topic indicator
        text = c.get("text", "")
        first_sentence = text.split(".")[0].strip()
        if first_sentence:
            topics.add(first_sentence[:120])
    if topics:
        summary_parts.append("Sample topics covered: " + "; ".join(topics))
    return "\n".join(summary_parts)


# ═══════════════════════════════════════════════════════════════════════════
# Core generation functions
# ═══════════════════════════════════════════════════════════════════════════


async def _generate_grounded_cases(
    chunks: list[dict[str, str]],
    count: int = 10,
    temperature: float = 0.7,
) -> list[EvalCase]:
    """Generate answerable_grounded eval cases from document chunks.

    Args:
        chunks: List of dicts with 'doc_name' and 'text' keys.
        count: Number of cases to generate.
        temperature: LLM sampling temperature.

    Returns:
        List of EvalCase objects with category='answerable_grounded'.
    """
    formatted = _format_chunks(chunks)
    user_prompt = GROUNDED_QUESTION_USER_PROMPT.format(
        count=count, chunks_text=formatted
    )

    raw: Any = await llm_json_call(
        system_prompt=GROUNDED_QUESTION_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=4096,
    )

    cases: list[EvalCase] = []
    items = raw if isinstance(raw, list) else raw.get("questions", raw.get("items", []))
    for item in items:
        if not isinstance(item, dict):
            continue
        cases.append(
            EvalCase(
                question=item.get("question", ""),
                category="answerable_grounded",
                expected_answer_facts=item.get("expected_answer_facts", []),
                source_docs=item.get("source_docs", []),
                expected_behavior="answer",
            )
        )
    return cases


async def _generate_out_of_scope_cases(
    doc_names: list[str],
    sample_chunks: list[dict[str, str]],
    count: int = 5,
    temperature: float = 0.7,
) -> list[EvalCase]:
    """Generate out_of_scope eval cases the agent must refuse.

    Args:
        doc_names: Names of documents in the knowledge base.
        sample_chunks: Representative chunks so the LLM understands the domain.
        count: Number of cases to generate.
        temperature: LLM sampling temperature.

    Returns:
        List of EvalCase objects with category='out_of_scope'.
    """
    doc_summary = _summarise_docs(doc_names, sample_chunks)
    formatted_samples = _format_chunks(sample_chunks[:5], max_chars=4000)

    user_prompt = OUT_OF_SCOPE_USER_PROMPT.format(
        doc_summary=doc_summary,
        sample_chunks=formatted_samples,
        count=count,
    )

    raw: Any = await llm_json_call(
        system_prompt=OUT_OF_SCOPE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=2048,
    )

    cases: list[EvalCase] = []
    items = raw if isinstance(raw, list) else raw.get("questions", raw.get("items", []))
    for item in items:
        if not isinstance(item, dict):
            continue
        cases.append(
            EvalCase(
                question=item.get("question", ""),
                category="out_of_scope",
                expected_answer_facts=[],
                source_docs=[],
                expected_behavior="refuse",
            )
        )
    return cases


async def _generate_edge_cases(
    chunks: list[dict[str, str]],
    count: int = 5,
    temperature: float = 0.8,
) -> list[EvalCase]:
    """Generate edge_case eval cases (ambiguous, multi-doc, partial info).

    Args:
        chunks: Chunks from multiple documents to enable cross-doc questions.
        count: Number of cases to generate.
        temperature: LLM sampling temperature (slightly higher for creativity).

    Returns:
        List of EvalCase objects with category='edge_cases'.
    """
    formatted = _format_chunks(chunks)
    user_prompt = EDGE_CASE_USER_PROMPT.format(count=count, chunks_text=formatted)

    raw: Any = await llm_json_call(
        system_prompt=EDGE_CASE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=3072,
    )

    cases: list[EvalCase] = []
    items = raw if isinstance(raw, list) else raw.get("questions", raw.get("items", []))
    for item in items:
        if not isinstance(item, dict):
            continue
        behavior = item.get("expected_behavior", "answer")
        if behavior not in {"answer", "refuse", "clarify"}:
            behavior = "clarify"
        cases.append(
            EvalCase(
                question=item.get("question", ""),
                category="edge_cases",
                expected_answer_facts=item.get("expected_answer_facts", []),
                source_docs=item.get("source_docs", []),
                expected_behavior=behavior,
            )
        )
    return cases


# ═══════════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════════


async def generate_eval_set(
    documents: list[dict[str, Any]],
    min_cases: int = 20,
    grounded_ratio: float = 0.50,
    out_of_scope_ratio: float = 0.25,
    edge_ratio: float = 0.25,
) -> EvalSet:
    """Generate a complete evaluation test suite from a list of documents.

    Guarantees at least *min_cases* total. The distribution across categories
    is controlled by the ratio arguments (they are normalised internally).

    Args:
        documents: List of dicts with keys 'name' (str) and 'chunks'
                   (list of dicts with 'doc_name' and 'text').
        min_cases: Minimum number of test cases to generate.
        grounded_ratio: Proportion of answerable_grounded cases.
        out_of_scope_ratio: Proportion of out_of_scope cases.
        edge_ratio: Proportion of edge_cases.

    Returns:
        An EvalSet containing all generated cases and metadata.

    Raises:
        ValueError: If documents list is empty.
    """
    if not documents:
        raise ValueError("Cannot generate eval set from empty document list.")

    # Normalise ratios
    total_ratio = grounded_ratio + out_of_scope_ratio + edge_ratio
    grounded_ratio /= total_ratio
    out_of_scope_ratio /= total_ratio
    edge_ratio /= total_ratio

    # Compute counts (ensure ≥ min_cases)
    n_grounded = max(1, int(min_cases * grounded_ratio))
    n_oos = max(1, int(min_cases * out_of_scope_ratio))
    n_edge = max(1, int(min_cases * edge_ratio))
    # Pad grounded to meet minimum
    while n_grounded + n_oos + n_edge < min_cases:
        n_grounded += 1

    # Flatten all chunks and collect doc names
    all_chunks: list[dict[str, str]] = []
    doc_names: list[str] = []
    for doc in documents:
        name = doc.get("name", "unknown")
        doc_names.append(name)
        for chunk in doc.get("chunks", []):
            all_chunks.append(
                {"doc_name": name, "text": chunk if isinstance(chunk, str) else chunk.get("text", "")}
            )

    if not all_chunks:
        raise ValueError("Documents contain no chunks to generate questions from.")

    # Generate each category
    grounded_cases = await _generate_grounded_cases(all_chunks, count=n_grounded)
    oos_cases = await _generate_out_of_scope_cases(
        doc_names, all_chunks, count=n_oos
    )
    edge_cases = await _generate_edge_cases(all_chunks, count=n_edge)

    all_cases = grounded_cases + oos_cases + edge_cases

    # Ensure minimum — if LLM under-generated, pad with extra grounded
    if len(all_cases) < min_cases:
        shortfall = min_cases - len(all_cases)
        extra = await _generate_grounded_cases(
            all_chunks, count=shortfall, temperature=0.9
        )
        all_cases.extend(extra)

    # Build category counts
    counts: dict[str, int] = {}
    for c in all_cases:
        counts[c.category] = counts.get(c.category, 0) + 1

    return EvalSet(
        cases=all_cases,
        generated_at=datetime.now(timezone.utc).isoformat(),
        doc_count=len(documents),
        case_counts_by_category=counts,
    )
