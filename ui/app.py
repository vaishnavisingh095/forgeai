"""
ForgeAI — Polished Web UI (Streamlit)

Designed to match the ForgeAI maritime-factory UI:
- Dark navy sidebar with glowing factory logo, pill navigation, and maritime ship
- Light-mode sky-blue canvas with native bordered white cards (st.container(border=True))
- Custom 3D robot mascots & illustrations in ui/assets/
- Home, Run Factory, Chat with Agent, View Reports, and About pages
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st

st.set_page_config(
    page_title="ForgeAI — The Agent That Builds Agents",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded",
)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def _img_b64(filename: str) -> str:
    p = ASSETS_DIR / filename
    if not p.exists():
        return ""
    return base64.b64encode(p.read_bytes()).decode("ascii")


ROBOT_WAVE_B64 = _img_b64("robot_wave.jpg")
ROBOT_THUMBS_B64 = _img_b64("robot_thumbs.jpg")
SHIP_B64 = _img_b64("ship_sidebar.jpg")
OFFICE_B64 = _img_b64("office_thumb.jpg")

FACTORY_LOGO_SVG = """
<svg width="54" height="54" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <filter id="glow" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <g filter="url(#glow)" stroke="#38BDF8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
    <path d="M10 52V30l12 8V30l12 8V22h10v30H10z" fill="rgba(56,189,248,0.16)"/>
    <path d="M46 22V12h6v10"/>
    <path d="M49 9c2-2 5-2 7 0s5 2 7 0" stroke="#7DD3FC" stroke-width="1.8"/>
    <rect x="17" y="42" width="5" height="5" rx="1" fill="#38BDF8"/>
    <rect x="27" y="42" width="5" height="5" rx="1" fill="#38BDF8"/>
    <rect x="37" y="42" width="5" height="5" rx="1" fill="#38BDF8"/>
  </g>
</svg>
"""

# ─────────────────────────────────────────────────────────────────────────────
# Styling
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
<style>
/* Canvas */
.stApp {
    background: linear-gradient(180deg, #EAF1FC 0%, #F3F7FE 45%, #EEF3FB 100%);
    color: #0F172A;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
header[data-testid="stHeader"] {
    background: transparent !important;
}
.block-container {
    padding-top: 1.2rem;
    padding-bottom: 2.2rem;
    max-width: 1180px;
}

/* Dark navy sidebar */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #162238 0%, #0F192D 100%) !important;
    border-right: 1px solid rgba(255,255,255,0.08);
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    padding-top: 1.2rem;
}
section[data-testid="stSidebar"] * {
    color: #E2E8F0 !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] {
    gap: 0.3rem;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label,
section[data-testid="stSidebar"] label[data-baseweb="radio"] {
    background: transparent;
    border-radius: 10px;
    padding: 0.58rem 0.95rem;
    width: 100% !important;
    transition: all 0.15s ease;
    cursor: pointer;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover,
section[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
    background: rgba(59, 130, 246, 0.18);
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked),
section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {
    background: linear-gradient(90deg, #2563EB 0%, #3B82F6 100%) !important;
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.42);
}
section[data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-child,
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {
    display: none !important;
    width: 0 !important;
    margin: 0 !important;
}

/* Native st.container(border=True) -> Crisp White Cards */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 16px !important;
    padding: 1.15rem 1.35rem !important;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.05) !important;
}

/* Force light clean look on text areas, inputs, and file uploader */
.stTextArea textarea, .stTextInput input {
    background: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 10px !important;
    font-size: 0.95rem !important;
}
.stTextArea label, .stTextInput label, .stFileUploader label {
    color: #1E293B !important;
    font-weight: 600 !important;
    font-size: 0.92rem !important;
}
[data-testid="stFileUploaderDropzone"] {
    background: #F8FAFC !important;
    border: 1.5px dashed #CBD5E1 !important;
    border-radius: 12px !important;
    color: #334155 !important;
}
[data-testid="stFileUploaderDropzone"] * {
    color: #334155 !important;
}
[data-testid="stFileUploaderDropzone"] button {
    background: #EFF6FF !important;
    color: #1D4ED8 !important;
    border: 1px solid #BFDBFE !important;
    border-radius: 8px !important;
}

/* Primary & Secondary Buttons */
.stButton > button[kind="primary"] {
    background: linear-gradient(90deg, #1D4ED8 0%, #2563EB 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 999px !important;
    padding: 0.52rem 1.5rem !important;
    font-weight: 600 !important;
    box-shadow: 0 6px 16px rgba(37, 99, 235, 0.28) !important;
}
.stButton > button[kind="secondary"] {
    border-radius: 999px !important;
    border: 1px solid #BFDBFE !important;
    color: #1D4ED8 !important;
    background: #EFF6FF !important;
    font-weight: 600 !important;
}

/* Custom inner boxes */
.forge-info-box {
    background: #F0F6FF;
    border: 1px solid #DBEAFE;
    border-radius: 12px;
    padding: 1rem 1.15rem;
    color: #1E293B;
}
.forge-ready-card {
    background: linear-gradient(135deg, #EAF8EE 0%, #E0F2FE 100%);
    border: 1px solid #BBF7D0;
    border-radius: 16px;
    padding: 1.15rem 1.25rem;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.05);
}
.forge-demo-inner {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 0.75rem;
    margin-bottom: 0.5rem;
}
.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 999px;
    padding: 0.28rem 0.85rem;
    font-size: 0.84rem;
    font-weight: 600;
    color: #0F172A;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}
.dot-green { width: 9px; height: 9px; border-radius: 50%; background: #22C55E; display: inline-block; }
.dot-amber { width: 9px; height: 9px; border-radius: 50%; background: #F59E0B; display: inline-block; }
</style>
""",
    unsafe_allow_html=True,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _check_ollama_ready() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.2) as resp:
            return resp.status == 200
    except Exception:
        return bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENROUTER_API_KEY") or os.environ.get("GEMINI_API_KEY"))


