"""
ForgeAI — Streamlit Web UI (Optional Stretch Goal)

Provides a simple web interface to:
1. Run the ForgeAI factory pipeline on a brief + document folder.
2. Inspect generated artifacts (Requirements, Groundability, Agent Definition, Eval Set, Scorecard, Honest Report).
3. Chat interactively with any generated agent.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st

st.set_page_config(page_title="ForgeAI — Agent Factory", page_icon="🏭", layout="wide")
st.title("🏭 ForgeAI — The Agent That Builds Agents")

tab_factory, tab_chat = st.tabs(["⚙️ Build Agent (Factory)", "💬 Chat With Agent"])

# ─────────────────────────────────────────────────────────────────────────────
# Tab 1: Factory Pipeline
# ─────────────────────────────────────────────────────────────────────────────
with tab_factory:
    st.subheader("1. Provide Brief & Documents")
    col1, col2 = st.columns([2, 1])

    with col1:
        brief = st.text_area(
            "One-paragraph brief",
            value="I need an assistant that answers HR policy questions for shore staff at a maritime company.",
            height=110,
        )
    with col2:
        doc_source = st.radio("Document source", ["Demo 1 (HR Policy)", "Demo 2 (Ship Spares)", "Custom Folder"])
        if doc_source == "Demo 1 (HR Policy)":
            doc_folder = "demos/demo1/docs"
            output_dir = "output/demo1"
        elif doc_source == "Demo 2 (Ship Spares)":
            doc_folder = "demos/demo2/docs"
            output_dir = "output/demo2"
        else:
            doc_folder = st.text_input("Document folder path", value="demos/demo1/docs")
            output_dir = st.text_input("Output folder path", value="output/custom")

    max_iters = st.slider("Max critic-optimizer iterations", min_value=1, max_value=3, value=3)

    if st.button("🚀 Run ForgeAI Factory", type="primary"):
        if not os.path.isdir(doc_folder):
            st.error(f"Document folder not found: {doc_folder}")
        else:
            with st.spinner("Running ForgeAI pipeline (intake → groundability → generate → eval → judge → optimize → report)…"):
                from forgeai.factory import run_factory

                result = run_factory(
                    brief=brief,
                    doc_folder=doc_folder,
                    interactive=False,
                    output_dir=output_dir,
                    max_iterations=max_iters,
                )

            if result.get("errors"):
                st.warning(f"Completed with {len(result['errors'])} warning(s)/error(s):")
                for err in result["errors"]:
                    st.code(err)
            else:
                st.success(f"Agent built and evaluated! Artifacts saved to `{output_dir}`.")

    # Display existing artifacts if present
    out_path = Path(output_dir)
    if out_path.exists():
        st.divider()
        st.subheader("2. Generated Artifacts")
        art_tabs = st.tabs(["📝 Honest Report", "🤖 Agent Definition", "📋 Requirements", "🛡️ Groundability", "📊 Scorecard"])

        report_file = out_path / "report.md"
        with art_tabs[0]:
            if report_file.exists():
                st.markdown(report_file.read_text(encoding="utf-8"))
            else:
                st.info("No report.md found yet.")

        for idx, fname in enumerate(
            ["agent_definition.json", "requirements.json", "groundability_report.json", "scorecard.json"],
            start=1,
        ):
            with art_tabs[idx]:
                fpath = out_path / fname
                if fpath.exists():
                    st.json(json.loads(fpath.read_text(encoding="utf-8")))
                else:
                    st.info(f"No {fname} found yet.")

# ─────────────────────────────────────────────────────────────────────────────
# Tab 2: Generic Chat Runner
# ─────────────────────────────────────────────────────────────────────────────
with tab_chat:
    st.subheader("Chat With Any Generated Agent")
    c1, c2 = st.columns(2)
    with c1:
        agent_path = st.text_input("Agent definition JSON", value="output/demo1/agent_definition.json")
    with c2:
        chat_docs = st.text_input("Docs folder for retrieval", value="demos/demo1/docs")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask the generated agent a question…"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        if not os.path.exists(agent_path):
            reply = f"❌ Agent definition not found at `{agent_path}`. Run the factory first."
        else:
            from forgeai.runner import AgentRunner, build_retrieval, load_agent

            definition = load_agent(agent_path)
            retrieval = build_retrieval(chat_docs, definition)
            runner = AgentRunner(definition=definition, retrieval=retrieval, verbose=False)
            with st.spinner("Thinking…"):
                reply = runner.answer(prompt)

        st.session_state.messages.append({"role": "assistant", "content": reply})
        with st.chat_message("assistant"):
            st.markdown(reply)
