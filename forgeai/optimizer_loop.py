"""
ForgeAI Optimizer Loop — Critic-optimizer feedback loop.

Runs eval → collects failures → classifies each → applies targeted fix →
re-evaluates.  Maximum 3 iterations.  Logs everything.
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Awaitable

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Shared model imports (with local fallbacks)
# ---------------------------------------------------------------------------
try:
    from forgeai.models import (  # type: ignore[import-untyped]
        EvalCase,
        EvalSet,
        JudgeResult,
        ScoreCard,
        AgentDefinition,
        IterationLog,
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

    class EvalSet(BaseModel):  # type: ignore[no-redef]
        cases: list[EvalCase] = Field(default_factory=list)  # type: ignore[valid-type]
        generated_at: str = ""
        doc_count: int = 0
        case_counts_by_category: dict[str, int] = Field(default_factory=dict)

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

    class AgentDefinition(BaseModel):  # type: ignore[no-redef]
        """Minimal stand-in for the agent definition."""

        system_prompt: str = ""
        retrieval_config: dict[str, Any] = Field(default_factory=dict)
        tool_selection: list[str] = Field(default_factory=list)
        output_contract: dict[str, Any] = Field(default_factory=dict)

    class IterationLog(BaseModel):  # type: ignore[no-redef]
        """Log entry for one optimizer iteration."""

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

try:
    from forgeai.llm import async_llm_call as llm_call, async_llm_json_call as llm_json_call  # type: ignore[import-untyped]
except ImportError:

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


# Local imports (sibling modules)
from forgeai.judge import judge_eval_set, build_scorecard  # noqa: E402


# ═══════════════════════════════════════════════════════════════════════════
# Failure classification
# ═══════════════════════════════════════════════════════════════════════════

class FailureCategory:
    """Constants for failure categories."""

    RETRIEVAL_MISS = "retrieval_miss"
    PROMPT_DEFECT = "prompt_defect"
    HALLUCINATION = "hallucination"
    WRONG_REFUSAL = "wrong_refusal"
    UNKNOWN = "unknown"


def classify_failure(result: JudgeResult, case: EvalCase) -> str:
    """Classify a failed judge result into a failure category.

    Uses the judge's own classification if available, otherwise infers
    from the scores and case metadata.

    Args:
        result: The JudgeResult that failed.
        case: The corresponding EvalCase.

    Returns:
        One of the FailureCategory constants.
    """
    # Trust the judge's classification if present
    if result.failure_category and result.failure_category != "unknown":
        return result.failure_category

    scores = result.scores

    # Wrong refusal: agent refused a valid question
    if case.expected_behavior == "answer" and scores.get("refusal_correct", 1.0) < 0.5:
        return FailureCategory.WRONG_REFUSAL

    # Failed to refuse an out-of-scope question
    if case.expected_behavior == "refuse" and scores.get("refusal_correct", 1.0) < 0.5:
        return FailureCategory.PROMPT_DEFECT

    # Retrieval miss: low grounded score but decent factual attempt
    if scores.get("grounded", 1.0) < 0.5 and scores.get("factual", 0.0) >= 0.3:
        return FailureCategory.RETRIEVAL_MISS

    # Hallucination: answered but facts are wrong
    if scores.get("factual", 1.0) < 0.5 and scores.get("grounded", 0.0) >= 0.3:
        return FailureCategory.HALLUCINATION

    # Low grounded AND factual — likely retrieval miss
    if scores.get("grounded", 1.0) < 0.5 and scores.get("factual", 1.0) < 0.5:
        return FailureCategory.RETRIEVAL_MISS

    return FailureCategory.UNKNOWN


# ═══════════════════════════════════════════════════════════════════════════
# Targeted fixes
# ═══════════════════════════════════════════════════════════════════════════

FIX_RETRIEVAL_MISS_PROMPT = """\
The agent's retrieval system is missing relevant documents for some questions.
Current retrieval config: {retrieval_config}

Failed questions (the right document was not retrieved):
{failed_questions}

Suggest improved retrieval parameters. Think step by step:
1. Would increasing top_k help retrieve more candidates?
2. Should similarity_threshold be lowered to be less strict?
3. Should chunk_size be adjusted?

Respond in JSON:
{{
  "top_k": <int>,
  "similarity_threshold": <float>,
  "chunk_size": <int>,
  "reasoning": "<explanation>"
}}
"""

FIX_PROMPT_DEFECT_PROMPT = """\
The agent's system prompt is causing incorrect behavior. Here are the failures:

Current system prompt (excerpt, first 500 chars):
{system_prompt_excerpt}

Failures:
{failures_description}

