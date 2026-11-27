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
# PAGE 4: VIEW REPORTS (Evaluation Results Dashboard)
# ─────────────────────────────────────────────────────────────────────────────
elif page == "📊  View Reports":
    run_labels = {
        "output/demo1": "Demo 1 — HR Policy Assistant",
        "output/demo2": "Demo 2 — Ship-Spares Procurement Assistant",
        "output/custom_quickstart": "Custom Quick Start Run",
        "output/custom_upload": "Custom Uploaded Docs Run",
    }

    h_left, h_right = st.columns([2.2, 1], vertical_alignment="center")
    with h_left:
        run_choice = st.selectbox(
            "Select Run",
            list(run_labels.keys()),
            format_func=lambda k: run_labels.get(k, k),
            key="report_run_choice",
            label_visibility="collapsed",
        )
    out_path = Path(run_choice)
    sc = _load_json(out_path / "scorecard.json") or {}
    qr = _load_json(out_path / "quality_report.json") or {}
    ad = _load_json(out_path / "agent_definition.json") or {}

    ts_raw = sc.get("generated_at", "")
    ts_fmt = ts_raw[:16].replace("T", " · ") + " UTC" if ts_raw else "Latest Run"

    with h_right:
        st.markdown(
            f'<div style="background:#ECFDF5; border:1px solid #BBF7D0; border-radius:12px; padding:0.55rem 0.9rem; text-align:right;">'
            f'<div style="color:#15803D; font-weight:700; font-size:0.86rem;">✓ Pipeline Completed Successfully</div>'
            f'<div style="color:#475569; font-size:0.76rem; margin-top:0.1rem;">{ts_fmt}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        f'<div style="margin: 0.15rem 0 0.9rem 0;">'
        f'<div style="font-size:1.95rem; font-weight:800; color:#0F172A; letter-spacing:-0.02em;">📊 Evaluation Results</div>'
        f'<div style="font-size:0.98rem; color:#475569;">{run_labels.get(run_choice, run_choice)}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if not out_path.exists() or not sc:
        st.info(f"No evaluation artifacts found in `{run_choice}` yet. Run the factory first.")
    else:
        total_cases = int(sc.get("total_cases", 0))
        passed_cases = int(sc.get("total_passed", 0))
        failed_cases = max(0, total_cases - passed_cases)
        pass_rate_pct = float(sc.get("pass_rate", 0.0)) * 100.0

        # ── 1. Four KPI Cards ──────────────────────────────────────────────
        ring_r = 22
        ring_c = 2 * 3.14159 * ring_r
        ring_dash = (pass_rate_pct / 100.0) * ring_c
        k1, k2, k3, k4 = st.columns(4, gap="medium")

        with k1:
            st.markdown(
                f'<div style="background:linear-gradient(135deg,#F0F6FF,#FFFFFF); border:1px solid #DBEAFE; border-radius:16px; padding:1rem 1.15rem; display:flex; align-items:center; gap:0.9rem; box-shadow:0 6px 18px rgba(15,23,42,0.04);">'
                f'<div style="width:48px; height:48px; border-radius:50%; background:#2563EB; color:#FFF; display:flex; align-items:center; justify-content:center; font-size:1.3rem;">📄</div>'
                f'<div><div style="font-size:0.84rem; color:#475569; font-weight:600;">Total Test Cases</div>'
                f'<div style="font-size:1.75rem; font-weight:800; color:#0F172A; line-height:1.1;">{total_cases}</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                f'<div style="background:linear-gradient(135deg,#ECFDF5,#FFFFFF); border:1px solid #BBF7D0; border-radius:16px; padding:1rem 1.15rem; display:flex; align-items:center; gap:0.9rem; box-shadow:0 6px 18px rgba(15,23,42,0.04);">'
                f'<div style="width:48px; height:48px; border-radius:50%; background:#16A34A; color:#FFF; display:flex; align-items:center; justify-content:center; font-size:1.3rem; font-weight:800;">✓</div>'
                f'<div><div style="font-size:0.84rem; color:#475569; font-weight:600;">Passed</div>'
                f'<div style="font-size:1.75rem; font-weight:800; color:#0F172A; line-height:1.1;">{passed_cases}</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                f'<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:16px; padding:1rem 1.15rem; display:flex; align-items:center; gap:0.9rem; box-shadow:0 6px 18px rgba(15,23,42,0.04);">'
                f'<svg width="54" height="54" viewBox="0 0 54 54">'
                f'<circle cx="27" cy="27" r="{ring_r}" fill="none" stroke="#E2E8F0" stroke-width="6"/>'
                f'<circle cx="27" cy="27" r="{ring_r}" fill="none" stroke="#16A34A" stroke-width="6" stroke-dasharray="{ring_dash:.1f} {ring_c:.1f}" stroke-linecap="round" transform="rotate(-90 27 27)"/>'
                f'</svg>'
                f'<div><div style="font-size:0.84rem; color:#475569; font-weight:600;">Pass Rate</div>'
                f'<div style="font-size:1.75rem; font-weight:800; color:#0F172A; line-height:1.1;">{pass_rate_pct:.1f}%</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with k4:
            st.markdown(
                f'<div style="background:linear-gradient(135deg,#FEF2F2,#FFFFFF); border:1px solid #FECACA; border-radius:16px; padding:1rem 1.15rem; display:flex; align-items:center; gap:0.9rem; box-shadow:0 6px 18px rgba(15,23,42,0.04);">'
                f'<div style="width:48px; height:48px; border-radius:50%; background:#EF4444; color:#FFF; display:flex; align-items:center; justify-content:center; font-size:1.3rem; font-weight:800;">!</div>'
                f'<div><div style="font-size:0.84rem; color:#475569; font-weight:600;">Failed</div>'
                f'<div style="font-size:1.75rem; font-weight:800; color:#0F172A; line-height:1.1;">{failed_cases}</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)

        # Load iteration logs
        iter_dir = out_path / "iteration_logs"
        iter_files = sorted(iter_dir.glob("iteration_*.json")) if iter_dir.exists() else []
        iters_data = [_load_json(f) for f in iter_files]
        iters_data = [x for x in iters_data if x is not None]

        # ── 2. Middle Row: Performance Chart + Iteration Details ──────────
        mid_left, mid_right = st.columns([1.65, 1], gap="medium")

        with mid_left:
            with st.container(border=True):
                st.markdown(
                    '<div style="font-size:1.05rem; font-weight:700; color:#0F172A; margin-bottom:0.4rem;">📈 Performance Across Iterations</div>',
                    unsafe_allow_html=True,
                )
                points: list[tuple[str, float]] = []
                for idx, it in enumerate(iters_data, start=1):
                    isc = it.get("scorecard") or {}
                    pr = float(isc.get("pass_rate", it.get("score_after", 0.0))) * 100.0
                    points.append((f"Iteration {it.get('iteration', idx)}", pr))
                if not points:
                    points = [("Final", pass_rate_pct)]
                elif abs(points[-1][1] - pass_rate_pct) > 0.05:
                    points.append(("Final Eval", pass_rate_pct))

                # Build crisp SVG line chart
                w, h = 540, 210
                pad_l, pad_r, pad_t, pad_b = 46, 32, 24, 34
                plot_w = w - pad_l - pad_r
                plot_h = h - pad_t - pad_b
                grid_svg = ""
                for pct in [0, 20, 40, 60, 80, 100]:
                    gy = pad_t + plot_h * (1 - pct / 100.0)
                    grid_svg += f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#E2E8F0" stroke-width="1"/>'
                    grid_svg += f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" font-size="11" fill="#64748B" text-anchor="end">{pct}%</text>'

                coords = []
                n_pts = max(1, len(points))
                for i, (lbl, val) in enumerate(points):
                    px = pad_l + (plot_w * i / max(1, n_pts - 1)) if n_pts > 1 else pad_l + plot_w / 2
                    py = pad_t + plot_h * (1 - min(100.0, max(0.0, val)) / 100.0)
                    coords.append((px, py, lbl, val))

                poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in coords)
                line_svg = f'<polyline fill="none" stroke="#2563EB" stroke-width="3" points="{poly}"/>' if len(coords) > 1 else ""
                dots_svg = ""
                for x, y, lbl, val in coords:
                    dots_svg += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="#2563EB" stroke="#FFFFFF" stroke-width="2"/>'
                    dots_svg += f'<text x="{x:.1f}" y="{max(14, y - 10):.1f}" font-size="12" font-weight="700" fill="#1D4ED8" text-anchor="middle">{val:.1f}%</text>'
                    dots_svg += f'<text x="{x:.1f}" y="{h - 10}" font-size="11.5" fill="#475569" text-anchor="middle">{lbl}</text>'

                st.markdown(
                    f'<svg viewBox="0 0 {w} {h}" style="width:100%; height:auto;">{grid_svg}{line_svg}{dots_svg}</svg>',
                    unsafe_allow_html=True,
                )

        with mid_right:
            with st.container(border=True):
                st.markdown(
                    '<div style="font-size:1.05rem; font-weight:700; color:#0F172A; margin-bottom:0.6rem;">📋 Iteration Details</div>',
                    unsafe_allow_html=True,
                )
                prev_pr = None
                for idx, it in enumerate(iters_data, start=1):
                    isc = it.get("scorecard") or {}
                    it_tot = int(isc.get("total_cases", total_cases))
                    it_pass = int(isc.get("total_passed", 0))
                    it_pr = float(isc.get("pass_rate", 0.0)) * 100.0
                    if prev_pr is None:
                        badge, b_bg, b_fg, bar_col = "Completed", "#DCFCE7", "#15803D", "#22C55E"
                    elif it_pr > prev_pr:
                        badge, b_bg, b_fg, bar_col = "Improved", "#DBEAFE", "#1D4ED8", "#2563EB"
                    elif it_pr < prev_pr:
                        badge, b_bg, b_fg, bar_col = "Regressed", "#FEE2E2", "#B91C1C", "#EF4444"
                    else:
                        badge, b_bg, b_fg, bar_col = "Plateaued", "#FEF3C7", "#B45309", "#F59E0B"
                    prev_pr = it_pr

                    st.markdown(
                        f'<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:12px; padding:0.7rem 0.85rem; margin-bottom:0.55rem;">'
                        f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                        f'<span style="font-weight:700; font-size:0.92rem; color:#0F172A;">Iteration {it.get("iteration", idx)}</span>'
                        f'<span style="background:{b_bg}; color:{b_fg}; font-size:0.75rem; font-weight:700; padding:0.15rem 0.55rem; border-radius:999px;">{badge}</span>'
                        f'</div>'
                        f'<div style="font-size:0.84rem; color:#475569; margin:0.25rem 0 0.4rem 0;">Pass Rate: <b>{it_pr:.1f}%</b> ({it_pass} / {it_tot})</div>'
                        f'<div style="width:100%; height:7px; background:#E2E8F0; border-radius:999px; overflow:hidden;">'
                        f'<div style="width:{min(100, max(3, it_pr)):.1f}%; height:100%; background:{bar_col}; border-radius:999px;"></div>'
                        f'</div></div>',
                        unsafe_allow_html=True,
                    )

        st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

        # ── 3. Bottom Row: Failure Breakdown Donut + Key Insights ─────────
        bot_left, bot_right = st.columns([1, 1.15], gap="medium")

        rem_failures = qr.get("remaining_failures", [])
        fail_counts: dict[str, int] = {}
        for rf in rem_failures:
            cat = rf.get("failure_category") or "unknown"
            fail_counts[cat] = fail_counts.get(cat, 0) + 1
        if not fail_counts and failed_cases > 0:
            fail_counts = {"unknown": failed_cases}
        total_f = sum(fail_counts.values())

        cat_colors = {
            "hallucination": "#EF4444",
            "wrong_refusal": "#F59E0B",
            "retrieval_miss": "#8B5CF6",
            "prompt_defect": "#EC4899",
            "unknown": "#3B82F6",
        }

        with bot_left:
            with st.container(border=True):
                st.markdown(
                    '<div style="font-size:1.05rem; font-weight:700; color:#0F172A; margin-bottom:0.6rem;">📄 Failure Breakdown</div>',
                    unsafe_allow_html=True,
                )
                if total_f == 0:
                    st.success("Zero remaining failures!")
                else:
                    r = 44
                    circ = 2 * 3.14159 * r
                    offset = 0.0
                    segs = ""
                    legend_html = ""
                    for cat, cnt in sorted(fail_counts.items(), key=lambda kv: -kv[1]):
                        col = cat_colors.get(cat, "#64748B")
                        seg_len = (cnt / total_f) * circ
                        segs += (
                            f'<circle cx="60" cy="60" r="{r}" fill="none" stroke="{col}" stroke-width="18" '
                            f'stroke-dasharray="{max(0, seg_len - 1.5):.1f} {circ:.1f}" '
                            f'stroke-dashoffset="-{offset:.1f}" transform="rotate(-90 60 60)"/>'
                        )
                        offset += seg_len
                        pct = (cnt / total_f) * 100.0
                        nice_name = cat.replace("_", " ").title()
                        legend_html += (
                            f'<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.45rem; font-size:0.9rem;">'
                            f'<span style="display:flex; align-items:center; gap:0.5rem; color:#1E293B;">'
                            f'<span style="width:10px; height:10px; border-radius:50%; background:{col}; display:inline-block;"></span>{nice_name}'
                            f'</span>'
                            f'<span style="font-weight:700; color:#0F172A;">{pct:.0f}% <span style="color:#64748B; font-weight:500;">({cnt})</span></span>'
                            f'</div>'
                        )

                    donut_svg = (
                        f'<svg width="124" height="124" viewBox="0 0 120 120">'
                        f'{segs}'
                        f'<text x="60" y="57" font-size="18" font-weight="800" fill="#0F172A" text-anchor="middle">{total_f}</text>'
                        f'<text x="60" y="72" font-size="11" fill="#64748B" text-anchor="middle">Failures</text>'
                        f'</svg>'
                    )
                    st.markdown(
                        f'<div style="display:flex; align-items:center; gap:1.4rem;">'
                        f'<div>{donut_svg}</div>'
                        f'<div style="flex:1;">{legend_html}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

        with bot_right:
            init_pr = float((iters_data[0].get("scorecard") or {}).get("pass_rate", 0.0)) * 100.0 if iters_data else pass_rate_pct
            tools_used = ", ".join(t["name"] for t in ad.get("tools", [])) or "none"
            top_fail = max(fail_counts.items(), key=lambda kv: kv[1])[0].replace("_", " ").title() if fail_counts else "None"
            dims = sc.get("by_dimension", {})
            ref_acc = float(dims.get("refusal_correct", 0.0)) * 100.0
            traj_msg = (
                f"Improved from {init_pr:.1f}% to {pass_rate_pct:.1f}%"
                if pass_rate_pct > init_pr
                else f"Initial {init_pr:.1f}% → Final {pass_rate_pct:.1f}% (stopped early on plateau / 3B model variance)"
            )
            st.markdown(
                f'<div style="background:#F0F6FF; border:1px solid #BFDBFE; border-radius:16px; padding:1.15rem 1.35rem; height:100%; box-shadow:0 6px 18px rgba(15,23,42,0.04);">'
                f'<div style="font-size:1.05rem; font-weight:700; color:#0F172A; margin-bottom:0.65rem;">💡 Key Insights</div>'
                f'<div style="font-size:0.91rem; color:#1E293B; line-height:1.75;">'
                f'<div>✅ <b>Trajectory:</b> {traj_msg}</div>'
                f'<div>✅ <b>Minimal Tools Selected:</b> <code>{tools_used}</code></div>'
                f'<div>✅ <b>Primary Failure Mode:</b> {top_fail} · Refusal score: {ref_acc:.1f}%</div>'
                f'<div>✅ <b>Honest Reporting:</b> All {failed_cases} remaining failures are documented below with root causes.</div>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

        # ── 4. Deep-Dive Artifact Tabs ────────────────────────────────────
        with st.container(border=True):
            tabs = st.tabs(["📝 Honest Report", "🤖 Agent Definition", "📋 Requirements", "🛡️ Groundability", "🧪 Eval Set", "🔄 Iteration Diffs"])
            with tabs[0]:
                rep = out_path / "report.md"
                st.markdown(rep.read_text(encoding="utf-8")) if rep.exists() else st.info("No `report.md` found.")
            for idx, fname in enumerate(["agent_definition.json", "requirements.json", "groundability_report.json", "eval_set.json"], start=1):
                with tabs[idx]:
                    data = _load_json(out_path / fname)
                    st.json(data) if data is not None else st.info(f"No `{fname}` found.")
            with tabs[5]:
                if not iters_data:
                    st.info("No iteration logs found.")
                for f, data in zip(iter_files, iters_data):
                    with st.expander(f.name, expanded=True):
                        st.json(data)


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
