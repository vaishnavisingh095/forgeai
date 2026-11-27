"""
ForgeAI – Agent Generator.

Takes the structured outputs of the intake interview and groundability
check and produces a complete :class:`~forgeai.models.AgentDefinition`:

  * A carefully crafted **system prompt** tailored to scope, audience,
    tone, and grounding constraints.
  * A **retrieval configuration** (chunk size, top-k, threshold).
  * A **tool selection** — only the tools the brief genuinely needs.
  * An **output contract** (format, citation rules, refusal behaviour).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from forgeai.config import get_retrieval_defaults
from forgeai.llm import llm_call, llm_json_call
from forgeai.models import (
    AgentDefinition,
    Document,
    GroundabilityReport,
    OutputContract,
    Requirements,
    RetrievalConfig,
    ToolSpec,
)
from forgeai.tools import TOOL_REGISTRY, get_tools_by_names

console = Console(stderr=True)

# ── Prompt templates ──────────────────────────────────────

_SYSTEM_PROMPT_GENERATOR_SYSTEM = """\
You are a world-class prompt engineer.  Your job is to write a SYSTEM PROMPT
for an AI assistant.  The system prompt you write will be injected into
another LLM to create a purpose-built agent.

Requirements for the system prompt you produce:
  1. Begin with a clear identity statement: who the agent is and what it does.
  2. Define the SCOPE: what topics the agent covers.
  3. Define the AUDIENCE and TONE.
  4. Include GROUNDING INSTRUCTIONS:
     - The agent MUST cite its source documents when answering.
     - The agent MUST refuse questions outside its scope, using the specified
       refusal behaviour.
     - If a topic has weak document coverage (listed in warnings), the agent
       should caveat its answer.
  5. List the TOOLS the agent can use and when to use each.
  6. Specify the OUTPUT FORMAT (markdown, json, plain) and any structural
     requirements.
  7. The prompt should be comprehensive but concise — no filler.

Return ONLY the system prompt text.  No wrapping, no explanation, no markdown
fences.
"""

_SYSTEM_PROMPT_GENERATOR_USER = """\
## Agent Scope
{scope}

## Target Audience
{audience}

## Communication Tone
{tone}

## Must-Answer Topics
{must_answer}

## Must-Refuse Topics
{must_refuse}

## Grounding Warnings
{warnings}

## Available Tools
{tools_desc}

## Output Format
{output_format}

## Citation Requirement
{citation_req}

## Refusal Behaviour
{refusal_behavior}

## Extra Instructions
{extra_instructions}

Write the system prompt now.
"""

_TOOL_SELECTION_SYSTEM = """\
You are selecting tools for an AI agent from a registry.  Given the agent's
scope, the topics it must handle, and the full tool catalogue, pick ONLY the
tools the agent genuinely needs.

Rules:
  - An HR policy agent does NOT need fetch_weather.
  - A financial analyst agent DOES need calculate.
  - csv_lookup is needed only if the agent will work with CSV data files.
  - current_date is needed if the agent must know today's date.
  - When in doubt, leave it out — fewer tools = fewer failure modes.

Return a JSON array of tool name strings, e.g. ["calculate", "current_date"].
Return an empty array [] if no tools are needed.
"""

_TOOL_SELECTION_USER = """\
## Agent Scope
{scope}

## Must-Answer Topics
{must_answer}

## Available Tools
{tool_catalogue}

## Tools the user explicitly requested
{requested_tools}

Select the tools this agent needs. Return a JSON array of tool name strings.
"""

_RETRIEVAL_CONFIG_SYSTEM = """\
You are configuring a retrieval (RAG) system for an AI agent.
Given the agent's scope, document characteristics, and default settings,
suggest optimal retrieval parameters.

Return a JSON object:
{{
  "chunk_size": <int, tokens per chunk>,
  "top_k": <int, chunks to retrieve per query>,
  "similarity_threshold": <float 0-1, minimum relevance score>
}}