Suggest a TARGETED patch to the system prompt. Do NOT rewrite the whole thing.
Add or modify ONLY the specific instruction that addresses these failures.

Think step by step:
1. What behavior is wrong?
2. What instruction would fix it?
3. Where in the prompt should it go?

Respond in JSON:
{{
  "instruction_to_add": "<specific instruction text>",
  "placement": "append" | "prepend" | "replace_section",
  "section_marker": "<if replace_section, what text to look for>",
  "reasoning": "<explanation>"
}}
"""

FIX_HALLUCINATION_PROMPT = """\
The agent is fabricating facts not present in the source documents.

Examples of hallucinated responses:
{hallucination_examples}

Suggest a grounding constraint to add to the system prompt.
The constraint should PREVENT fabrication without being so strict
that the agent refuses valid questions.

Respond in JSON:
{{
  "grounding_constraint": "<instruction text to add>",
  "reasoning": "<explanation>"
}}
"""

FIX_WRONG_REFUSAL_PROMPT = """\
The agent is INCORRECTLY refusing to answer questions it should be able to answer.

Refused questions that SHOULD have been answered:
{refused_questions}

Current refusal-related instructions in the system prompt:
{refusal_instructions}

Suggest how to relax the refusal rules so these valid questions get answered,
WITHOUT removing appropriate refusal behavior for truly out-of-scope questions.

