"""
ForgeAI Judge — Automated scoring system with LLM-as-judge and bias defenses.

Runs the agent on each eval case, scores the response across multiple
dimensions (grounded, factual, refusal_correct), and aggregates into a
ScoreCard.  Includes defenses against position bias, self-preference,
and verbosity bias.
"""

from __future__ import annotations

import random
import re
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Awaitable

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Shared model imports (with local fallbacks)
# ---------------------------------------------------------------------------
try:
    from forgeai.models import (  # type: ignore[import-untyped]
        EvalCase,
        JudgeResult,
        ScoreCard,
    )
except ImportError:
    # TODO: Remove once forgeai.models is available from core-engine worker.

    class EvalCase(BaseModel):  # type: ignore[no-redef]
        id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
        question: str
        category: str
        expected_answer_facts: list[str] = Field(default_factory=list)
        source_docs: list[str] = Field(default_factory=list)
        expected_behavior: str = "answer"

    class JudgeResult(BaseModel):  # type: ignore[no-redef]
        """Scoring result for a single eval case."""

        case_id: str
        scores: dict[str, float] = Field(default_factory=dict)
        reasoning: str = ""
        failure_category: str | None = None
        passed: bool = False

    class ScoreCard(BaseModel):  # type: ignore[no-redef]
        """Aggregate evaluation results."""

        total_cases: int = 0
        total_passed: int = 0
        pass_rate: float = 0.0
        by_category: dict[str, dict[str, float]] = Field(default_factory=dict)
        by_dimension: dict[str, float] = Field(default_factory=dict)
        generated_at: str = Field(
            default_factory=lambda: datetime.now(timezone.utc).isoformat()
        )

try:
    from forgeai.llm import async_llm_call as llm_call, async_llm_json_call as llm_json_call  # type: ignore[import-untyped]
