# ForgeAI — Architectural & Engineering Decisions

This document records the key design trade-offs made in ForgeAI and the rationale behind each choice.

---

## 1. Declarative Agent Definition (`agent_definition.json`)
- **Decision:** Separate the *blueprint* of the generated agent from the *runtime* (`forgeai/runner.py`).
- **Rationale:** Making the agent a pure JSON artifact (`system_prompt`, `retrieval_config`, `tools`, `output_contract`) allows the optimizer loop to apply surgical diffs to individual fields, enables regression testing across versions, and lets any generic runner load and execute the agent without code generation.

## 2. Minimal Tool Selection as a First-Class Constraint
- **Decision:** `agent_generator.py` explicitly filters the 4-tool registry (`csv_lookup`, `calculate`, `fetch_weather`, `current_date`) using `Requirements` + document types rather than attaching all tools by default.
- **Rationale:** Attaching irrelevant tools (e.g., `fetch_weather` on an HR policy agent) increases tool-call hallucination and violates least-privilege design.

## 3. Groundability Guard Before Generation
- **Decision:** Run `groundability_guard.py` immediately after intake and *before* agent generation, combining deterministic keyword overlap with LLM verification.
- **Rationale:** If a brief asks for topics absent from the document folder, generating an agent without flagging the gap encourages hallucination. Surfacing `CoverageEntry` warnings early lets the system prompt explicitly constrain or refuse unsupported topics.

## 4. Local TF-IDF Retrieval Over External Vector Databases
- **Decision:** Use `scikit-learn` `TfidfVectorizer` + cosine similarity (`forgeai/retrieval.py`) instead of Chroma, FAISS, or Qdrant.
- **Rationale:** Zero external services, zero native compilation/GPU dependencies, deterministic indexing in milliseconds, and clean parameterization (`top_k`, `similarity_threshold`, `chunk_size`) that the critic-optimizer loop can directly tune when `retrieval_miss` failures occur.

## 5. Bias-Defended Hybrid Judge (`judge.py`)
- **Decision:** Combine deterministic checks (keyword fact matching, citation regex, refusal phrase detection) with an LLM-as-judge hardened against three known failure modes:
  1. **Position bias:** Randomize the presentation order of reference facts vs. candidate response.
  2. **Self-preference bias:** Use a distinct, strict QA Auditor system persona separated from the agent generator.
  3. **Verbosity bias:** Normalize response length before LLM comparison so verbose answers are not rewarded over concise, accurate ones.
- **Rationale:** Relying purely on an unconstrained LLM-as-judge with a small model causes inflated pass rates and unreliable optimization signals.

## 6. Targeted Critic-Optimizer Patches Instead of Full Regeneration
- **Decision:** Classify every failed eval case into one of four root causes (`retrieval_miss`, `prompt_defect`, `hallucination`, `wrong_refusal`) and apply a targeted mutation to `retrieval_config` or `system_prompt` (capped at 3 iterations, with early stopping on plateau).
- **Rationale:** Full prompt regeneration often fixes one failure while breaking three previously passing cases. Targeted patches keep changes minimal, explainable, and auditable in `iteration_logs/`.

## 7. Provider-Agnostic LLM Layer (`litellm` + Ollama Fallback)
- **Decision:** Route all LLM calls through `forgeai/llm.py` using `litellm`, with automatic fallback to local Ollama REST (`http://localhost:11434`).
- **Rationale:** Supports both hosted APIs and local open-weight models by changing a single line in `config.yaml`, while centralizing retry logic, JSON extraction, and token accounting.

## 8. Safe Arithmetic Tool (`calculate`)
- **Decision:** Implement `calculate` using Python's `ast` module with an explicit whitelist of arithmetic operators rather than `eval()`.
- **Rationale:** Prevents arbitrary code execution when an LLM-generated agent invokes math calculations on user-supplied numbers.

## 9. Honest Reporting Over Inflated Metrics
- **Decision:** `reporter.py` explicitly surfaces every remaining failure, its failure category, and why the optimizer did not resolve it (e.g., document ambiguity, groundability gap, or plateau).
- **Rationale:** A trustworthy agent factory must surface its own limitations rather than hiding behind a synthetic 100% score.