Guidelines:
  - Larger chunk_size for complex topics, smaller for FAQ-style.
  - Higher top_k for broad queries, lower for specific lookups.
  - Lower threshold for recall, higher for precision.
"""

_RETRIEVAL_CONFIG_USER = """\
## Agent Scope
{scope}

## Document Summary
{doc_summary}

## Default Settings
chunk_size={chunk_size}, top_k={top_k}, threshold={threshold}

Suggest optimal retrieval parameters as JSON.
"""


# ── Helpers ───────────────────────────────────────────────

def _tools_catalogue_text() -> str:
    """Render the full tool registry as text for prompt injection."""
    lines: list[str] = []
    for tool in TOOL_REGISTRY.values():
        params = ", ".join(
            f"{k}: {v.get('type', 'any')}" for k, v in tool.parameters.items()
        )
        lines.append(f"- **{tool.name}**({params}): {tool.description}")
    return "\n".join(lines)


def _doc_summary(documents: list[Document]) -> str:
    """One-line-per-doc summary."""
    if not documents:
        return "(no documents)"
    lines = []
    for doc in documents:
        total_tokens = sum(c.token_estimate for c in doc.chunks)
        lines.append(f"- {doc.name} ({doc.doc_type.value}, {len(doc.chunks)} chunks, ~{total_tokens} tokens)")
    return "\n".join(lines)


# ── Tool selection ────────────────────────────────────────

def select_tools(
    requirements: Requirements,
    documents: list[Document],
) -> list[ToolSpec]:
    """Pick the tools this agent should have access to.

    Uses LLM judgement refined by user-requested tools.

    Parameters
    ----------
    requirements : Requirements
        The agent specification.
    documents : list[Document]
        The document corpus (to detect CSV files, etc.).

    Returns
    -------
    list[ToolSpec]
        Tool specifications for the agent definition.
    """
    # If the user explicitly requested tools, start there
    requested = requirements.tools_needed

    user_prompt = _TOOL_SELECTION_USER.format(
        scope=requirements.scope,
        must_answer=", ".join(requirements.must_answer_topics) or "(none)",
        tool_catalogue=_tools_catalogue_text(),
        requested_tools=", ".join(requested) if requested else "(none specified)",
    )

    try:
        selected_names = llm_json_call(
            _TOOL_SELECTION_SYSTEM,
            user_prompt,
            temperature=0.1,
            max_tokens=256,
        )
        if not isinstance(selected_names, list):
            selected_names = requested
    except Exception:
        selected_names = requested

    # Merge user-requested with LLM-selected (union, deduplicated)
    all_names = list(dict.fromkeys(requested + selected_names))

    # Deterministic domain/corpus guards so small models don't attach irrelevant tools
    has_csv = any(getattr(d.doc_type, "value", d.doc_type) == "csv" for d in documents)
    brief_text = f"{requirements.scope} {' '.join(requirements.must_answer_topics)}".lower()
    wants_weather = any(w in brief_text for w in ("weather", "forecast", "temperature", "wind", "climate", "meteo"))
    wants_calc = has_csv or any(w in brief_text for w in ("calculat", "price", "cost", "total", "discount", "sum", "budget", "math", "freight"))

    filtered_names = []
    for name in all_names:
        if name == "csv_lookup" and not has_csv:
            continue
        if name == "fetch_weather" and not wants_weather:
            continue
        if name == "calculate" and not wants_calc:
            continue
        filtered_names.append(name)

    # Resolve from registry
    tools = get_tools_by_names(filtered_names)
    return [
        ToolSpec(
            name=t.name,
            description=t.description,
            parameters=t.parameters,
        )
        for t in tools
    ]


# ── Retrieval config ─────────────────────────────────────

def configure_retrieval(
    requirements: Requirements,
    documents: list[Document],
) -> RetrievalConfig:
    """Generate an optimal retrieval configuration.

    Parameters
    ----------
    requirements : Requirements
        The agent specification.
    documents : list[Document]
        The document corpus.

    Returns
    -------
    RetrievalConfig
        Chunk size, top-k, and similarity threshold.
    """
    defaults = get_retrieval_defaults()

    user_prompt = _RETRIEVAL_CONFIG_USER.format(
        scope=requirements.scope,
        doc_summary=_doc_summary(documents),
        chunk_size=defaults.default_chunk_size,
        top_k=defaults.default_top_k,
        threshold=defaults.default_similarity_threshold,
    )

    try:
        raw = llm_json_call(
            _RETRIEVAL_CONFIG_SYSTEM,
            user_prompt,
            temperature=0.1,
            max_tokens=256,
        )
        raw_thresh = float(raw.get("similarity_threshold", defaults.default_similarity_threshold))
        # Clamp threshold to TF-IDF cosine range so small models don't starve retrieval
        calibrated_thresh = round(min(0.20, max(0.02, raw_thresh)), 3)
        return RetrievalConfig(
            chunk_size=int(raw.get("chunk_size", defaults.default_chunk_size)),
            top_k=int(raw.get("top_k", defaults.default_top_k)),
            similarity_threshold=calibrated_thresh,
        )
    except Exception:
        return RetrievalConfig(
            chunk_size=defaults.default_chunk_size,
            top_k=defaults.default_top_k,
            similarity_threshold=defaults.default_similarity_threshold,
        )


# ── System prompt generation ─────────────────────────────

def generate_system_prompt(
    requirements: Requirements,
    groundability: GroundabilityReport,
    tools: list[ToolSpec],
    output_contract: OutputContract,
) -> str:
    """Write a tailored system prompt for the agent.

    Parameters
    ----------
    requirements : Requirements
        What the agent should do.
    groundability : GroundabilityReport
        Coverage warnings to bake into the prompt.
    tools : list[ToolSpec]
        Tools the agent will have.
    output_contract : OutputContract
        Format / citation / refusal rules.

    Returns
    -------
    str
        The complete system prompt.
    """
    tools_desc = "\n".join(
        f"- {t.name}: {t.description}" for t in tools
    ) if tools else "(no tools available)"

    warnings_text = "\n".join(groundability.warnings) if groundability.warnings else "(none)"

    user_prompt = _SYSTEM_PROMPT_GENERATOR_USER.format(
        scope=requirements.scope,
        audience=requirements.audience,
        tone=requirements.tone,
        must_answer=", ".join(requirements.must_answer_topics) or "(none)",
        must_refuse=", ".join(requirements.must_refuse_topics) or "(none)",
        warnings=warnings_text,
        tools_desc=tools_desc,
        output_format=output_contract.response_format,
        citation_req="Citations required" if output_contract.citation_required else "No citations needed",
        refusal_behavior=output_contract.refusal_behavior,
        extra_instructions=requirements.extra_instructions or "(none)",
    )

    try:
        prompt = llm_call(
            _SYSTEM_PROMPT_GENERATOR_SYSTEM,
            user_prompt,
            temperature=0.4,
            max_tokens=2048,
        )
        if output_contract.citation_required and "square brackets" not in prompt.lower():
            prompt += (
                "\n\n## Citation & Grounding Rule\n"
                "- Always cite the exact source filename in square brackets (e.g., `[filename.txt]`) when stating facts.\n"
                "- Never fabricate facts not present in the retrieved context; politely refuse out-of-scope requests."
            )
        return prompt
    except Exception as exc:
        console.print(f"[red]System prompt generation failed: {exc}[/]")
        # Fallback: a reasonable generic prompt
        return (
            f"You are a helpful AI assistant specialised in: {requirements.scope}\n\n"
            f"Audience: {requirements.audience}\n"
            f"Tone: {requirements.tone}\n"
            f"You must answer questions about: {', '.join(requirements.must_answer_topics)}\n"
            f"You must refuse questions about: {', '.join(requirements.must_refuse_topics)}\n"
            f"Always cite your sources when possible."
        )


# ── Output contract ──────────────────────────────────────

def build_output_contract(requirements: Requirements) -> OutputContract:
    """Construct the output contract from requirements.

    Parameters
    ----------
    requirements : Requirements
        The agent specification.

    Returns
    -------
    OutputContract
        Format, citation, and refusal rules.
    """
    return OutputContract(
        response_format="markdown",
        citation_required=True,
        refusal_behavior=(
            f"If asked about topics outside your scope "
            f"({', '.join(requirements.must_refuse_topics) or 'off-topic subjects'}), "
            f"politely decline and explain that you are specialised in "
            f"{requirements.scope[:100]}."
        ),
        max_response_tokens=1024,
    )


# ── Main generator entry point ───────────────────────────

def generate_agent(
    requirements: Requirements,
    documents: list[Document],
    groundability: GroundabilityReport,
    *,
    agent_name: Optional[str] = None,
) -> AgentDefinition:
    """Generate a complete agent definition.

    This is the main entry point for the agent generator module.

    Parameters
    ----------
    requirements : Requirements
        Structured requirements from the intake interviewer.
    documents : list[Document]
        Loaded source documents.
    groundability : GroundabilityReport
        Coverage report from the groundability guard.
    agent_name : str | None
        Optional human-readable name for the agent.

    Returns
    -------
    AgentDefinition
        A fully specified agent blueprint.
    """
    console.print(Panel(
        "Generating agent definition…",
        title="🏗️  Agent Generator",
        border_style="magenta",
    ))

    # 1. Select tools
    console.print("[dim]Selecting tools…[/]")
    tools = select_tools(requirements, documents)
    console.print(f"  Tools: {[t.name for t in tools] or '(none)'}")

    # 2. Configure retrieval
    console.print("[dim]Configuring retrieval…[/]")
    retrieval_config = configure_retrieval(requirements, documents)
    console.print(
        f"  Retrieval: chunk_size={retrieval_config.chunk_size}, "
        f"top_k={retrieval_config.top_k}, "
        f"threshold={retrieval_config.similarity_threshold}"
    )

    # 3. Build output contract
    output_contract = build_output_contract(requirements)

    # 4. Generate system prompt
    console.print("[dim]Crafting system prompt…[/]")
    system_prompt = generate_system_prompt(
        requirements, groundability, tools, output_contract
    )

    # 5. Assemble the definition
    name = agent_name or f"forgeai-{requirements.scope[:30].lower().replace(' ', '-')}"

    definition = AgentDefinition(
        name=name,
        system_prompt=system_prompt,
        retrieval_config=retrieval_config,
        tools=tools,
        output_contract=output_contract,
        created_at=datetime.now(timezone.utc),
        metadata={
            "groundability_coverage": groundability.overall_coverage,
            "groundability_warnings": len(groundability.warnings),
            "document_count": len(documents),
            "total_chunks": sum(len(d.chunks) for d in documents),
        },
    )

    # Display result
    console.print(Panel(
        Syntax(system_prompt[:2000], "markdown", theme="monokai", word_wrap=True),
        title=f"📝 System Prompt for '{definition.name}'",
        border_style="green",
        subtitle=f"({len(system_prompt)} chars)" if len(system_prompt) > 2000 else None,
    ))

    console.print(Panel(
        f"[bold]Name:[/] {definition.name}\n"
        f"[bold]Tools:[/] {', '.join(t.name for t in definition.tools) or '(none)'}\n"
        f"[bold]Retrieval:[/] top_k={retrieval_config.top_k}, "
        f"threshold={retrieval_config.similarity_threshold}\n"
        f"[bold]Format:[/] {output_contract.response_format}\n"
        f"[bold]Citations:[/] {'required' if output_contract.citation_required else 'optional'}\n"
        f"[bold]Coverage:[/] {groundability.overall_coverage:.0%}",
        title="✅ Agent Definition Complete",
        border_style="green",
    ))

    return definition