def _save_uploaded_files(uploaded_files) -> str:
    tmp_dir = tempfile.mkdtemp(prefix="forgeai_docs_")
    for uf in uploaded_files:
        (Path(tmp_dir) / uf.name).write_bytes(uf.getbuffer())
    return tmp_dir


def _load_json(path: Path) -> dict | None:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _nav_to_report(run_dir: str) -> None:
    st.session_state["report_run_choice"] = run_dir
    st.session_state["nav_page"] = "📊  View Reports"


def _nav_to_chat(preset_label: str) -> None:
    st.session_state["chat_preset"] = preset_label
    st.session_state["nav_page"] = "💬  Chat with Agent"


def _run_pipeline_ui(brief: str, doc_folder: str, output_dir: str, max_iters: int) -> None:
    from forgeai.factory import run_factory

    with st.spinner("Running ForgeAI pipeline (Intake → Groundability → Generate → Eval → Judge → Optimize → Report)…"):
        res = run_factory(
            brief=brief,
            doc_folder=doc_folder,
            interactive=False,
            output_dir=output_dir,
            max_iterations=max_iters,
        )
    st.session_state["last_output_dir"] = output_dir
    if res.get("errors"):
        st.warning(f"Completed with {len(res['errors'])} warning(s)/error(s).")
        for err in res["errors"]:
            st.code(err)
    else:
        st.success(f"Agent built, evaluated, and saved to `{output_dir}`!")


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar Navigation
# ─────────────────────────────────────────────────────────────────────────────
if "nav_page" not in st.session_state:
    st.session_state["nav_page"] = "🏠  Home"

with st.sidebar:
    st.markdown(
        f'<div style="text-align:center; padding: 0.3rem 0 1.1rem 0;">'
        f'{FACTORY_LOGO_SVG}'
        f'<div style="font-size:1.65rem; font-weight:800; letter-spacing:-0.02em; color:#FFFFFF !important; margin-top:0.2rem;">ForgeAI</div>'
        f'<div style="font-size:0.84rem; color:#94A3B8 !important; line-height:1.35;">The Agent That<br/>Builds Agents</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Navigation",
        [
            "🏠  Home",
            "▶️  Run Factory",
            "💬  Chat with Agent",
            "📊  View Reports",
            "ℹ️  About",
        ],
        key="nav_page",
        label_visibility="collapsed",
    )

    if SHIP_B64:
        st.markdown(
            f"""
            <div style="margin-top: 2.5rem; text-align:center;">
                <img src="data:image/jpeg;base64,{SHIP_B64}"
                     style="width:100%; border-radius:14px; opacity:0.95; box-shadow:0 6px 18px rgba(0,0,0,0.35);" />
            </div>
            """,
            unsafe_allow_html=True,
        )


