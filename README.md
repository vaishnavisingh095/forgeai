# ForgeAI — The Agent That Builds Agents

**ForgeAI** is an automated agent factory. Given a one-paragraph brief and a folder of reference documents, it autonomously interviews the requester, verifies document groundability, generates a declarative agent definition (system prompt, retrieval config, minimal tool selection, output contract), synthesizes an evaluation suite, judges the agent with bias-defended scoring, runs a targeted critic-optimizer loop, and ships an honest quality report alongside a runnable agent.

## Architecture

```mermaid
flowchart TD
    A[One-Paragraph Brief + Docs] --> B[1. Intake Interviewer]
    B --> C[Requirements Doc]
    C --> D[2. Groundability Guard]
    D -->|Coverage Map + Warnings| E[3. Agent Generator]
    E --> F[Declarative Agent Definition]
    D --> G[4. Eval Generator 20+ cases]
    F --> H[5. Bias-Defended Judge]
    G --> H
    H --> I{Pass or Budget Exhausted?}
    I -->|No, max 3 iters| J[6. Critic-Optimizer Loop]
    J -->|Targeted Fix| F
    I -->|Yes| K[7. Honest Quality Report]
    F --> L[8. Generic Chat Runner / UI]
```

## Setup (Python 3.11+)

```bash
git clone <repo-url>
cd forgeai

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Configure your LLM provider in `config.yaml` (supports any `litellm` model such as OpenAI, Anthropic, OpenRouter, Gemini, or local Ollama models) and export the corresponding API key (e.g., `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, or `GEMINI_API_KEY`).

## Quick Start

### Run the Factory on Any Brief & Docs
```bash
python main.py factory \
  --brief "I need an assistant that answers HR policy questions for shore staff." \
  --docs ./demos/demo1/docs \
  --output ./output/my_agent
```
Add `--no-interactive` for unattended execution.

### Run the Two Built-In Demos
```bash
# Run both demos end-to-end
./scripts/run_demo.sh both

# Or individually
python main.py demo --run demo1 --no-interactive
python main.py demo --run demo2 --no-interactive
```

### Chat With Any Generated Agent
```bash
python main.py chat \
  --agent ./output/demo1/agent_definition.json \
  --docs ./demos/demo1/docs
```

### Launch the Streamlit Web UI (Optional)
```bash
streamlit run ui/app.py
```

## Tool Registry

ForgeAI selects **only** the tools a brief actually requires from `config.yaml` / `forgeai/tools.py`:
- `csv_lookup` — query structured CSV catalogues by column and value
- `calculate` — safe AST-based arithmetic evaluator
- `fetch_weather` — keyless Open-Meteo API weather lookup by coordinates
- `current_date` — current ISO date utility

For example, the HR policy assistant receives `current_date` (if needed for leave calculations) and **never** receives `fetch_weather`, while the ship-spares procurement assistant receives `csv_lookup`, `calculate`, and `current_date`.

## Committed Artifacts

Each demo run saves:
- `requirements.json` — structured scope, audience, tone, must-answer & must-refuse topics
- `groundability_report.json` — document coverage verification & flagged gaps
- `agent_definition.json` — system prompt, retrieval config, selected tools, output contract
- `eval_set.json` — auto-generated 20+ test cases (grounded, out-of-scope, edge cases)
- `iteration_logs/` — per-iteration targeted fixes, failure classifications, before/after scores
- `scorecard.json` & `report.md` — honest final quality report detailing what still fails and why

## License

MIT
