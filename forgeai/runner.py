"""
ForgeAI – Generic agent runner.

Loads an AgentDefinition (produced by the factory pipeline), sets up
TF-IDF retrieval over documents, attaches the requested tools, and
runs an interactive REPL or answers a single query.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.table import Table

from forgeai.models import AgentDefinition, ToolSpec
from forgeai.retrieval import RetrievalEngine, RetrievalResult

logger = logging.getLogger(__name__)
console = Console()


# ═══════════════════════════════════════════════════════════════
#  Tool dispatcher
# ═══════════════════════════════════════════════════════════════

def _dispatch_tool(tool_name: str, arguments: dict[str, Any]) -> str:
    """Execute a tool by name and return its string result.

    Import the registry lazily so runner.py can be tested even when
    the full tool suite is not installed.
    """
    try:
        from forgeai.tools import TOOL_REGISTRY
        tool_obj = TOOL_REGISTRY.get(tool_name)
        if tool_obj is None:
            return f"[tool error] Unknown tool: {tool_name}"
        fn = tool_obj.fn if hasattr(tool_obj, "fn") else tool_obj
        return str(fn(**arguments))
    except Exception as exc:
        return f"[tool error] {tool_name}: {exc}"


# ═══════════════════════════════════════════════════════════════
#  Agent Runner
# ═══════════════════════════════════════════════════════════════

class AgentRunner:
    """Load an agent definition + documents and serve queries."""

    def __init__(
        self,
        definition: AgentDefinition,
        retrieval: RetrievalEngine,
        *,
        verbose: bool = False,
    ) -> None:
        self.definition = definition
        self.retrieval = retrieval
        self.verbose = verbose
        self._history: list[dict[str, str]] = []

    # ── Core query ────────────────────────────────────────────

    def answer(self, question: str) -> str:
        """Answer a user question using retrieval + LLM + tools."""
        from forgeai.llm import llm_call

        # 1. Retrieve relevant chunks
        hits = self.retrieval.query(question)
        context_block = self._format_context(hits)

        # 2. Build tool descriptions for the LLM
        tool_block = self._format_tools()

        # 3. Assemble messages
        system_prompt = self.definition.system_prompt
        if context_block:
            system_prompt += (
                "\n\n## Retrieved Context\n"
                "Use ONLY the following document excerpts to answer. "
                "ALWAYS cite the exact source filename in square brackets (e.g. [leave_policy.txt], [supplier_terms.txt]) "
                "for every fact you state. If the excerpts do not contain the answer or the question is out of scope, "
                "politely refuse and state what is missing.\n\n"
                + context_block
            )
        if tool_block:
            system_prompt += (
                "\n\n## Available Tools\n"
                "You may call tools by responding with a JSON block: "
                '```json\n{"tool": "<name>", "arguments": {…}}\n```\n'
                "The runner will execute the tool and feed the result back.\n\n"
                + tool_block
            )

        user_msg = question

        # Include recent history for multi-turn context
        history_block = ""
        for turn in self._history[-6:]:  # keep last 3 exchanges
            history_block += f"User: {turn['user']}\nAssistant: {turn['assistant']}\n\n"
        if history_block:
            user_msg = f"## Conversation History\n{history_block}## Current Question\n{question}"

        try:
            response = llm_call(
                system_prompt=system_prompt,
                user_prompt=user_msg,
                temperature=0.3,
                max_tokens=self.definition.output_contract.max_response_tokens,
            )
        except Exception as exc:
            logger.error("LLM call failed: %s", exc)
            return f"⚠️  I encountered an error processing your question: {exc}"

        # 4. Check if the response contains a tool call
        response = self._handle_tool_calls(response, system_prompt, user_msg)

        # 5. Record history
        self._history.append({"user": question, "assistant": response})

        return response

    # ── Tool handling ─────────────────────────────────────────

    def _handle_tool_calls(self, response: str, system_prompt: str, user_msg: str) -> str:
        """Detect and execute tool call JSON blocks in the response."""
        import re

        pattern = r'```json\s*\n?\s*\{["\s]*tool["\s]*:.*?\}\s*\n?```'
        match = re.search(pattern, response, re.DOTALL)
        if not match:
            return response

        try:
            json_str = match.group().strip().strip('`').strip()
            if json_str.startswith("json"):
                json_str = json_str[4:].strip()
            call = json.loads(json_str)
            tool_name = call.get("tool", "")
            arguments = call.get("arguments", {})

            tool_result = _dispatch_tool(tool_name, arguments)

            if self.verbose:
                console.print(f"  [dim]🔧 Tool: {tool_name}({arguments}) → {tool_result[:200]}[/dim]")

            # Feed tool result back to LLM
            from forgeai.llm import llm_call

            followup_prompt = (
                f"{user_msg}\n\n"
                f"## Tool Result\n"
                f"Tool `{tool_name}` returned:\n```\n{tool_result}\n```\n\n"
                "Now provide the final answer incorporating this tool result."
            )
            final_response = llm_call(
                system_prompt=system_prompt,
                user_prompt=followup_prompt,
                temperature=0.3,
                max_tokens=self.definition.output_contract.max_response_tokens,
            )
            return final_response

        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.debug("Tool call parse failed: %s", exc)
            return response

    # ── Formatting helpers ────────────────────────────────────

    @staticmethod
    def _format_context(hits: list[RetrievalResult]) -> str:
        if not hits:
            return ""
        parts = []
        for i, hit in enumerate(hits, 1):
            parts.append(
                f"### Source: {hit.source_doc} (chunk {hit.chunk_index}, "
                f"relevance: {hit.score:.2f})\n{hit.chunk_text}"
            )
        return "\n\n".join(parts)

    def _format_tools(self) -> str:
        if not self.definition.tools:
            return ""
        parts = []
        for tool in self.definition.tools:
            params_desc = ", ".join(
                f"{k}: {v}" for k, v in tool.parameters.items()
            ) if tool.parameters else "none"
            parts.append(f"- **{tool.name}**: {tool.description} | Params: {params_desc}")
        return "\n".join(parts)


# ═══════════════════════════════════════════════════════════════
#  CLI helpers
# ═══════════════════════════════════════════════════════════════

def load_agent(agent_path: str | Path) -> AgentDefinition:
    """Load an AgentDefinition from a JSON file."""
    path = Path(agent_path)
    if not path.exists():
        raise FileNotFoundError(f"Agent definition not found: {path}")
    with open(path) as f:
        data = json.load(f)
    return AgentDefinition(**data)


def build_retrieval(doc_folder: str | Path, definition: AgentDefinition | None = None) -> RetrievalEngine:
    """Build a RetrievalEngine from a document folder.

    Uses the agent definition's retrieval_config if provided.
    """
    from forgeai.document_loader import load_folder

    docs = load_folder(str(doc_folder))

    top_k = 5
    threshold = 0.3
    if definition and definition.retrieval_config:
        top_k = definition.retrieval_config.top_k
        threshold = definition.retrieval_config.similarity_threshold

    engine = RetrievalEngine(top_k=top_k, similarity_threshold=threshold)
    n = engine.index(docs)
    console.print(f"  📚 Indexed [bold]{n}[/bold] chunks from [bold]{len(docs)}[/bold] documents.")
    return engine


def run_interactive(runner: AgentRunner) -> None:
    """Run the interactive REPL chat loop."""
    console.print()
    console.print(
        Panel.fit(
            f"[bold green]{runner.definition.name}[/bold green]\n"
            f"[dim]Type your questions below. Enter 'quit' or 'exit' to leave.[/dim]",
            title="🤖 ForgeAI Agent Chat",
            border_style="green",
        )
    )
    console.print()

    while True:
        try:
            question = Prompt.ask("[bold cyan]You[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye![/dim]")
            break

        if question.strip().lower() in ("quit", "exit", "q"):
            console.print("[dim]Goodbye![/dim]")
            break

        if not question.strip():
            continue

        console.print()
        with console.status("[bold yellow]Thinking…[/bold yellow]"):
            response = runner.answer(question)

        console.print(Panel(Markdown(response), title="🤖 Agent", border_style="blue"))
        console.print()


def run_single_query(runner: AgentRunner, question: str) -> str:
    """Run a single query and print the response."""
    with console.status("[bold yellow]Thinking…[/bold yellow]"):
        response = runner.answer(question)
    console.print(Panel(Markdown(response), title="🤖 Agent", border_style="blue"))
    return response
