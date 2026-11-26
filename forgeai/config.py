"""
ForgeAI – Configuration loader.

Reads ``config.yaml`` from the package root (one level above the
``forgeai/`` package directory) and exposes its contents as typed
helpers.  Falls back to sensible defaults when the file is absent.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

# ── Typed sub-models ──────────────────────────────────────

class ModelConfig(BaseModel):
    """LLM provider + model settings."""
    provider: str = Field("openai", description="Primary LLM provider")
    name: str = Field("gpt-4o-mini", description="Model name / identifier")
    temperature: float = Field(0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(4096, ge=1)
    fallback_provider: str = Field("ollama", description="Provider to try when primary fails")
    fallback_name: str = Field("llama3", description="Fallback model name")


class BudgetConfig(BaseModel):
    """Spend / iteration guardrails."""
    max_iterations: int = Field(5, ge=1)
    token_limit: int = Field(500_000, ge=1)


class RetrievalDefaults(BaseModel):
    """Default retrieval / chunking settings."""
    default_chunk_size: int = Field(500, ge=50)
    default_chunk_overlap: int = Field(50, ge=0)
    default_top_k: int = Field(5, ge=1)
    default_similarity_threshold: float = Field(0.4, ge=0.0, le=1.0)


class ForgeConfig(BaseModel):
    """Top-level configuration container."""
    model: ModelConfig = Field(default_factory=ModelConfig)
    budget: BudgetConfig = Field(default_factory=BudgetConfig)
    retrieval: RetrievalDefaults = Field(default_factory=RetrievalDefaults)
    tools: list[dict[str, Any]] = Field(default_factory=list)


# ── Loader ────────────────────────────────────────────────

_CONFIG_CACHE: Optional[ForgeConfig] = None


def _locate_config_file() -> Path:
    """Find ``config.yaml`` by walking up from the package directory."""
    # 1. Explicit env override
    env_path = os.environ.get("FORGEAI_CONFIG")
    if env_path:
        return Path(env_path)

    # 2. Package root (parent of forgeai/)
    pkg_dir = Path(__file__).resolve().parent          # .../forgeai/
    root_dir = pkg_dir.parent                          # .../
    candidate = root_dir / "config.yaml"
    if candidate.is_file():
        return candidate

    # 3. CWD as last resort
    cwd_candidate = Path.cwd() / "config.yaml"
    if cwd_candidate.is_file():
        return cwd_candidate

    return candidate  # will trigger the fallback branch if missing


def load_config(*, force_reload: bool = False) -> ForgeConfig:
    """Load and cache the YAML configuration.

    Parameters
    ----------
    force_reload:
        When *True*, bypass the in-process cache and re-read from disk.

    Returns
    -------
    ForgeConfig
        A validated configuration object.
    """
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None and not force_reload:
        return _CONFIG_CACHE

    config_path = _locate_config_file()

    if config_path.is_file():
        with open(config_path, "r", encoding="utf-8") as fh:
            raw: dict = yaml.safe_load(fh) or {}
    else:
        raw = {}

    _CONFIG_CACHE = ForgeConfig(**raw)
    return _CONFIG_CACHE


def get_model_config() -> ModelConfig:
    """Convenience accessor for model settings."""
    return load_config().model


def get_budget_config() -> BudgetConfig:
    """Convenience accessor for budget settings."""
    return load_config().budget


def get_retrieval_defaults() -> RetrievalDefaults:
    """Convenience accessor for retrieval defaults."""
    return load_config().retrieval


def get_tool_definitions() -> list[dict[str, Any]]:
    """Return the raw tool definitions from config.yaml."""
    return load_config().tools
