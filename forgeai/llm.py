"""
ForgeAI – LLM abstraction layer.

Every LLM interaction in the system goes through :func:`llm_call` or
:func:`llm_json_call`.  Swapping providers only requires changing
``config.yaml`` — no call-site changes needed.

Provider priority:
  1. ``litellm`` (supports 100+ providers via a single interface).
  2. Direct ``ollama`` REST fallback for local models.

Both functions include exponential-backoff retry logic and cumulative
token accounting exposed via :func:`get_token_usage`.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Optional

from pydantic import ValidationError
from rich.console import Console

from forgeai.config import get_model_config, ModelConfig

console = Console(stderr=True)

# ── Token accounting ──────────────────────────────────────

_total_prompt_tokens: int = 0
_total_completion_tokens: int = 0


def get_token_usage() -> dict[str, int]:
    """Return cumulative token usage across all calls in this process."""
    return {
        "prompt_tokens": _total_prompt_tokens,
        "completion_tokens": _total_completion_tokens,
        "total_tokens": _total_prompt_tokens + _total_completion_tokens,
    }


def reset_token_usage() -> None:
    """Reset the token counters (useful between pipeline runs)."""
    global _total_prompt_tokens, _total_completion_tokens
    _total_prompt_tokens = 0
    _total_completion_tokens = 0


# ── Internal helpers ──────────────────────────────────────

def _estimate_tokens(text: str) -> int:
    """Rough token estimate: 1 token ≈ 4 characters."""
    return max(1, len(text) // 4)


def _call_litellm(
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
) -> tuple[str, int, int]:
    """Call litellm and return (content, prompt_tok, completion_tok)."""
    import litellm  # deferred so the module loads even without litellm

    response = litellm.completion(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    content = response.choices[0].message.content or ""
    usage = getattr(response, "usage", None)
    p_tok = getattr(usage, "prompt_tokens", 0) or _estimate_tokens(
        " ".join(m["content"] for m in messages)
    )
    c_tok = getattr(usage, "completion_tokens", 0) or _estimate_tokens(content)
    return content, p_tok, c_tok


def _call_ollama(
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
) -> tuple[str, int, int]:
    """Fallback: call a local Ollama instance via its REST API."""
    import httpx  # type: ignore

    base_url = "http://localhost:11434"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }
    resp = httpx.post(f"{base_url}/api/chat", json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    content = data.get("message", {}).get("content", "")
    p_tok = _estimate_tokens(" ".join(m["content"] for m in messages))
    c_tok = _estimate_tokens(content)
    return content, p_tok, c_tok


def _dispatch(
    cfg: ModelConfig,
    messages: list[dict[str, str]],
    temperature: Optional[float],
    max_tokens: Optional[int],
    *,
    use_fallback: bool = False,
) -> tuple[str, int, int]:
    """Route to the right backend based on config."""
    provider = cfg.fallback_provider if use_fallback else cfg.provider
    model_name = cfg.fallback_name if use_fallback else cfg.name
    temp = temperature if temperature is not None else cfg.temperature
    mtok = max_tokens if max_tokens is not None else cfg.max_tokens

    if provider == "ollama":
        return _call_ollama(model_name, messages, temp, mtok)
    else:
        # litellm handles openai / anthropic / azure / etc.
        qualified = model_name if "/" in model_name else f"{provider}/{model_name}"
        return _call_litellm(qualified, messages, temp, mtok)


# ── Public API ────────────────────────────────────────────

def llm_call(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    max_retries: int = 3,
    retry_delay: float = 2.0,
) -> str:
    """Send a prompt pair to the configured LLM and return the response text.

    Parameters
    ----------
    system_prompt : str
        The system-level instruction.
    user_prompt : str
        The user-level query or task.
    temperature : float | None
        Override the config temperature for this call.
    max_tokens : int | None
        Override the config max_tokens for this call.
    max_retries : int
        Number of retry attempts (with exponential back-off).
    retry_delay : float
        Initial delay in seconds between retries.

    Returns
    -------
    str
        The model's response text.

    Raises
    ------
    RuntimeError
        If all retries (including fallback provider) are exhausted.
    """
    global _total_prompt_tokens, _total_completion_tokens

    cfg = get_model_config()
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    last_error: Optional[Exception] = None

    # Try primary provider with retries
    for attempt in range(max_retries):
        try:
            content, p_tok, c_tok = _dispatch(
                cfg, messages, temperature, max_tokens, use_fallback=False
            )
            _total_prompt_tokens += p_tok
            _total_completion_tokens += c_tok
            return content
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            console.print(
                f"[yellow]⚠ LLM call attempt {attempt + 1}/{max_retries} failed: {exc}[/]"
            )
            if attempt < max_retries - 1:
                time.sleep(retry_delay * (2 ** attempt))

    # Try fallback provider
    console.print("[yellow]⚠ Primary provider exhausted, trying fallback…[/]")
    for attempt in range(max_retries):
        try:
            content, p_tok, c_tok = _dispatch(
                cfg, messages, temperature, max_tokens, use_fallback=True
            )
            _total_prompt_tokens += p_tok
            _total_completion_tokens += c_tok
            return content
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            console.print(
                f"[yellow]⚠ Fallback attempt {attempt + 1}/{max_retries} failed: {exc}[/]"
            )
            if attempt < max_retries - 1:
                time.sleep(retry_delay * (2 ** attempt))

    raise RuntimeError(
        f"All LLM call attempts exhausted. Last error: {last_error}"
    )


def llm_json_call(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    max_retries: int = 3,
    retry_delay: float = 2.0,
) -> Any:
    """Like :func:`llm_call`, but parses the response as JSON.

    The function first tries ``json.loads`` on the raw response.  If that
    fails it looks for a fenced JSON block (`` ```json ... ``` ``) and
    parses that instead.

    Returns
    -------
    Any
        The parsed JSON value (usually a dict or list).

    Raises
    ------
    ValueError
        If no valid JSON can be extracted after all retries.
    RuntimeError
        If the underlying LLM calls all fail.
    """
    for parse_attempt in range(max_retries):
        raw = llm_call(
            system_prompt,
            user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=max_retries,
            retry_delay=retry_delay,
        )

        # Try direct parse
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass

        # Try extracting from fenced code block
        match = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass

        # Try stripping leading/trailing non-JSON text
        for start_char, end_char in [("{", "}"), ("[", "]")]:
            start_idx = raw.find(start_char)
            end_idx = raw.rfind(end_char)
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                try:
                    return json.loads(raw[start_idx : end_idx + 1])
                except json.JSONDecodeError:
                    continue

        console.print(
            f"[yellow]⚠ JSON parse attempt {parse_attempt + 1}/{max_retries} failed, retrying…[/]"
        )

    raise ValueError(
        f"Failed to extract valid JSON from LLM response after {max_retries} attempts. "
        f"Last raw response (first 500 chars): {raw[:500]}"
    )


async def async_llm_call(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    max_retries: int = 3,
    retry_delay: float = 2.0,
) -> str:
    """Async wrapper around :func:`llm_call` using ``asyncio.to_thread``."""
    import asyncio

    return await asyncio.to_thread(
        llm_call,
        system_prompt,
        user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=max_retries,
        retry_delay=retry_delay,
    )


async def async_llm_json_call(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    max_retries: int = 3,
    retry_delay: float = 2.0,
) -> Any:
    """Async wrapper around :func:`llm_json_call` using ``asyncio.to_thread``."""
    import asyncio

    return await asyncio.to_thread(
        llm_json_call,
        system_prompt,
        user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=max_retries,
        retry_delay=retry_delay,
    )
