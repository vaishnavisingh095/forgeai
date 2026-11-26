"""
ForgeAI – Intake Interviewer.

Reads a user brief and (optionally) a document folder, then uses the
LLM to generate smart clarifying questions.  Operates in two modes:

  * **CLI mode** — prints questions and collects answers interactively.
  * **Auto mode** — the LLM answers its own questions using the document
    corpus, suitable for fully unattended runs.

Output: a structured :class:`~forgeai.models.Requirements` object.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from forgeai.document_loader import load_documents
from forgeai.llm import llm_call, llm_json_call
from forgeai.models import Document, Requirements

console = Console()

# ── Prompt templates ──────────────────────────────────────

_QUESTION_GENERATION_SYSTEM = """\
You are an expert AI-agent architect. A user has given you a brief describing
the agent they want built, along with an inventory of available source
documents.  Your job is to ask UP TO 5 short, smart clarifying questions
that will let you produce a precise Requirements specification.

Focus on:
  - Ambiguities in scope (what the agent should and should NOT do)
  - Target audience and tone
  - Specific topics the agent MUST handle vs. must REFUSE
  - Whether any tools (CSV lookup, calculator, weather, date) are needed
  - Any constraints not mentioned in the brief

Return a JSON array of strings — each string is one question.
Do NOT include numbering or prefixes.  Just the questions.
Example: ["What is the primary audience?", "Should the agent handle payroll questions?"]
"""

_QUESTION_GENERATION_USER = """\
## User Brief
{brief}

## Available Documents
{doc_summary}

Generate up to 5 clarifying questions as a JSON array of strings.
"""

_AUTO_ANSWER_SYSTEM = """\
You are answering clarifying questions on behalf of a user who provided a
brief and a set of documents.  Answer each question as accurately as possible
based on the brief and the document contents.  If the documents do not contain
enough information, make a reasonable assumption and note it.

Return a JSON array of strings — one answer per question, in the same order.
"""

_AUTO_ANSWER_USER = """\
## Brief
{brief}

## Document Contents (excerpts)
{doc_excerpts}

## Questions
{questions_list}

Answer each question. Return a JSON array of strings.
"""

_REQUIREMENTS_SYSTEM = """\
You are an expert AI-agent architect.  Given a brief, document inventory,
and a set of answered clarifying questions, produce a structured Requirements
JSON object with EXACTLY these fields:

{{
  "scope": "<one-paragraph description of what the agent does>",
  "audience": "<who will use this agent>",
  "tone": "<communication style: professional, casual, technical, friendly, etc.>",
  "must_answer_topics": ["<topic1>", "<topic2>", ...],
  "must_refuse_topics": ["<topic1>", "<topic2>", ...],
  "tools_needed": ["<tool_name>", ...],
  "extra_instructions": "<any additional instructions>"
}}

Available tools: csv_lookup, calculate, fetch_weather, current_date

ONLY include tools the agent genuinely needs based on the brief and documents.
An HR policy agent does NOT need fetch_weather.  A financial calculator agent
DOES need calculate.  Think carefully.

Return ONLY the JSON object, no extra text.
"""

_REQUIREMENTS_USER = """\
## Brief
{brief}

## Documents Available
{doc_summary}

## Clarifying Q&A
{qa_pairs}