Respond in JSON:
{{
  "revised_refusal_instruction": "<updated instruction text>",
  "reasoning": "<explanation>"
}}
"""


async def _fix_retrieval_miss(
    agent_def: AgentDefinition,
    failures: list[tuple[JudgeResult, EvalCase]],
) -> tuple[AgentDefinition, str]:
    """Apply a targeted fix for retrieval miss failures.

    Args:
        agent_def: Current agent definition.
        failures: List of (result, case) tuples that failed due to retrieval miss.

    Returns:
        Tuple of (updated AgentDefinition, description of changes).
    """
    failed_qs = "\n".join(
        f"- Q: {case.question} (expected docs: {', '.join(case.source_docs)})"
        for _, case in failures[:5]
    )

    result: dict[str, Any] = await llm_json_call(
        system_prompt="You are an AI system optimization expert.",
        user_prompt=FIX_RETRIEVAL_MISS_PROMPT.format(
            retrieval_config=agent_def.retrieval_config,
            failed_questions=failed_qs,
        ),
        temperature=0.3,
        max_tokens=512,
    )

    new_def = copy.deepcopy(agent_def)
    changes: list[str] = []
    rc = new_def.retrieval_config

    def _get_rc(key: str, default: Any) -> Any:
        return rc.get(key, default) if isinstance(rc, dict) else getattr(rc, key, default)

    def _set_rc(key: str, val: Any) -> None:
        if isinstance(rc, dict):
            rc[key] = val
        else:
            setattr(rc, key, val)

    if "top_k" in result:
        old_k = _get_rc("top_k", 5)
        _set_rc("top_k", int(result["top_k"]))
        changes.append(f"top_k: {old_k} → {result['top_k']}")

    if "similarity_threshold" in result:
        old_t = _get_rc("similarity_threshold", 0.4)
        _set_rc("similarity_threshold", float(result["similarity_threshold"]))
        changes.append(f"similarity_threshold: {old_t} → {result['similarity_threshold']}")

    if "chunk_size" in result:
        old_cs = _get_rc("chunk_size", 500)
        _set_rc("chunk_size", int(result["chunk_size"]))
        changes.append(f"chunk_size: {old_cs} → {result['chunk_size']}")

    desc = f"Retrieval params adjusted: {'; '.join(changes)}. Reason: {result.get('reasoning', 'N/A')}"
    return new_def, desc


async def _fix_prompt_defect(
    agent_def: AgentDefinition,
    failures: list[tuple[JudgeResult, EvalCase]],
) -> tuple[AgentDefinition, str]:
    """Apply a targeted fix for prompt defect failures.

    Args:
        agent_def: Current agent definition.
        failures: List of (result, case) tuples that failed due to prompt defects.

    Returns:
        Tuple of (updated AgentDefinition, description of changes).
    """
    failures_desc = "\n".join(
        f"- Q: {case.question} | Category: {case.category} | "
        f"Expected: {case.expected_behavior} | Reasoning: {res.reasoning[:200]}"
        for res, case in failures[:5]
    )

    result: dict[str, Any] = await llm_json_call(
        system_prompt="You are an AI system prompt engineer.",
        user_prompt=FIX_PROMPT_DEFECT_PROMPT.format(
            system_prompt_excerpt=agent_def.system_prompt[:500],
            failures_description=failures_desc,
        ),
        temperature=0.3,
        max_tokens=512,
    )

    new_def = copy.deepcopy(agent_def)
    instruction = result.get("instruction_to_add", "")
    placement = result.get("placement", "append")

    if instruction:
        if placement == "prepend":
            new_def.system_prompt = instruction + "\n\n" + new_def.system_prompt
        elif placement == "replace_section":
            marker = result.get("section_marker", "")
            if marker and marker in new_def.system_prompt:
                new_def.system_prompt = new_def.system_prompt.replace(marker, instruction)
            else:
                new_def.system_prompt += "\n\n" + instruction
        else:  # append
            new_def.system_prompt += "\n\n" + instruction

    desc = f"Prompt patched ({placement}): '{instruction[:100]}…'. Reason: {result.get('reasoning', 'N/A')}"
    return new_def, desc


async def _fix_hallucination(
    agent_def: AgentDefinition,
    failures: list[tuple[JudgeResult, EvalCase]],
) -> tuple[AgentDefinition, str]:
    """Apply a grounding constraint to prevent hallucination.

    Args:
        agent_def: Current agent definition.
        failures: List of (result, case) tuples with hallucination failures.

    Returns:
        Tuple of (updated AgentDefinition, description of changes).
    """
    examples = "\n".join(
        f"- Q: {case.question} | Reasoning: {res.reasoning[:200]}"
        for res, case in failures[:5]
    )

    result: dict[str, Any] = await llm_json_call(
        system_prompt="You are an AI safety and grounding expert.",
        user_prompt=FIX_HALLUCINATION_PROMPT.format(hallucination_examples=examples),
        temperature=0.3,
        max_tokens=512,
    )

    new_def = copy.deepcopy(agent_def)
    constraint = result.get("grounding_constraint", "")

    if constraint:
        new_def.system_prompt += "\n\n[GROUNDING RULE] " + constraint

    desc = f"Added grounding constraint: '{constraint[:100]}…'. Reason: {result.get('reasoning', 'N/A')}"
    return new_def, desc


async def _fix_wrong_refusal(
    agent_def: AgentDefinition,
    failures: list[tuple[JudgeResult, EvalCase]],
) -> tuple[AgentDefinition, str]:
    """Relax refusal rules to prevent incorrect refusals.

    Args:
        agent_def: Current agent definition.
        failures: List of (result, case) tuples with wrong refusal failures.

    Returns:
        Tuple of (updated AgentDefinition, description of changes).
    """
    refused_qs = "\n".join(
        f"- Q: {case.question} (category: {case.category})"
        for _, case in failures[:5]
    )

    # Extract refusal-related lines from prompt
    refusal_lines = [
        line for line in agent_def.system_prompt.split("\n")
        if any(kw in line.lower() for kw in ["refuse", "decline", "cannot", "don't answer", "do not answer", "scope"])
    ]
    refusal_instructions = "\n".join(refusal_lines) if refusal_lines else "(none found)"

    result: dict[str, Any] = await llm_json_call(
        system_prompt="You are an AI system prompt engineer specializing in refusal calibration.",
        user_prompt=FIX_WRONG_REFUSAL_PROMPT.format(
            refused_questions=refused_qs,
            refusal_instructions=refusal_instructions,
        ),
        temperature=0.3,
        max_tokens=512,
    )

    new_def = copy.deepcopy(agent_def)
    revised = result.get("revised_refusal_instruction", "")

    if revised:
        # Replace old refusal lines with new instruction
        if refusal_lines:
            for old_line in refusal_lines:
                new_def.system_prompt = new_def.system_prompt.replace(old_line, "")
        new_def.system_prompt += "\n\n[REFUSAL POLICY] " + revised

    desc = f"Relaxed refusal rules: '{revised[:100]}…'. Reason: {result.get('reasoning', 'N/A')}"
    return new_def, desc


# Fix dispatcher
_FIX_HANDLERS: dict[
    str,
    Callable[
        [AgentDefinition, list[tuple[JudgeResult, EvalCase]]],
        Awaitable[tuple[AgentDefinition, str]],
    ],
] = {
    FailureCategory.RETRIEVAL_MISS: _fix_retrieval_miss,
    FailureCategory.PROMPT_DEFECT: _fix_prompt_defect,
    FailureCategory.HALLUCINATION: _fix_hallucination,
    FailureCategory.WRONG_REFUSAL: _fix_wrong_refusal,
}


# ═══════════════════════════════════════════════════════════════════════════
# Main optimizer loop
# ═══════════════════════════════════════════════════════════════════════════


AgentFactory = Callable[[AgentDefinition], Awaitable[Callable[[str], Awaitable[str]]]]
"""
Given an AgentDefinition, produce an async agent callable (question → answer).
This lets the optimizer re-build the agent after each patch.
"""


async def run_optimizer_loop(
    agent_def: AgentDefinition,
    eval_set: EvalSet,
    agent_factory: AgentFactory,
    max_iterations: int = 3,
    plateau_threshold: float = 0.02,
    on_iteration: Callable[[IterationLog], None] | None = None,
) -> tuple[AgentDefinition, list[IterationLog]]:
    """Run the critic-optimizer feedback loop.

    Executes eval → classify failures → apply targeted fix → re-eval,
    up to *max_iterations* times.  Stops early if the score plateaus
    (improvement < *plateau_threshold*) or if all cases pass.

    Args:
        agent_def: Initial agent definition to optimise.
        eval_set: The evaluation test suite to run.
        agent_factory: Async factory that builds an agent callable from a
                       definition. Called once per iteration.
        max_iterations: Maximum number of optimisation iterations.
        plateau_threshold: Minimum improvement required to continue.
        on_iteration: Optional callback invoked after each iteration with
                      the iteration log.

    Returns:
        Tuple of (final AgentDefinition, list of IterationLog entries).
    """
    logs: list[IterationLog] = []
    current_def = copy.deepcopy(agent_def)
    previous_score: float | None = None

    for iteration in range(1, max_iterations + 1):
        # ── Run evals ────────────────────────────────────────────────
        agent_fn = await agent_factory(current_def)
        results, scorecard = await judge_eval_set(eval_set.cases, agent_fn)

        current_score = scorecard.pass_rate

        # ── Collect and classify failures ────────────────────────────
        case_map = {c.id: c for c in eval_set.cases}
        failures_by_cat: dict[str, list[tuple[JudgeResult, EvalCase]]] = {}

        for r in results:
            if not r.passed:
                case = case_map.get(r.case_id)
                if case is None:
                    continue
                cat = classify_failure(r, case)
                failures_by_cat.setdefault(cat, []).append((r, case))

        # ── Check termination conditions ─────────────────────────────
        if not failures_by_cat:
            # All passed!
            log = IterationLog(
                iteration=iteration,
                changes=["No changes needed — all cases passed."],
                reasons=["100% pass rate achieved."],
                failures_addressed=[],
                score_before=previous_score if previous_score is not None else current_score,
                score_after=current_score,
                scorecard=scorecard,
            )
            logs.append(log)
            if on_iteration:
                on_iteration(log)
            break

        if previous_score is not None and (current_score - previous_score) < plateau_threshold and iteration > 1:
            log = IterationLog(
                iteration=iteration,
                changes=["Stopped: score plateau detected."],
                reasons=[
                    f"Improvement {current_score - previous_score:.3f} < "
                    f"threshold {plateau_threshold:.3f}"
                ],
                failures_addressed=[],
                score_before=previous_score,
                score_after=current_score,
                scorecard=scorecard,
            )
            logs.append(log)
            if on_iteration:
                on_iteration(log)
            break

        # ── Apply targeted fixes ─────────────────────────────────────
        changes: list[str] = []
        reasons: list[str] = []
        addressed: list[str] = []
        score_before = current_score

        # Sort by frequency: fix the most common failure first
        sorted_cats = sorted(
            failures_by_cat.items(), key=lambda x: len(x[1]), reverse=True
        )

        for cat, cat_failures in sorted_cats:
            handler = _FIX_HANDLERS.get(cat)
            if handler is None:
                reasons.append(f"No handler for failure category '{cat}' ({len(cat_failures)} cases)")
                continue

            try:
                current_def, change_desc = await handler(current_def, cat_failures)
                changes.append(change_desc)
                reasons.append(f"Addressing {len(cat_failures)} '{cat}' failures")
                addressed.extend(r.case_id for r, _ in cat_failures)
            except Exception as e:
                reasons.append(f"Fix for '{cat}' failed: {e}")

        log = IterationLog(
            iteration=iteration,
            changes=changes,
            reasons=reasons,
            failures_addressed=addressed,
            score_before=score_before,
            score_after=current_score,  # Will be updated next iteration
            scorecard=scorecard,
        )
        logs.append(log)
        if on_iteration:
            on_iteration(log)

        previous_score = current_score

    # ── Final eval after last fix ────────────────────────────────────
    if logs and logs[-1].changes and "Stopped" not in logs[-1].changes[0] and "No changes needed" not in logs[-1].changes[0]:
        try:
            agent_fn = await agent_factory(current_def)
            _, final_scorecard = await judge_eval_set(eval_set.cases, agent_fn)
            logs[-1].score_after = final_scorecard.pass_rate
            logs[-1].scorecard = final_scorecard
        except Exception:
            pass  # Keep existing score_after

    return current_def, logs
