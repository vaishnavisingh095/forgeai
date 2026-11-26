"""
ForgeAI – Pydantic v2 data models.

Every structured object that flows through the pipeline is defined here
so the rest of the codebase stays decoupled from serialisation details.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ── Document & Chunking ────────────────────────────────────

class DocType(str, Enum):
    """Supported document types."""
    PDF = "pdf"
    CSV = "csv"
    TXT = "txt"
    MD = "md"


class Chunk(BaseModel):
    """A single chunk of a document."""
    index: int = Field(..., description="Zero-based position within the parent document")
    text: str = Field(..., description="Raw chunk text")
    token_estimate: int = Field(0, description="Approximate token count")


class Document(BaseModel):
    """A loaded document with its chunked content."""
    name: str = Field(..., description="File name (e.g. 'policy.pdf')")
    content: str = Field("", description="Full raw text of the document")
    doc_type: DocType = Field(..., description="Detected document type")
    chunks: list[Chunk] = Field(default_factory=list, description="Ordered list of text chunks")


# ── Requirements (output of Intake Interviewer) ───────────

class Requirements(BaseModel):
    """Structured requirements produced by the intake interview."""
    scope: str = Field(..., description="What the agent is for — one-paragraph summary")
    audience: str = Field("general", description="Who will interact with this agent")
    tone: str = Field("professional", description="Desired communication style")
    must_answer_topics: list[str] = Field(default_factory=list, description="Topics the agent MUST be able to answer")
    must_refuse_topics: list[str] = Field(default_factory=list, description="Topics the agent must decline to answer")
    tools_needed: list[str] = Field(default_factory=list, description="Tool names from the registry the agent needs")
    extra_instructions: str = Field("", description="Any additional freeform instructions")


# ── Groundability ──────────────────────────────────────────

class CoverageEntry(BaseModel):
    """Coverage status for a single must-answer topic."""
    topic: str
    is_covered: bool = Field(False, description="True if at least one chunk supports this topic")
    supporting_chunks: list[int] = Field(default_factory=list, description="Indices of chunks that support the topic")
    confidence: float = Field(0.0, ge=0.0, le=1.0, description="Confidence that the topic is well-covered")
    notes: str = Field("", description="Explanation or caveats")


class GroundabilityReport(BaseModel):
    """Report on how well the document corpus supports the requirements."""
    coverage_map: list[CoverageEntry] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list, description="Gaps, risks, or suggestions")
    overall_coverage: float = Field(0.0, ge=0.0, le=1.0, description="Weighted average coverage score")


# ── Agent Definition (output of Agent Generator) ──────────

class RetrievalConfig(BaseModel):
    """Configuration for the retrieval / RAG layer."""
    chunk_size: int = Field(500, description="Target tokens per chunk")
    top_k: int = Field(5, description="Number of chunks to retrieve per query")
    similarity_threshold: float = Field(0.4, description="Minimum similarity score to include a chunk")


class ToolSpec(BaseModel):
    """Serialisable specification for a single tool the agent may call."""
    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class OutputContract(BaseModel):
    """Rules governing the agent's response format."""
    response_format: str = Field("markdown", description="Expected output format (markdown, json, plain)")
    citation_required: bool = Field(True, description="Whether responses must cite source documents")
    refusal_behavior: str = Field(
        "politely decline and explain why",
        description="How the agent should handle off-limits topics",
    )
    max_response_tokens: int = Field(1024, description="Soft cap on response length")


class AgentDefinition(BaseModel):
    """Complete blueprint for a generated agent."""
    name: str = Field("forgeai-agent", description="Human-readable agent name")
    system_prompt: str = Field(..., description="The full system prompt for the agent")
    retrieval_config: RetrievalConfig = Field(default_factory=RetrievalConfig)
    tools: list[ToolSpec] = Field(default_factory=list, description="Tools the agent is allowed to use")
    output_contract: OutputContract = Field(default_factory=OutputContract)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Evaluation ─────────────────────────────────────────────

class EvalCase(BaseModel):
    """A single test case for evaluating the agent."""
    id: str = Field(default_factory=lambda: f"case-{datetime.utcnow().strftime('%H%M%S%f')[:10]}")
    question: str = Field(..., description="User question to pose to the agent")
    category: str = Field("answerable_grounded", description="answerable_grounded | out_of_scope | edge_cases")
    expected_answer_facts: list[str] = Field(default_factory=list, description="Key facts expected in the answer")
    source_docs: list[str] = Field(default_factory=list, description="Expected source document names")
    expected_behavior: str = Field("answer", description="answer | refuse | clarify")


class EvalSet(BaseModel):
    """Collection of eval cases with metadata."""
    cases: list[EvalCase] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    doc_count: int = 0
    case_counts_by_category: dict[str, int] = Field(default_factory=dict)


class JudgeResult(BaseModel):
    """Scoring result for a single eval case."""
    case_id: str
    scores: dict[str, float] = Field(default_factory=dict)
    reasoning: str = ""
    failure_category: Optional[str] = None
    passed: bool = False


class ScoreCard(BaseModel):
    """Aggregate scores across all eval cases."""
    total_cases: int = 0
    total_passed: int = 0
    pass_rate: float = Field(0.0, ge=0.0, le=1.0)
    by_category: dict[str, dict[str, float]] = Field(default_factory=dict)
    by_dimension: dict[str, float] = Field(default_factory=dict)
    generated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class IterationLog(BaseModel):
    """Log entry for one refinement iteration."""
    iteration: int = Field(..., ge=1)
    changes: list[str] = Field(default_factory=list, description="Description of changes applied")
    reasons: list[str] = Field(default_factory=list, description="Why each change was made")
    failures_addressed: list[str] = Field(default_factory=list, description="Case IDs or categories addressed")
    score_before: float = Field(0.0, ge=0.0, le=1.0)
    score_after: float = Field(0.0, ge=0.0, le=1.0)
    scorecard: Optional[ScoreCard] = None
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class QualityReport(BaseModel):
    """Full quality report across all iterations."""
    report_id: str = Field(default_factory=lambda: f"rep-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}")
    generated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    final_scorecard: Optional[ScoreCard] = None
    iteration_logs: list[IterationLog] = Field(default_factory=list)
    remaining_failures: list[dict[str, Any]] = Field(default_factory=list)
    markdown: str = ""
    json_data: dict[str, Any] = Field(default_factory=dict)