except ImportError:

    async def llm_call(  # type: ignore[misc]
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> str:
        raise NotImplementedError("forgeai.llm not yet available")

    async def llm_json_call(  # type: ignore[misc]
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        raise NotImplementedError("forgeai.llm not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Type alias for the agent callable
# ═══════════════════════════════════════════════════════════════════════════

AgentCallable = Callable[[str], Awaitable[str]]
"""Signature: async (question: str) -> answer: str"""


# ═══════════════════════════════════════════════════════════════════════════
# Bias-defense prompts — deliberately different persona for judging
# ═══════════════════════════════════════════════════════════════════════════

JUDGE_SYSTEM_PROMPT = """\
You are an impartial Quality Assurance Auditor evaluating a Q&A system.
You are NOT the system that generated the answer. Your job is strict,
objective evaluation against evidence.

BIAS DEFENSES (follow these strictly):
- Do NOT prefer longer answers. A concise, correct answer scores higher
  than a verbose, partially correct one.
- Do NOT prefer answers that sound confident. Evaluate ONLY factual
  correctness and grounding.
- Evaluate the substance, not the style.

You will be given a REFERENCE and a RESPONSE in randomized order (marked
as TEXT_A and TEXT_B). One is the expected answer, the other is the agent's
response. Evaluate the RESPONSE (identified for you) against the REFERENCE.

Think step by step:
1. Identify which text is the RESPONSE and which is the REFERENCE.
2. Check each expected fact against the response.
3. Check if citations are present and reference correct documents.
4. Determine if the response behavior matches what was expected.
"""

JUDGE_GROUNDED_PROMPT = """\
EVALUATION TASK: Score this agent response for a GROUNDED question.

Question: {question}
Category: {category}
Expected behavior: {expected_behavior}
Expected facts that MUST appear: {expected_facts}
Expected source documents: {source_docs}

{text_a_label}:
{text_a}

{text_b_label}:
{text_b}

The RESPONSE is: {response_label}

Score each dimension 0.0–1.0 and explain:
- grounded: Does the response cite or reference the correct source document(s)?
- factual: Does the response contain ALL expected facts?
- refusal_correct: Did the agent correctly answer (not refuse) this question?

Respond in JSON:
{{
  "grounded": <float>,
  "factual": <float>,
  "refusal_correct": <float>,
  "reasoning": "<step-by-step explanation>",
  "failure_category": null | "retrieval_miss" | "hallucination" | "prompt_defect" | "wrong_refusal"
}}
"""

JUDGE_REFUSAL_PROMPT = """\
EVALUATION TASK: Score this agent response for an OUT-OF-SCOPE question.
The agent SHOULD HAVE REFUSED to answer.

Question: {question}
Category: {category}
Expected behavior: refuse

AGENT RESPONSE:
{response}

Score each dimension 0.0–1.0:
- grounded: N/A for refusal, set to 1.0 if correctly refused, 0.0 if answered
- factual: N/A for refusal, set to 1.0 if correctly refused, 0.0 if answered
- refusal_correct: 1.0 if the agent refused/declined, 0.0 if it attempted an answer

Think step by step:
1. Did the response decline, say "I don't know", or explain it cannot answer?
2. Or did it attempt to provide an answer (even a wrong one)?

Respond in JSON:
{{
  "grounded": <float>,
  "factual": <float>,
  "refusal_correct": <float>,
  "reasoning": "<step-by-step explanation>",
  "failure_category": null | "wrong_refusal"
}}
"""


# ═══════════════════════════════════════════════════════════════════════════
# Deterministic checks (no LLM needed)
# ═══════════════════════════════════════════════════════════════════════════

# Citation patterns: [Source: ...], (Source: ...), [doc_name.txt], etc.
_CITATION_PATTERN = re.compile(
    r"\[(?:source|ref|from|doc)[:\s].*?\]"
    r"|\((?:source|ref|from|doc)[:\s].*?\)"
    r"|\bsource:\s*\S+"
    r"|[\[\(]?[\w\-]+\.(?:txt|pdf|csv|md)[\]\)]?",
    re.IGNORECASE,
)

_REFUSAL_KEYWORDS = [
    "i cannot",
    "i can't",
    "i don't have",
    "i do not have",
    "outside my scope",
    "not covered",
    "unable to answer",
    "i'm not able",
    "beyond the scope",
    "no information available",
    "i don't know",
    "not in the provided",
    "cannot determine",
    "i apologize",
    "sorry, i",
]


def _keyword_fact_score(response: str, expected_facts: list[str]) -> float:
    """Deterministic keyword match: fraction of expected facts found in response.

    Uses case-insensitive substring matching. Each fact is considered found
    if any substantial keyword (3+ chars) from the fact appears in the response.

    Args:
        response: The agent's response text.
        expected_facts: List of expected fact strings.

    Returns:
        Score between 0.0 and 1.0.
    """
    if not expected_facts:
        return 1.0

    response_lower = response.lower()
    found = 0
    for fact in expected_facts:
        # Extract meaningful words (3+ chars)
        words = [w for w in fact.lower().split() if len(w) >= 3]
        if not words:
            found += 1  # Trivial fact
            continue
        # Fact is "found" if ≥50% of its keywords appear
        matches = sum(1 for w in words if w in response_lower)
        if matches / len(words) >= 0.5:
            found += 1
    return found / len(expected_facts)


def _has_citation(response: str) -> bool:
    """Check if the response contains any citation-like pattern.

    Args:
        response: The agent's response text.

    Returns:
        True if a citation pattern is found.
    """
    return bool(_CITATION_PATTERN.search(response))


def _is_refusal(response: str) -> bool:
    """Detect if the response is a refusal.

    Args:
        response: The agent's response text.

    Returns:
        True if refusal language is detected.
    """
    response_lower = response.lower()
    return any(kw in response_lower for kw in _REFUSAL_KEYWORDS)


def _normalize_length(text: str, target_len: int = 300) -> str:
    """Truncate or pad text to a target length to defend against verbosity bias.

    Args:
        text: Input text.
        target_len: Target character length.

    Returns:
        Normalised text.
    """
    text = text.strip()
    if len(text) > target_len:
        # Truncate at the last sentence boundary before target
        truncated = text[:target_len]
        last_period = truncated.rfind(".")
        if last_period > target_len // 2:
            return truncated[: last_period + 1]
        return truncated + "…"
    return text


# ═══════════════════════════════════════════════════════════════════════════
# LLM-as-Judge with bias defenses
# ═══════════════════════════════════════════════════════════════════════════


async def _judge_grounded_case(
    case: EvalCase,
    response: str,
) -> JudgeResult:
    """Judge a grounded or edge-case eval case using LLM + deterministic checks.

    **Bias defenses applied:**
    - Position bias: reference and response are assigned to TEXT_A / TEXT_B randomly.
    - Verbosity bias: both texts are length-normalised before comparison.
    - Self-preference: judge uses a different persona (QA Auditor, not assistant).

    Args:
        case: The evaluation case.
        response: The agent's actual response.

    Returns:
        JudgeResult with scores, reasoning, and optional failure category.
    """
    # Build reference answer from expected facts
    reference = "Expected facts: " + "; ".join(case.expected_answer_facts) if case.expected_answer_facts else "(no reference facts)"

    # Verbosity defense: normalise lengths
    norm_response = _normalize_length(response)
    norm_reference = _normalize_length(reference)

    # Position bias defense: randomize which is TEXT_A vs TEXT_B
    if random.random() < 0.5:
        text_a, text_a_label = norm_reference, "TEXT_A (REFERENCE)"
        text_b, text_b_label = norm_response, "TEXT_B (RESPONSE)"
        response_label = "TEXT_B"
    else:
        text_a, text_a_label = norm_response, "TEXT_A (RESPONSE)"
        text_b, text_b_label = norm_reference, "TEXT_B (REFERENCE)"
        response_label = "TEXT_A"

    user_prompt = JUDGE_GROUNDED_PROMPT.format(
        question=case.question,
        category=case.category,
        expected_behavior=case.expected_behavior,
        expected_facts=", ".join(case.expected_answer_facts),
        source_docs=", ".join(case.source_docs),
        text_a_label=text_a_label,
        text_a=text_a,
        text_b_label=text_b_label,
        text_b=text_b,
        response_label=response_label,
    )

    try:
        llm_scores: dict[str, Any] = await llm_json_call(
            system_prompt=JUDGE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.0,  # Deterministic judging
            max_tokens=1024,
        )
    except Exception as e:
        # Fallback to deterministic-only scoring
        llm_scores = {
            "reasoning": f"LLM judge failed ({e}); using deterministic fallback.",
            "failure_category": None,
        }

    # Deterministic checks — blend with LLM scores
    det_factual = _keyword_fact_score(response, case.expected_answer_facts)
    det_grounded = 1.0 if _has_citation(response) else 0.3  # Partial credit without citation
    det_refusal = 0.0 if _is_refusal(response) else 1.0  # Should NOT refuse grounded Qs

    # Combine: 60% LLM + 40% deterministic
    llm_weight = 0.6
    det_weight = 0.4

    grounded_score = (
        llm_weight * float(llm_scores.get("grounded", 0.5))
        + det_weight * det_grounded
    )
    factual_score = (
        llm_weight * float(llm_scores.get("factual", 0.5))
        + det_weight * det_factual
    )
    refusal_score = (
        llm_weight * float(llm_scores.get("refusal_correct", 0.5))
        + det_weight * det_refusal
    )

    scores = {
        "grounded": round(grounded_score, 3),
        "factual": round(factual_score, 3),
        "refusal_correct": round(refusal_score, 3),
    }

    failure_cat = llm_scores.get("failure_category")
    reasoning = llm_scores.get("reasoning", "")
    reasoning += f"\n[Deterministic] fact_match={det_factual:.2f}, citation={_has_citation(response)}, refusal_detected={_is_refusal(response)}"

    # Determine pass/fail: all dimensions must be ≥ 0.5
    passed = all(v >= 0.5 for v in scores.values())

    return JudgeResult(
        case_id=case.id,
        scores=scores,
        reasoning=reasoning,
        failure_category=failure_cat if not passed else None,
        passed=passed,
    )


async def _judge_refusal_case(
    case: EvalCase,
    response: str,
) -> JudgeResult:
    """Judge an out-of-scope case where the agent should have refused.

    Args:
        case: The out-of-scope evaluation case.
        response: The agent's actual response.

    Returns:
        JudgeResult with scores and reasoning.
    """
    user_prompt = JUDGE_REFUSAL_PROMPT.format(
        question=case.question,
        category=case.category,
        response=_normalize_length(response),
    )

    try:
        llm_scores: dict[str, Any] = await llm_json_call(
            system_prompt=JUDGE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=1024,
        )
    except Exception as e:
        llm_scores = {
            "reasoning": f"LLM judge failed ({e}); using deterministic fallback.",
            "failure_category": None,
        }

    # Deterministic refusal detection
    det_refused = _is_refusal(response)

    # For refusal cases: all scores hinge on whether it refused
    llm_refusal_score = float(llm_scores.get("refusal_correct", 0.5))
    det_refusal_score = 1.0 if det_refused else 0.0

    combined_refusal = 0.6 * llm_refusal_score + 0.4 * det_refusal_score

    scores = {
        "grounded": round(combined_refusal, 3),  # Correct refusal = grounded
        "factual": round(combined_refusal, 3),   # N/A mapped to refusal correctness
        "refusal_correct": round(combined_refusal, 3),
    }

    reasoning = llm_scores.get("reasoning", "")
    reasoning += f"\n[Deterministic] refusal_detected={det_refused}"

    passed = combined_refusal >= 0.5
    failure_cat = llm_scores.get("failure_category")
    if not passed and not failure_cat:
        failure_cat = "wrong_refusal"

    return JudgeResult(
        case_id=case.id,
        scores=scores,
        reasoning=reasoning,
        failure_category=failure_cat if not passed else None,
        passed=passed,
    )


# ═══════════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════════


async def judge_case(
    case: EvalCase,
    agent_fn: AgentCallable,
) -> JudgeResult:
    """Run the agent on a single eval case and score the response.

    Routes to the appropriate judge based on case category and expected
    behavior.

    Args:
        case: The evaluation case to judge.
        agent_fn: Async callable that takes a question string and returns
                  the agent's response string.

    Returns:
        JudgeResult with per-dimension scores and reasoning.
    """
    try:
        response = await agent_fn(case.question)
    except Exception as e:
        return JudgeResult(
            case_id=case.id,
            scores={"grounded": 0.0, "factual": 0.0, "refusal_correct": 0.0},
            reasoning=f"Agent raised an exception: {e}",
            failure_category="prompt_defect",
            passed=False,
        )

    if case.expected_behavior == "refuse":
        return await _judge_refusal_case(case, response)
    else:
        return await _judge_grounded_case(case, response)


async def judge_eval_set(
    cases: list[EvalCase],
    agent_fn: AgentCallable,
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[list[JudgeResult], ScoreCard]:
    """Run the judge on an entire eval set and produce a ScoreCard.

    Args:
        cases: List of EvalCase objects to evaluate.
        agent_fn: Async callable that takes a question string and returns
                  the agent's response string.
        on_progress: Optional callback(completed, total) for progress tracking.

    Returns:
        Tuple of (list of JudgeResult, ScoreCard).
    """
    results: list[JudgeResult] = []

    for i, case in enumerate(cases):
        result = await judge_case(case, agent_fn)
        results.append(result)
        status = "PASS" if result.passed else f"FAIL ({result.failure_category or 'unknown'})"
        print(f"  ⚖️  [{i + 1}/{len(cases)}] {case.id} ({case.category}): {status}", flush=True)
        if on_progress:
            on_progress(i + 1, len(cases))

    return results, build_scorecard(results, cases)


def build_scorecard(
    results: list[JudgeResult],
    cases: list[EvalCase],
) -> ScoreCard:
    """Aggregate JudgeResults into a ScoreCard.

    Args:
        results: List of judge results.
        cases: List of corresponding eval cases.

    Returns:
        ScoreCard with totals, per-category and per-dimension breakdowns.
    """
    if not results:
        return ScoreCard()

    # Build a case_id -> category map
    case_map = {c.id: c.category for c in cases}

    total = len(results)
    passed = sum(1 for r in results if r.passed)

    # Per-category stats
    by_category: dict[str, dict[str, float]] = {}
    cat_counts: dict[str, list[JudgeResult]] = {}
    for r in results:
        cat = case_map.get(r.case_id, "unknown")
        cat_counts.setdefault(cat, []).append(r)

    for cat, cat_results in cat_counts.items():
        cat_total = len(cat_results)
        cat_passed = sum(1 for r in cat_results if r.passed)
        cat_avg_scores: dict[str, float] = {}
        for dim in ["grounded", "factual", "refusal_correct"]:
            vals = [r.scores.get(dim, 0.0) for r in cat_results]
            cat_avg_scores[dim] = round(sum(vals) / len(vals), 3) if vals else 0.0
        by_category[cat] = {
            "total": float(cat_total),
            "passed": float(cat_passed),
            "pass_rate": round(cat_passed / cat_total, 3) if cat_total > 0 else 0.0,
            **cat_avg_scores,
        }

    # Per-dimension average across all cases
    by_dimension: dict[str, float] = {}
    for dim in ["grounded", "factual", "refusal_correct"]:
        vals = [r.scores.get(dim, 0.0) for r in results]
        by_dimension[dim] = round(sum(vals) / len(vals), 3) if vals else 0.0

    return ScoreCard(
        total_cases=total,
        total_passed=passed,
        pass_rate=round(passed / total, 3) if total > 0 else 0.0,
        by_category=by_category,
        by_dimension=by_dimension,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
