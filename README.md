# 🏭 ForgeAI — The Agent That Builds Agents

[![Live App](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://forgeai-b9tw868nacubth8dcd68dy.streamlit.app/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E.svg)](https://opensource.org/licenses/MIT)

**ForgeAI** is an automated agent factory. Given a **one-paragraph brief** and a **folder of documents** (`PDF`, `CSV`, `TXT`, `MD`), it autonomously interviews the requester, verifies document groundability, generates a declarative agent definition (system prompt, retrieval config, minimal tool selection, output contract), synthesizes a 20+ case evaluation suite, scores it with a bias-defended judge, runs a targeted critic–optimizer loop, and ships an **honest quality report** alongside a runnable chat interface.

> **🌐 Live Hosted App:** **<https://forgeai-b9tw868nacubth8dcd68dy.streamlit.app/>**

---

## 📸 Live UI Preview

![ForgeAI Live Streamlit App](docs/screenshots/homepage.png)

---

## 🏗️ Architecture

```mermaid
flowchart TD
    A[One-Paragraph Brief + Docs] --> B[1. Intake Interviewer]
    B --> C[Requirements Contract]
    C --> D[2. Groundability Guard]
    D -->|Coverage Map + Gap Warnings| E[3. Agent Generator]
    E --> F[Declarative Agent Definition]
    D --> G[4. Eval Generator 20+ Cases]
    F --> H[5. Bias-Defended Judge]
    G --> H
    H --> I{Pass >= 0.85 or Budget Exhausted?}
    I -->|No, max 3 iters| J[6. Critic-Optimizer Loop]
    J -->|Targeted Patch| F
    I -->|Yes| K[7. Honest Quality Report]
    F --> L[8. Generic CLI & Streamlit Runner]
```

See [architecture.md](architecture.md), [decision.md](decision.md), and [plan.md](plan.md) for deep-dive design details.

---

## ✨ Core Capabilities

| Stage | Module | What It Does |
| :--- | :--- | :--- |
| **1. Intake Interviewer** | `forgeai/intake_interviewer.py` | Inspects brief & corpus, asks up to 5 clarifying questions (interactive CLI or unattended auto mode), and outputs `requirements.json`. |
| **2. Groundability Guard** | `forgeai/groundability_guard.py` | Verifies every `must_answer_topic` against document chunks before generation and flags ungrounded gaps. |
| **3. Agent Generator** | `forgeai/agent_generator.py` | Produces `agent_definition.json`: tailored system prompt, TF-IDF retrieval params, minimal tool subset, and output contract. |
| **4. Eval Generator** | `forgeai/eval_generator.py` | Auto-creates $\ge 20$ test cases (`answerable_grounded`, `out_of_scope`, `edge_cases`) directly from document chunks (prompts committed). |
| **5. Bias-Defended Judge** | `forgeai/judge.py` | Combines deterministic checks (keyword fact match, filename citation regex, refusal detection) with an LLM-as-judge hardened against position, verbosity, and self-preference bias. |
| **6. Critic–Optimizer Loop** | `forgeai/optimizer_loop.py` | Classifies failures (`retrieval_miss`, `prompt_defect`, `hallucination`, `wrong_refusal`), applies targeted patches (max 3 iterations), and logs every change. |
| **7. Honest Reporting** | `forgeai/reporter.py` | Generates `report.md` and `quality_report.json` detailing per-iteration scorecards and candid root causes for remaining failures. |
| **8. Runnable Product** | `forgeai/runner.py`, `ui/app.py` | Generic CLI chat runner and Streamlit web UI that load any generated `agent_definition.json`. |

---

## 🛠️ Tool Registry & Minimal Selection

ForgeAI selects **only** the tools a brief and document corpus actually require:

- `csv_lookup` — Search structured CSV catalogues by column and value.
- `calculate` — Safe AST-based arithmetic evaluator (rejects arbitrary code execution).
- `fetch_weather` — Keyless Open-Meteo HTTP weather API lookup.
- `current_date` — Current ISO-8601 date utility.

| Demo Run | Brief Domain | Tools Attached | Eval Cases | Artifacts |
| :--- | :--- | :--- | :---: | :--- |
| **Demo 1** | Shore-staff HR Policy Assistant (`demos/demo1/`) | `current_date` *(no `csv_lookup` or `fetch_weather`)* | 21 | [output/demo1/](output/demo1/) |
| **Demo 2** | Ship-Spares Procurement Assistant (`demos/demo2/`) | `calculate`, `csv_lookup`, `current_date` *(no `fetch_weather`)* | 20 | [output/demo2/](output/demo2/) |

---

## 🚀 Quick Start (Local)

### 1. Install Dependencies (Python 3.11+)
```bash
git clone https://github.com/vaishnavisingh095/forgeai.git
cd forgeai

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure an LLM Provider
Edit `config.yaml` to use either a local **Ollama** model (`ollama/llama3.2:3b`) or any hosted `litellm` provider (`openai`, `gemini`, `anthropic`, `openrouter`) with its corresponding API key environment variable.

### 3. Run the Factory Pipeline
```bash
# Run on any unseen brief & document folder (unattended)
python main.py factory \
  --brief "I need an assistant that answers HR policy questions for shore staff." \
  --docs ./demos/demo1/docs \
  --no-interactive \
  --output ./output/custom

# Or run the two built-in demos
./scripts/run_demo.sh both
```

### 4. Chat & Web UI
```bash
# CLI Chat with any generated agent
python main.py chat --agent output/demo1/agent_definition.json --docs demos/demo1/docs

# Launch the Streamlit Web UI
streamlit run ui/app.py
```

### 5. Run Offline Unit Tests
```bash
python -m pytest tests/ -v
```

---

## 📄 License

MIT