Produce the Requirements JSON object.
"""


# ── Helpers ───────────────────────────────────────────────

def _doc_summary(documents: list[Document]) -> str:
    """One-line-per-doc summary for prompt injection."""
    if not documents:
        return "(no documents provided)"
    lines = []
    for doc in documents:
        lines.append(
            f"- {doc.name} ({doc.doc_type.value}, {len(doc.chunks)} chunks, "
            f"~{sum(c.token_estimate for c in doc.chunks)} tokens)"
        )
    return "\n".join(lines)


def _doc_excerpts(documents: list[Document], max_chars: int = 8000) -> str:
    """Concatenated excerpts for auto-answer context."""
    parts: list[str] = []
    total = 0
    for doc in documents:
        header = f"\n### {doc.name}\n"
        parts.append(header)
        total += len(header)
        for chunk in doc.chunks:
            if total + len(chunk.text) > max_chars:
                parts.append("... (truncated) ...")
                return "".join(parts)
            parts.append(chunk.text + "\n")
            total += len(chunk.text) + 1
    return "".join(parts)


def _format_qa(questions: list[str], answers: list[str]) -> str:
    """Format Q&A pairs for the requirements prompt."""
    pairs: list[str] = []
    for i, (q, a) in enumerate(zip(questions, answers), 1):
        pairs.append(f"Q{i}: {q}\nA{i}: {a}")
    return "\n\n".join(pairs)


# ── Public API ────────────────────────────────────────────

def generate_questions(
    brief: str,
    documents: list[Document],
) -> list[str]:
    """Use the LLM to generate up to 5 clarifying questions.

    Parameters
    ----------
    brief : str
        The user's raw brief / description of the desired agent.
    documents : list[Document]
        Pre-loaded documents (may be empty).

    Returns
    -------
    list[str]
        A list of question strings.
    """
    user_prompt = _QUESTION_GENERATION_USER.format(
        brief=brief,
        doc_summary=_doc_summary(documents),
    )
    try:
        questions = llm_json_call(
            _QUESTION_GENERATION_SYSTEM,
            user_prompt,
            temperature=0.5,
        )
        if isinstance(questions, list):
            return [str(q) for q in questions[:5]]
    except Exception as exc:
        console.print(f"[red]Error generating questions: {exc}[/]")
    return []


def collect_answers_cli(questions: list[str]) -> list[str]:
    """Interactively ask the user each question in the terminal.

    Parameters
    ----------
    questions : list[str]
        Questions generated by :func:`generate_questions`.

    Returns
    -------
    list[str]
        The user's answers, one per question.
    """
    console.print(Panel(
        "[bold cyan]Clarifying Questions[/]\n"
        "Please answer the following to refine the agent specification.\n"
        "Press Enter to skip any question.",
        title="🔍 Intake Interview",
        border_style="cyan",
    ))
    answers: list[str] = []
    for i, question in enumerate(questions, 1):
        answer = Prompt.ask(f"[bold]{i}.[/] {question}", default="(skipped)")
        answers.append(answer)
    return answers


def collect_answers_auto(
    questions: list[str],
    brief: str,
    documents: list[Document],
) -> list[str]:
    """Have the LLM answer its own questions using the documents.

    Parameters
    ----------
    questions : list[str]
        Questions to answer.
    brief : str
        The user's original brief.
    documents : list[Document]
        Source documents for context.

    Returns
    -------
    list[str]
        LLM-generated answers.
    """
    if not questions:
        return []

    questions_text = "\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1))
    user_prompt = _AUTO_ANSWER_USER.format(
        brief=brief,
        doc_excerpts=_doc_excerpts(documents),
        questions_list=questions_text,
    )
    try:
        answers = llm_json_call(
            _AUTO_ANSWER_SYSTEM,
            user_prompt,
            temperature=0.3,
        )
        if isinstance(answers, list):
            return [str(a) for a in answers]
    except Exception as exc:
        console.print(f"[yellow]⚠ Auto-answer failed: {exc}[/]")
    return ["(no answer available)"] * len(questions)


def synthesize_requirements(
    brief: str,
    documents: list[Document],
    questions: list[str],
    answers: list[str],
) -> Requirements:
    """Combine brief, docs, and Q&A into a structured Requirements object.

    Parameters
    ----------
    brief : str
        The user's original brief.
    documents : list[Document]
        Source documents.
    questions : list[str]
        Clarifying questions asked.
    answers : list[str]
        Answers provided (by user or auto).

    Returns
    -------
    Requirements
        A validated Pydantic requirements model.
    """
    user_prompt = _REQUIREMENTS_USER.format(
        brief=brief,
        doc_summary=_doc_summary(documents),
        qa_pairs=_format_qa(questions, answers),
    )
    try:
        raw = llm_json_call(
            _REQUIREMENTS_SYSTEM,
            user_prompt,
            temperature=0.2,
        )
        return Requirements(**raw)
    except Exception as exc:
        console.print(f"[red]Error synthesizing requirements: {exc}[/]")
        # Return a minimal requirements from the brief alone
        return Requirements(
            scope=brief,
            audience="general",
            tone="professional",
        )


def run_intake(
    brief: str,
    document_folder: Optional[str | Path] = None,
    *,
    auto: bool = False,
) -> Requirements:
    """Run the full intake interview pipeline.

    Parameters
    ----------
    brief : str
        A natural-language description of the desired agent.
    document_folder : str | Path | None
        Path to a folder of source documents.  Can be ``None`` for
        a document-free agent.
    auto : bool
        When *True*, the LLM answers its own clarifying questions
        (unattended mode).  When *False*, questions are asked in
        the terminal.

    Returns
    -------
    Requirements
        The structured specification for the agent.
    """
    console.print(Panel(
        f"[bold]Brief:[/] {brief[:200]}{'…' if len(brief) > 200 else ''}",
        title="📋 ForgeAI Intake",
        border_style="blue",
    ))

    # Load documents if a folder was provided
    documents: list[Document] = []
    if document_folder:
        documents = load_documents(document_folder)

    # Generate clarifying questions
    console.print("[dim]Generating clarifying questions…[/]")
    questions = generate_questions(brief, documents)

    if not questions:
        console.print("[yellow]No clarifying questions generated — proceeding with brief only.[/]")
        return synthesize_requirements(brief, documents, [], [])

    # Collect answers
    if auto:
        console.print("[dim]Auto-answering questions from documents…[/]")
        answers = collect_answers_auto(questions, brief, documents)
    else:
        answers = collect_answers_cli(questions)

    # Display Q&A summary
    table = Table(title="Interview Summary", show_lines=True)
    table.add_column("Q", style="cyan", width=50)
    table.add_column("A", style="green", width=50)
    for q, a in zip(questions, answers):
        table.add_row(q, a)
    console.print(table)

    # Synthesize requirements
    console.print("[dim]Synthesizing requirements…[/]")
    requirements = synthesize_requirements(brief, documents, questions, answers)

    console.print(Panel(
        f"[bold]Scope:[/] {requirements.scope}\n"
        f"[bold]Audience:[/] {requirements.audience}\n"
        f"[bold]Tone:[/] {requirements.tone}\n"
        f"[bold]Must-answer:[/] {', '.join(requirements.must_answer_topics) or '(none)'}\n"
        f"[bold]Must-refuse:[/] {', '.join(requirements.must_refuse_topics) or '(none)'}\n"
        f"[bold]Tools:[/] {', '.join(requirements.tools_needed) or '(none)'}",
        title="✅ Requirements",
        border_style="green",
    ))

    return requirements
