# ForgeAI — System Architecture

## 1. Overview

**ForgeAI** is an automated agent factory that takes a one-paragraph brief and a folder of heterogeneous documents (PDF, CSV, TXT, MD) and autonomously produces, evaluates, optimizes, and ships a runnable, grounded AI agent alongside an honest quality report.

The system is designed for **unattended execution on unseen briefs and document folders**, even when backed by small or imperfect open models. Every stage enforces explicit data contracts (`Pydantic v2`), deterministic guardrails, and traceable artifacts.

---

## 2. End-to-End Pipeline

```mermaid
flowchart TD
    Brief[One-Paragraph Brief] --> Intake[1. Intake Interviewer]
    Docs[Document Folder: PDF / CSV / TXT / MD] --> Loader[Document Loader & Chunker]
    Loader --> Intake
    Intake --> Req[requirements.json]

    Req --> Guard[2. Groundability Guard]
    Loader --> Guard
    Guard --> GuardRep[groundability_report.json]

    Req --> Gen[3. Agent Generator]
    GuardRep --> Gen
    ToolReg[Tool Registry: 4 Tools] --> Gen
    Gen --> AgentDef[agent_definition.json]

    Loader --> EvalGen[4. Eval Generator 20+ Cases]
    EvalGen --> EvalSet[eval_set.json]

    AgentDef --> Loop
    EvalSet --> Loop

    subgraph Loop [5 & 6. Judge + Critic-Optimizer Loop - Max 3 Iterations]
        Runner[AgentRunner + TF-IDF Retrieval] --> Judge[Bias-Defended Judge]
        Judge --> ScoreCard[ScoreCard]
        ScoreCard -->|Pass >= 0.85 or Plateau or Max Iters| ExitLoop[Finalize]
        ScoreCard -->|Failures Remaining| Classify[Classify Failures]
        Classify -->|retrieval_miss / prompt_defect / hallucination / wrong_refusal| Patch[Apply Targeted Fix]
        Patch --> AgentDef
    end

    ExitLoop --> Reporter[7. Honest Quality Reporter]
    Reporter --> FinalRep[report.md + quality_report.json + scorecard.json]
    AgentDef --> ProdRunner[8. Generic CLI / Streamlit Chat Runner]
```

---

## 3. Module Breakdown

| Module | File | Responsibility |
| :--- | :--- | :--- |
| **Data Contracts** | `forgeai/models.py` | Pydantic v2 models (`Document`, `Chunk`, `Requirements`, `GroundabilityReport`, `AgentDefinition`, `EvalSet`, `JudgeResult`, `ScoreCard`, `IterationLog`, `QualityReport`). |
| **Configuration** | `forgeai/config.py`, `config.yaml` | Loads model provider settings, token budgets, max iterations, and tool registry metadata. |
| **LLM Abstraction** | `forgeai/llm.py` | Provider-agnostic wrapper via `litellm` with local `ollama` REST fallback, exponential-backoff retries, JSON extraction, sync/async interfaces, and cumulative token tracking. |
| **Document Loader** | `forgeai/document_loader.py` | Extracts text from `.pdf` (`pdfplumber`), `.csv` (`pandas`), `.txt`, and `.md`, and splits text into overlapping ~500-token chunks. |
| **Retrieval Engine** | `forgeai/retrieval.py` | In-memory TF-IDF (`scikit-learn`) + cosine similarity index over document chunks, parameterized by `top_k` and `similarity_threshold`. |
| **Tool Registry** | `forgeai/tools.py` | Provides 4 sandboxed tools: `csv_lookup`, `calculate` (AST-based safe math), `fetch_weather` (Open-Meteo HTTP API), and `current_date`. |
| **Intake Interviewer** | `forgeai/intake_interviewer.py` | Inspects brief + document excerpts, generates up to 5 clarifying questions (interactive CLI or auto-answered from docs), and synthesizes `Requirements`. |
| **Groundability Guard** | `forgeai/groundability_guard.py` | Verifies every `must_answer_topic` against document chunks using keyword overlap + LLM verification; flags unsupported requirements before generation. |
| **Agent Generator** | `forgeai/agent_generator.py` | Produces `AgentDefinition`: tailored system prompt, retrieval parameters, minimal tool subset, and output contract. |
| **Eval Generator** | `forgeai/eval_generator.py` | Synthesizes $\ge 20$ test cases across `answerable_grounded`, `out_of_scope`, and `edge_cases` directly from document chunks. |
| **Bias-Defended Judge** | `forgeai/judge.py` | Scores each case on groundedness, factual accuracy, and refusal correctness using deterministic checks + bias-defended LLM-as-judge. |
| **Critic-Optimizer Loop** | `forgeai/optimizer_loop.py` | Classifies failures into 4 categories and applies targeted patches (max 3 iterations) with plateau detection and full change logging. |
| **Honest Reporter** | `forgeai/reporter.py` | Produces `report.md` and `quality_report.json` with per-iteration scorecards, change logs, and candid analysis of remaining failures. |
| **Orchestrator** | `forgeai/factory.py` | Coordinates all stages, persists every artifact to `output_dir`, and handles stage-level errors gracefully. |
| **Generic Runner & UI** | `forgeai/runner.py`, `main.py`, `ui/app.py` | Loads any `agent_definition.json` for CLI chat, single-query execution, or Streamlit web UI. |

---

## 4. Artifact Directory Layout

Each factory run writes a self-contained, auditable artifact bundle:

```text
output/<run_name>/
├── requirements.json           # Scope, audience, tone, must-answer & must-refuse topics
├── groundability_report.json   # Per-topic document coverage & gap warnings
├── agent_definition.json       # System prompt, retrieval config, selected tools, output contract
├── eval_set.json               # 20+ auto-generated test cases
├── iteration_logs/
│   ├── iteration_1.json        # Changes, reasons, addressed failures, before/after scores
│   ├── iteration_2.json
│   └── iteration_3.json
├── scorecard.json              # Final aggregate pass rates & dimension scores
├── quality_report.json         # Machine-readable trajectory & remaining failures
└── report.md                   # Human-readable honest quality report
```