# Top-right Ready status pill
is_ready = _check_ollama_ready()
status_html = (
    '<span class="status-pill"><span class="dot-green"></span> Ready</span>'
    if is_ready
    else '<span class="status-pill"><span class="dot-amber"></span> LLM Offline (start Ollama or set API key)</span>'
)
_, top_right = st.columns([4, 1.5])
with top_right:
    st.markdown(f"<div style='text-align:right; margin-bottom:0.2rem;'>{status_html}</div>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 1: HOME
# ─────────────────────────────────────────────────────────────────────────────
if page == "🏠  Home":
    # Hero Banner
    h1, h2 = st.columns([0.14, 0.86], vertical_alignment="center")
    with h1:
        if ROBOT_WAVE_B64:
            st.markdown(
                f'<img src="data:image/jpeg;base64,{ROBOT_WAVE_B64}" style="width:94px; border-radius:18px; mix-blend-mode:multiply;" />',
                unsafe_allow_html=True,
            )
    with h2:
        st.markdown(
            """
            <div>
                <div style="font-size:2.35rem; font-weight:800; color:#0F172A; letter-spacing:-0.03em; line-height:1.12;">
                    Welcome to ForgeAI!
                </div>
                <div style="font-size:1.05rem; color:#475569; margin-top:0.25rem;">
                    Turn a simple request into a fully tested, reliable AI agent.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    # Quick Start Card (native bordered container!)
    with st.container(border=True):
        st.markdown(
            '<div style="font-size:1.15rem; font-weight:700; color:#0F172A; margin-bottom:0.5rem;">✨ Quick Start</div>',
            unsafe_allow_html=True,
        )
        home_brief = st.text_area(
            '1. Enter your request (e.g. "I need an assistant that answers HR policy questions")',
            value="I need an assistant that answers HR policy questions for shore staff.",
            height=80,
            key="home_brief",
        )

        col_up, col_next = st.columns([1.3, 1], gap="medium")
        with col_up:
            uploaded = st.file_uploader(
                "2. Add documents (optional)",
                type=["pdf", "csv", "txt", "md"],
                accept_multiple_files=True,
                help="Supported: PDF, CSV, TXT, MD",
            )
        with col_next:
            st.markdown(
                """
                <div class="forge-info-box">
                    <div style="font-weight:700; margin-bottom:0.45rem; color:#0F172A;">💡 What happens next?</div>
                    <ol style="margin:0; padding-left:1.2rem; line-height:1.65; font-size:0.9rem; color:#334155;">
                        <li>We'll understand your request (ask up to 5 questions).</li>
                        <li>Check what's supported by your documents.</li>
                        <li>Build, test and improve your AI agent.</li>
                        <li>Share a quality report and a chat interface!</li>
                    </ol>
                </div>
                """,
                unsafe_allow_html=True,
            )

        run_clicked = st.button("▷  Run ForgeAI Factory", type="primary", key="home_run_btn")

    if run_clicked:
        if uploaded:
            folder = _save_uploaded_files(uploaded)
            out_dir = "output/custom_upload"
        else:
            folder = "demos/demo1/docs"
            out_dir = "output/custom_quickstart"
            st.info("No files uploaded — using `demos/demo1/docs` as sample knowledge base.")
        _run_pipeline_ui(home_brief, folder, out_dir, max_iters=2)

    st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)

    # Bottom Row: Demo Examples + Ready Card
    col_demos, col_ready = st.columns([2.05, 1], gap="medium")

    with col_demos:
        with st.container(border=True):
            st.markdown(
                '<div style="font-size:1.08rem; font-weight:700; color:#0F172A; margin-bottom:0.7rem;">🏆 Our Demo Examples</div>',
                unsafe_allow_html=True,
            )
            d1, d2 = st.columns(2, gap="small")
            with d1:
                img1 = f'<img src="data:image/jpeg;base64,{OFFICE_B64}" style="width:76px; height:64px; object-fit:cover; border-radius:10px;" />' if OFFICE_B64 else ""
                st.markdown(
                    f"""
                    <div class="forge-demo-inner">
                        <div style="display:flex; gap:0.7rem; align-items:center;">
                            <div>{img1}</div>
                            <div>
                                <div style="font-weight:700; font-size:0.92rem; color:#0F172A;">Demo 1: HR Policy Assistant</div>
                                <div style="font-size:0.81rem; color:#475569; margin-top:0.15rem;">Answers HR questions using company policies.</div>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                b1, b2 = st.columns(2)
                with b1:
                    st.button(
                        "📊 Results",
                        key="btn_demo1_rep",
                        use_container_width=True,
                        on_click=_nav_to_report,
                        args=("output/demo1",),
                    )
                with b2:
                    st.button(
                        "💬 Chat",
                        key="btn_demo1_chat",
                        use_container_width=True,
                        on_click=_nav_to_chat,
                        args=("Demo 1 — HR Policy Assistant",),
                    )

            with d2:
                img2 = f'<img src="data:image/jpeg;base64,{SHIP_B64}" style="width:76px; height:64px; object-fit:cover; border-radius:10px;" />' if SHIP_B64 else ""
                st.markdown(
                    f"""
                    <div class="forge-demo-inner">
                        <div style="display:flex; gap:0.7rem; align-items:center;">
                            <div>{img2}</div>
                            <div>
                                <div style="font-weight:700; font-size:0.92rem; color:#0F172A;">Demo 2: Procurement Assistant</div>
                                <div style="font-size:0.81rem; color:#475569; margin-top:0.15rem;">Helps find ship spare parts and check availability.</div>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                b3, b4 = st.columns(2)
                with b3:
                    st.button(
                        "📊 Results",
                        key="btn_demo2_rep",
                        use_container_width=True,
                        on_click=_nav_to_report,
                        args=("output/demo2",),
                    )
                with b4:
                    st.button(
                        "💬 Chat",
                        key="btn_demo2_chat",
                        use_container_width=True,
                        on_click=_nav_to_chat,
                        args=("Demo 2 — Ship-Spares Procurement Assistant",),
                    )

    with col_ready:
        thumbs_html = (
            f'<img src="data:image/jpeg;base64,{ROBOT_THUMBS_B64}" style="width:92px; border-radius:14px; mix-blend-mode:multiply;" />'
            if ROBOT_THUMBS_B64
            else ""
        )
        st.markdown(
            f"""
            <div class="forge-ready-card">
                <div style="font-weight:700; font-size:1.02rem; color:#166534;">✓ Your ForgeAI Factory is ready!</div>
                <div style="font-size:0.88rem; color:#334155; margin-top:0.3rem;">Start now and see the magic happen... ✨</div>
                <div style="text-align:right; margin-top:0.55rem;">{thumbs_html}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 2: RUN FACTORY
# ─────────────────────────────────────────────────────────────────────────────
elif page == "▶️  Run Factory":
    st.markdown("## ▶️ Run ForgeAI Factory")
    st.caption("Configure a custom brief, document source, and optimization budget.")

    with st.container(border=True):
        c1, c2 = st.columns([2, 1], gap="medium")
        with c1:
            brief = st.text_area(
                "One-paragraph brief",
                value="I need an assistant that answers HR policy questions for shore staff at a maritime company.",
                height=130,
            )
        with c2:
            source_mode = st.radio(
                "Document source",
                ["Demo 1 (HR Policy)", "Demo 2 (Ship Spares)", "Upload Files", "Local Folder Path"],
            )
            if source_mode == "Demo 1 (HR Policy)":
                doc_folder, output_dir = "demos/demo1/docs", "output/demo1"
            elif source_mode == "Demo 2 (Ship Spares)":
                doc_folder, output_dir = "demos/demo2/docs", "output/demo2"
            elif source_mode == "Local Folder Path":
                doc_folder = st.text_input("Document folder path", value="demos/demo1/docs")
                output_dir = st.text_input("Output folder path", value="output/custom")
            else:
                doc_folder = ""
                output_dir = st.text_input("Output folder path", value="output/custom_upload")

        uploaded_rf = None
        if source_mode == "Upload Files":
            uploaded_rf = st.file_uploader("Upload reference documents", type=["pdf", "csv", "txt", "md"], accept_multiple_files=True)

        max_iters = st.slider("Max critic-optimizer iterations", 1, 3, 3)

        if st.button("🚀 Launch Factory Pipeline", type="primary"):
            if source_mode == "Upload Files":
                if not uploaded_rf:
                    st.error("Please upload at least one document.")
                else:
                    _run_pipeline_ui(brief, _save_uploaded_files(uploaded_rf), output_dir, max_iters)
            elif not os.path.isdir(doc_folder):
                st.error(f"Document folder not found: `{doc_folder}`")
            else:
                _run_pipeline_ui(brief, doc_folder, output_dir, max_iters)


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 3: CHAT WITH AGENT
# ─────────────────────────────────────────────────────────────────────────────
elif page == "💬  Chat with Agent":
    st.markdown("## 💬 Chat with Generated Agent")
    st.caption("Load any declarative `agent_definition.json` produced by ForgeAI and test it live.")

    with st.container(border=True):
        preset = st.radio(
            "Select Agent",
            ["Demo 1 — HR Policy Assistant", "Demo 2 — Ship-Spares Procurement Assistant", "Custom Path"],
            horizontal=True,
            key="chat_preset",
        )
        if preset.startswith("Demo 1"):
            agent_path, chat_docs = "output/demo1/agent_definition.json", "demos/demo1/docs"
        elif preset.startswith("Demo 2"):
            agent_path, chat_docs = "output/demo2/agent_definition.json", "demos/demo2/docs"
        else:
            c1, c2 = st.columns(2)
            with c1:
                agent_path = st.text_input("Agent definition JSON", value="output/demo1/agent_definition.json")
            with c2:
                chat_docs = st.text_input("Docs folder for retrieval", value="demos/demo1/docs")

        agent_json = _load_json(Path(agent_path))
        if agent_json:
            tools = [t["name"] for t in agent_json.get("tools", [])]
            rc = agent_json.get("retrieval_config", {})
            st.info(
                f"**Loaded:** `{agent_json.get('name', 'agent')}`  |  "
                f"**Tools:** `{', '.join(tools) if tools else '(none)'}`  |  "
                f"**Retrieval:** `top_k={rc.get('top_k', 5)}`, `threshold={rc.get('similarity_threshold', 0.08)}`"
            )

    if "messages" not in st.session_state:
        st.session_state.messages = []

    if st.button("Clear Chat", type="secondary"):
        st.session_state.messages = []
        st.rerun()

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
            with st.spinner("Retrieving context & generating grounded response…"):
                reply = runner.answer(prompt)

        st.session_state.messages.append({"role": "assistant", "content": reply})
        with st.chat_message("assistant"):
            st.markdown(reply)


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 4: VIEW REPORTS
# ─────────────────────────────────────────────────────────────────────────────
elif page == "📊  View Reports":
    st.markdown("## 📊 Honest Quality Reports & Artifacts")
    st.caption("Inspect scorecards, iteration trajectories, remaining failures, and generated definitions.")

    run_choice = st.selectbox(
        "Select Run",
        ["output/demo1", "output/demo2", "output/custom_quickstart", "output/custom_upload"],
        key="report_run_choice",
    )
    out_path = Path(run_choice)

    if not out_path.exists():
        st.info(f"No artifacts found in `{run_choice}` yet. Run the factory first.")
    else:
        sc = _load_json(out_path / "scorecard.json")
        if sc:
            with st.container(border=True):
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Total Eval Cases", sc.get("total_cases", 0))
                m2.metric("Passed Cases", sc.get("total_passed", 0))
                m3.metric("Pass Rate", f"{sc.get('pass_rate', 0) * 100:.1f}%")
                dims = sc.get("by_dimension", {})
                m4.metric("Refusal Accuracy", f"{dims.get('refusal_correct', 0) * 100:.1f}%")

        with st.container(border=True):
            tabs = st.tabs(["📝 Honest Report", "🤖 Agent Definition", "📋 Requirements", "🛡️ Groundability", "🧪 Eval Set", "🔄 Iterations"])
            with tabs[0]:
                rep = out_path / "report.md"
                st.markdown(rep.read_text(encoding="utf-8")) if rep.exists() else st.info("No `report.md` found.")
            for idx, fname in enumerate(["agent_definition.json", "requirements.json", "groundability_report.json", "eval_set.json"], start=1):
                with tabs[idx]:
                    data = _load_json(out_path / fname)
                    st.json(data) if data is not None else st.info(f"No `{fname}` found.")
            with tabs[5]:
                iter_dir = out_path / "iteration_logs"
                if iter_dir.exists():
                    files = sorted(iter_dir.glob("iteration_*.json"))
                    if not files:
                        st.info("No iteration logs found.")
                    for f in files:
                        with st.expander(f.name, expanded=True):
                            st.json(_load_json(f))


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 5: ABOUT
# ─────────────────────────────────────────────────────────────────────────────
elif page == "ℹ️  About":
    st.markdown("## ℹ️ About ForgeAI")
    with st.container(border=True):
        st.markdown(
            """
            ### The Agent That Builds Agents
            ForgeAI takes a one-paragraph brief and a folder of documents (`PDF`, `CSV`, `TXT`, `MD`), then autonomously:
            1. **Intake Interviewer** — Asks up to 5 clarifying questions and produces a structured requirements contract.
            2. **Groundability Guard** — Verifies every must-answer topic against the actual documents and flags gaps before generation.
            3. **Agent Generator** — Crafts the system prompt, TF-IDF retrieval settings, minimal tool selection, and output contract.
            4. **Eval Generator** — Synthesizes 20+ test cases (grounded, out-of-scope, edge cases) directly from the corpus.
            5. **Bias-Defended Judge** — Combines deterministic checks with an LLM-as-judge hardened against position, verbosity, and self-preference bias.
            6. **Critic–Optimizer Loop** — Classifies failures and applies targeted patches (max 3 iterations) with full change logs.
            7. **Honest Reporter** — Reports per-iteration scorecards and candidly explains every remaining failure.
            """
        )
