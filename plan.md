# ForgeAI — Implementation & Verification Plan

## 1. Core Requirements Checklist

| # | Requirement | Module(s) | Status |
| :--- | :--- | :--- | :--- |
| 1 | **Intake Interviewer** (brief + docs $\rightarrow$ $\le 5$ clarifying questions $\rightarrow$ structured requirements) | `forgeai/intake_interviewer.py` | Implemented |
| 2 | **Groundability Guard** (flag unsupported brief requirements before generation) | `forgeai/groundability_guard.py` | Implemented |
| 3 | **Agent Generator** (system prompt, retrieval config, minimal tool selection, output contract) | `forgeai/agent_generator.py` | Implemented |
| 4 | **Eval Generator** ($\ge 20$ cases: grounded, out-of-scope, edge cases; prompts committed) | `forgeai/eval_generator.py` | Implemented |
| 5 | **Bias-Defended Judge** (groundedness, factuality, refusal + deterministic checks) | `forgeai/judge.py` | Implemented |
| 6 | **Critic-Optimizer Loop** (4 failure classes, targeted fixes, max 3 iterations, full logs) | `forgeai/optimizer_loop.py` | Implemented |
| 7 | **Honest Reporting** (per-iteration scorecard, change log, remaining failures & why) | `forgeai/reporter.py` | Implemented |
| 8 | **Runnable Product** (generic CLI & web runner loading any `agent_definition.json`) | `forgeai/runner.py`, `main.py`, `ui/app.py` | Implemented |
| 9 | **Two Full Demonstrations** (HR Policy Assistant + Ship-Spares Procurement Assistant) | `demos/demo1/`, `demos/demo2/` | Data Ready; Pending Live LLM Run |

---

## 2. Stretch Goals Roadmap

| Stretch Goal | Status | Notes |
| :--- | :--- | :--- |
| **Streamlit Web UI** | Implemented (`ui/app.py`) | Supports running the factory, inspecting artifacts, and chatting with any generated agent. |
| **Token Accounting & Budget Config** | Implemented (`llm.py`, `config.yaml`) | Tracks prompt/completion tokens and enforces `max_iterations` + plateau early stopping. |
| **Prompt Tournament** | Planned | Generate 2–3 candidate system prompts and select the highest-scoring candidate on the eval set. |
| **Human Checkpoint** | Planned | Pause after `requirements.json` for interactive review/editing before agent generation. |
| **Regression Mode** | Planned | Re-run an existing `eval_set.json` against a regenerated agent after document updates. |

---

## 3. Execution & Delivery Plan

### Phase 1 — Environment & Static Verification (Completed)
- Set up Python virtual environment (`.venv`) and install `requirements.txt`.
- Verify all modules compile and import cleanly (`python -m compileall`).
- Smoke-test document loading, TF-IDF retrieval, `csv_lookup`, `calculate`, and `current_date`.

### Phase 2 — End-to-End Demo Runs (Next)
1. Configure LLM provider and API key (or local Ollama model) in `config.yaml`.
2. Run Demo 1 (HR Policy Assistant) unattended:
   ```bash
   .venv/bin/python main.py demo --run demo1 --no-interactive
   ```
   Verify `output/demo1/agent_definition.json` attaches **only** relevant tools (and **not** `fetch_weather`).
3. Run Demo 2 (Ship-Spares Procurement Assistant) unattended:
   ```bash
   .venv/bin/python main.py demo --run demo2 --no-interactive
   ```
   Verify `output/demo2/agent_definition.json` attaches `csv_lookup`, `calculate`, and `current_date`.
4. Inspect `output/demo1/report.md` and `output/demo2/report.md` for honest failure analysis and iteration trajectories.
5. Commit all generated artifacts (`requirements.json`, `groundability_report.json`, `agent_definition.json`, `eval_set.json`, `iteration_logs/`, `scorecard.json`, `report.md`) to GitHub.

### Phase 3 — Interactive Verification & Demo Video (3–8 mins)
1. Test `main.py chat` and `streamlit run ui/app.py` against both generated agents.
2. Test an unseen brief + document folder in unattended mode (`main.py factory --no-interactive`) to validate generalization.
3. Record a 3–8 minute walkthrough covering:
   - Intake + Groundability Guard catching an unsupported topic.
   - Tool selection differences between Demo 1 and Demo 2.
   - Critic-optimizer iteration logs and honest quality report.
   - Live chat with the generated agent.
