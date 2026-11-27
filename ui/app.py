"""
ForgeAI — Polished Web UI (Streamlit)

Matches the ForgeAI maritime-factory design system:
- Dark navy sidebar with navigation (Home, Run Factory, Chat with Agent, View Reports, About)
- Live Ollama / LLM readiness indicator
- Home Quick Start with drag-and-drop document upload, "What happens next?" guide, and Demo Examples
- Run Factory, Chat with Agent, View Reports (with metrics & charts), and About pages
"""

from __future__ import annotations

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

# ─────────────────────────────────────────────────────────────────────────────
# Inline SVG Assets (zero external dependencies)
# ─────────────────────────────────────────────────────────────────────────────

FACTORY_LOGO_SVG = """
<svg width="56" height="56" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <g filter="url(#glow)" stroke="#38BDF8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
    <path d="M10 52V30l12 8V30l12 8V22h10v30H10z" fill="rgba(56,189,248,0.14)"/>
    <path d="M46 22V12h6v10"/>
    <path d="M49 9c2-2 5-2 7 0s5 2 7 0" stroke="#7DD3FC" stroke-width="1.8"/>
    <rect x="17" y="42" width="5" height="5" rx="1" fill="#38BDF8"/>
    <rect x="27" y="42" width="5" height="5" rx="1" fill="#38BDF8"/>
    <rect x="37" y="42" width="5" height="5" rx="1" fill="#38BDF8"/>
  </g>
</svg>
"""

ROBOT_WAVE_SVG = """
<svg width="88" height="88" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg">
  <circle cx="50" cy="12" r="4" fill="#38BDF8"/>
  <line x1="50" y1="16" x2="50" y2="24" stroke="#3B82F6" stroke-width="3"/>
  <rect x="25" y="24" width="50" height="36" rx="14" fill="#FFFFFF" stroke="#2563EB" stroke-width="3"/>
  <rect x="32" y="32" width="36" height="20" rx="8" fill="#0F172A"/>
  <path d="M39 42c0-2.5 2-4 4-4s4 1.5 4 4" stroke="#38BDF8" stroke-width="2.8" stroke-linecap="round"/>
  <path d="M53 42c0-2.5 2-4 4-4s4 1.5 4 4" stroke="#38BDF8" stroke-width="2.8" stroke-linecap="round"/>
  <path d="M45 48c2.5 2 7.5 2 10 0" stroke="#7DD3FC" stroke-width="2" stroke-linecap="round"/>
  <rect x="33" y="63" width="34" height="26" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="3"/>
  <circle cx="50" cy="75" r="5" fill="#DBEAFE" stroke="#3B82F6" stroke-width="2"/>
  <path d="M25 69c-8-4-12-12-10-20" stroke="#2563EB" stroke-width="5" stroke-linecap="round"/>
  <circle cx="15" cy="46" r="5" fill="#93C5FD" stroke="#2563EB" stroke-width="2.5"/>
  <path d="M75 70c7 3 10 8 9 14" stroke="#2563EB" stroke-width="5" stroke-linecap="round"/>
</svg>
"""

ROBOT_THUMBS_SVG = """
<svg width="72" height="72" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg">
  <circle cx="54" cy="12" r="4" fill="#22C55E"/>
  <line x1="54" y1="16" x2="54" y2="24" stroke="#2563EB" stroke-width="3"/>
  <rect x="29" y="24" width="50" height="36" rx="14" fill="#FFFFFF" stroke="#2563EB" stroke-width="3"/>
  <rect x="36" y="32" width="36" height="20" rx="8" fill="#0F172A"/>
  <circle cx="46" cy="41" r="3.2" fill="#38BDF8"/>
  <circle cx="62" cy="41" r="3.2" fill="#38BDF8"/>
  <path d="M48 48c3 2.2 9 2.2 12 0" stroke="#4ADE80" stroke-width="2.2" stroke-linecap="round"/>
  <rect x="37" y="63" width="34" height="26" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="3"/>
  <path d="M29 74c-8 0-14-4-14-12v-6" stroke="#2563EB" stroke-width="5" stroke-linecap="round"/>
  <rect x="10" y="47" width="10" height="12" rx="4" fill="#86EFAC" stroke="#16A34A" stroke-width="2.2"/>
</svg>
"""

SHIP_SIDEBAR_SVG = """
<svg width="100%" height="96" viewBox="0 0 220 96" fill="none" xmlns="http://www.w3.org/2000/svg">
  <path d="M0 78 Q30 70 60 78 T120 78 T180 78 T220 78 L220 96 L0 96 Z" fill="#1D4ED8" opacity="0.45"/>
  <path d="M0 84 Q35 76 70 84 T140 84 T220 84 L220 96 L0 96 Z" fill="#2563EB" opacity="0.6"/>
  <path d="M46 68 L174 68 L160 82 L58 82 Z" fill="#0F172A" stroke="#60A5FA" stroke-width="1.5"/>
  <rect x="74" y="50" width="70" height="18" rx="2" fill="#E2E8F0"/>
  <rect x="86" y="37" width="44" height="13" rx="2" fill="#CBD5E1"/>
  <rect x="102" y="25" width="12" height="12" rx="1" fill="#38BDF8"/>
  <line x1="108" y1="12" x2="108" y2="25" stroke="#93C5FD" stroke-width="2"/>
  <rect x="82" y="55" width="8" height="5" fill="#1E3A8A"/>
  <rect x="96" y="55" width="8" height="5" fill="#1E3A8A"/>
  <rect x="110" y="55" width="8" height="5" fill="#1E3A8A"/>
  <rect x="124" y="55" width="8" height="5" fill="#1E3A8A"/>
</svg>
"""

OFFICE_THUMB_SVG = """
<svg width="84" height="68" viewBox="0 0 100 80" fill="none" xmlns="http://www.w3.org/2000/svg">
  <rect width="100" height="80" rx="10" fill="#DBEAFE"/>
  <circle cx="80" cy="18" r="9" fill="#FDE68A"/>
  <rect x="16" y="26" width="24" height="46" rx="2" fill="#3B82F6"/>
  <rect x="44" y="16" width="26" height="56" rx="2" fill="#1D4ED8"/>
  <rect x="72" y="34" width="16" height="38" rx="2" fill="#60A5FA"/>
  <rect x="21" y="32" width="5" height="5" fill="#EFF6FF"/><rect x="30" y="32" width="5" height="5" fill="#EFF6FF"/>
  <rect x="21" y="42" width="5" height="5" fill="#EFF6FF"/><rect x="30" y="42" width="5" height="5" fill="#EFF6FF"/>
  <rect x="50" y="24" width="5" height="5" fill="#EFF6FF"/><rect x="59" y="24" width="5" height="5" fill="#EFF6FF"/>
  <rect x="50" y="34" width="5" height="5" fill="#EFF6FF"/><rect x="59" y="34" width="5" height="5" fill="#EFF6FF"/>
  <rect x="50" y="44" width="5" height="5" fill="#EFF6FF"/><rect x="59" y="44" width="5" height="5" fill="#EFF6FF"/>
</svg>
"""

SHIP_THUMB_SVG = """
<svg width="84" height="68" viewBox="0 0 100 80" fill="none" xmlns="http://www.w3.org/2000/svg">
  <rect width="100" height="80" rx="10" fill="#E0F2FE"/>
  <path d="M0 58 Q25 52 50 58 T100 58 L100 80 L0 80 Z" fill="#2563EB" opacity="0.8"/>
  <path d="M18 54 L82 54 L74 64 L26 64 Z" fill="#0F172A"/>
  <rect x="32" y="40" width="36" height="14" rx="2" fill="#FFFFFF" stroke="#64748B" stroke-width="1.2"/>
  <rect x="40" y="30" width="20" height="10" rx="2" fill="#CBD5E1"/>
  <rect x="48" y="21" width="6" height="9" fill="#F97316"/>
</svg>
"""

# ─────────────────────────────────────────────────────────────────────────────
# Custom CSS matching the light-blue & dark-navy ForgeAI theme
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
<style>
/* App canvas */
.stApp {
    background: linear-gradient(180deg, #EAF1FC 0%, #F4F7FD 42%, #F1F5FD 100%);
    color: #0F172A;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}

/* Hide default Streamlit header chrome */
header[data-testid="stHeader"] {
    background: transparent;
}
.block-container {
    padding-top: 1.4rem;
    padding-bottom: 2.5rem;
    max-width: 1180px;
}

/* Dark navy sidebar */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #162238 0%, #101A2D 100%);
    border-right: 1px solid rgba(255,255,255,0.08);
}
section[data-testid="stSidebar"] * {
    color: #E2E8F0 !important;
}
section[data-testid="stSidebar"] .stRadio > div {
    gap: 0.35rem;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label {
    background: transparent;
    border-radius: 10px;
    padding: 0.55rem 0.9rem;
    margin-bottom: 0.15rem;
    transition: all 0.15s ease;
    border: 1px solid transparent;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
    background: rgba(59, 130, 246, 0.16);
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(90deg, #2563EB 0%, #3B82F6 100%);
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.38);
}
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {
    display: none;
}

/* Cards */
.forge-card {
    background: #FFFFFF;
    border-radius: 16px;
    padding: 1.4rem 1.6rem;
    border: 1px solid #E2E8F0;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.05);
    margin-bottom: 1.1rem;
}
.forge-info-box {
    background: #F0F6FF;
    border: 1px solid #DBEAFE;
    border-radius: 14px;
    padding: 1.1rem 1.25rem;
    color: #1E293B;
}
.forge-ready-card {
    background: linear-gradient(135deg, #EAF8EE 0%, #E0F2FE 100%);
    border: 1px solid #BBF7D0;
    border-radius: 16px;
    padding: 1.2rem 1.35rem;
    box-shadow: 0 6px 20px rgba(15, 23, 42, 0.04);
}
.forge-demo-card {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 14px;
    padding: 0.9rem;
    height: 100%;
}
.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 999px;
    padding: 0.3rem 0.85rem;
    font-size: 0.85rem;
    font-weight: 600;
    color: #0F172A;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}
.dot-green { width: 9px; height: 9px; border-radius: 50%; background: #22C55E; display: inline-block; }
.dot-amber { width: 9px; height: 9px; border-radius: 50%; background: #F59E0B; display: inline-block; }

/* Primary buttons */
.stButton > button[kind="primary"] {
    background: linear-gradient(90deg, #1D4ED8 0%, #2563EB 100%);
    color: #FFFFFF;
    border: none;
    border-radius: 999px;
    padding: 0.55rem 1.45rem;
    font-weight: 600;
    box-shadow: 0 6px 16px rgba(37, 99, 235, 0.28);
}
.stButton > button[kind="primary"]:hover {
    background: linear-gradient(90deg, #1E40AF 0%, #1D4ED8 100%);
}
.stButton > button[kind="secondary"] {
    border-radius: 999px;
    border: 1px solid #BFDBFE;
    color: #1D4ED8;
    background: #EFF6FF;
    font-weight: 600;
}

/* Text areas & inputs on light background */
.stTextArea textarea, .stTextInput input {
    background: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 10px !important;
}
</style>
""",
    unsafe_allow_html=True,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _check_ollama_ready() -> bool:
    """Return True if local Ollama is responding on port 11434."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.2) as resp:
            return resp.status == 200
    except Exception:
        return bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENROUTER_API_KEY") or os.environ.get("GEMINI_API_KEY"))


def _save_uploaded_files(uploaded_files) -> str:
    """Persist Streamlit uploaded files to a temporary directory and return its path."""
    tmp_dir = tempfile.mkdtemp(prefix="forgeai_docs_")
    for uf in uploaded_files:
        dest = Path(tmp_dir) / uf.name
        dest.write_bytes(uf.getbuffer())
    return tmp_dir


def _load_json(path: Path) -> dict | None:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _run_pipeline_ui(brief: str, doc_folder: str, output_dir: str, max_iters: int) -> None:
    """Execute ForgeAI factory and store result in session_state."""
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
        f"""
        <div style="text-align:center; padding: 0.6rem 0 1.2rem 0;">
            {FACTORY_LOGO_SVG}
            <div style="font-size:1.55rem; font-weight:800; letter-spacing:-0.02em; margin-top:0.2rem;">ForgeAI</div>
            <div style="font-size:0.82rem; color:#94A3B8 !important; line-height:1.3;">
                The Agent That<br/>Builds Agents
            </div>
        </div>
        """,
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

    st.markdown("<div style='height: 3.5rem;'></div>", unsafe_allow_html=True)
    st.markdown(SHIP_SIDEBAR_SVG, unsafe_allow_html=True)


# Top-right Ready status pill
is_ready = _check_ollama_ready()
status_html = (
    '<span class="status-pill"><span class="dot-green"></span> Ready</span>'
    if is_ready
    else '<span class="status-pill"><span class="dot-amber"></span> LLM Offline (start Ollama or set API key)</span>'
)
_, top_right = st.columns([4, 1.5])
with top_right:
    st.markdown(f"<div style='text-align:right;'>{status_html}</div>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 1: HOME (matches the mockup)
# ─────────────────────────────────────────────────────────────────────────────
if page == "🏠  Home":
    # Hero banner
    hero_c1, hero_c2 = st.columns([0.14, 0.86])
    with hero_c1:
        st.markdown(ROBOT_WAVE_SVG, unsafe_allow_html=True)
    with hero_c2:
        st.markdown(
            """
            <div style="padding-top:0.35rem;">
                <div style="font-size:2.25rem; font-weight:800; color:#0F172A; letter-spacing:-0.03em; line-height:1.15;">
                    Welcome to ForgeAI!
                </div>
                <div style="font-size:1.05rem; color:#475569; margin-top:0.25rem;">
                    Turn a simple request into a fully tested, reliable AI agent.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Quick Start card
    with st.container():
        st.markdown(
            '<div class="forge-card"><div style="font-size:1.15rem; font-weight:700; margin-bottom:0.4rem;">✨ Quick Start</div>',
            unsafe_allow_html=True,
        )
        home_brief = st.text_area(
            '1. Enter your request (e.g. "I need an assistant that answers HR policy questions")',
            value="I need an assistant that answers HR policy questions for shore staff.",
            height=82,
            key="home_brief",
        )

        col_up, col_next = st.columns([1.35, 1])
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
                    <div style="font-weight:700; margin-bottom:0.45rem;">💡 What happens next?</div>
                    <ol style="margin:0; padding-left:1.2rem; line-height:1.65; font-size:0.92rem; color:#334155;">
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
        st.markdown("</div>", unsafe_allow_html=True)

        if run_clicked:
            if uploaded:
                folder = _save_uploaded_files(uploaded)
                out_dir = "output/custom_upload"
            else:
                folder = "demos/demo1/docs"
                out_dir = "output/custom_quickstart"
                st.info("No files uploaded — using `demos/demo1/docs` as sample knowledge base.")
            _run_pipeline_ui(home_brief, folder, out_dir, max_iters=2)

    # Bottom row: Our Demo Examples + Ready Card
    col_demos, col_ready = st.columns([2.05, 1])

    with col_demos:
        st.markdown(
            '<div class="forge-card"><div style="font-size:1.08rem; font-weight:700; margin-bottom:0.75rem;">🏆 Our Demo Examples</div>',
            unsafe_allow_html=True,
        )
        d1, d2 = st.columns(2)
        with d1:
            st.markdown(
                f"""
                <div class="forge-demo-card">
                    <div style="display:flex; gap:0.75rem; align-items:center;">
                        <div>{OFFICE_THUMB_SVG}</div>
                        <div>
                            <div style="font-weight:700; font-size:0.95rem; color:#0F172A;">Demo 1: HR Policy Assistant</div>
                            <div style="font-size:0.83rem; color:#475569; margin-top:0.2rem;">Answers HR questions using company policies.</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Run Demo 1 →", key="btn_demo1", use_container_width=True):
                brief1 = Path("demos/demo1/brief.txt").read_text(encoding="utf-8").strip()
                _run_pipeline_ui(brief1, "demos/demo1/docs", "output/demo1", max_iters=2)

        with d2:
            st.markdown(
                f"""
                <div class="forge-demo-card">
                    <div style="display:flex; gap:0.75rem; align-items:center;">
                        <div>{SHIP_THUMB_SVG}</div>
                        <div>
                            <div style="font-weight:700; font-size:0.95rem; color:#0F172A;">Demo 2: Procurement Assistant</div>
                            <div style="font-size:0.83rem; color:#475569; margin-top:0.2rem;">Helps find ship spare parts and check availability.</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Run Demo 2 →", key="btn_demo2", use_container_width=True):
                brief2 = Path("demos/demo2/brief.txt").read_text(encoding="utf-8").strip()
                _run_pipeline_ui(brief2, "demos/demo2/docs", "output/demo2", max_iters=2)

        st.markdown("</div>", unsafe_allow_html=True)

    with col_ready:
        st.markdown(
            f"""
            <div class="forge-ready-card">
                <div style="font-weight:700; font-size:1.02rem; color:#166534;">✓ Your ForgeAI Factory is ready!</div>
                <div style="font-size:0.88rem; color:#334155; margin-top:0.3rem;">Start now and see the magic happen... ✨</div>
                <div style="text-align:right; margin-top:0.35rem;">{ROBOT_THUMBS_SVG}</div>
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

    with st.container():
        st.markdown('<div class="forge-card">', unsafe_allow_html=True)
        c1, c2 = st.columns([2, 1])
        with c1:
            brief = st.text_area(
                "One-paragraph brief",
                value="I need an assistant that answers HR policy questions for shore staff at a maritime company.",
                height=120,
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
        st.markdown("</div>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# PAGE 3: CHAT WITH AGENT
# ─────────────────────────────────────────────────────────────────────────────
elif page == "💬  Chat with Agent":
    st.markdown("## 💬 Chat with Generated Agent")
    st.caption("Load any declarative `agent_definition.json` produced by ForgeAI and test it live.")

    preset = st.radio(
        "Select Agent",
        ["Demo 1 — HR Policy Assistant", "Demo 2 — Ship-Spares Procurement Assistant", "Custom Path"],
        horizontal=True,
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

    # Show active agent metadata pill bar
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
    )
    out_path = Path(run_choice)

    if not out_path.exists():
        st.info(f"No artifacts found in `{run_choice}` yet. Run the factory first.")
    else:
        sc = _load_json(out_path / "scorecard.json")
        if sc:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Eval Cases", sc.get("total_cases", 0))
            m2.metric("Passed Cases", sc.get("total_passed", 0))
            m3.metric("Pass Rate", f"{sc.get('pass_rate', 0) * 100:.1f}%")
            dims = sc.get("by_dimension", {})
            m4.metric("Refusal Accuracy", f"{dims.get('refusal_correct', 0) * 100:.1f}%")

        tabs = st.tabs(["📝 Honest Report", "🤖 Agent Definition", "📋 Requirements", "🛡️ Groundability", "🧪 Eval Set", "🔄 Iterations"])

        with tabs[0]:
            rep = out_path / "report.md"
            if rep.exists():
                st.markdown(rep.read_text(encoding="utf-8"))
            else:
                st.info("No `report.md` found.")

        for idx, fname in enumerate(["agent_definition.json", "requirements.json", "groundability_report.json", "eval_set.json"], start=1):
            with tabs[idx]:
                data = _load_json(out_path / fname)
                if data is not None:
                    st.json(data)
                else:
                    st.info(f"No `{fname}` found.")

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
    st.markdown(
        """
        <div class="forge-card">
            <h4 style="margin-top:0;">The Agent That Builds Agents</h4>
            <p style="color:#334155;">
                ForgeAI takes a one-paragraph brief and a folder of documents (PDF, CSV, TXT, MD), then autonomously:
            </p>
            <ol style="color:#334155; line-height:1.7;">
                <li><b>Intake Interviewer</b> — Asks up to 5 clarifying questions and produces a structured requirements contract.</li>
                <li><b>Groundability Guard</b> — Verifies every must-answer topic against the actual documents and flags gaps before generation.</li>
                <li><b>Agent Generator</b> — Crafts the system prompt, TF-IDF retrieval settings, minimal tool selection, and output contract.</li>
                <li><b>Eval Generator</b> — Synthesizes 20+ test cases (grounded, out-of-scope, edge cases) directly from the corpus.</li>
                <li><b>Bias-Defended Judge</b> — Combines deterministic checks with an LLM-as-judge hardened against position, verbosity, and self-preference bias.</li>
                <li><b>Critic–Optimizer Loop</b> — Classifies failures and applies targeted patches (max 3 iterations) with full change logs.</li>
                <li><b>Honest Reporter</b> — Reports per-iteration scorecards and candidly explains every remaining failure.</li>
            </ol>
        </div>
        """,
        unsafe_allow_html=True,
    )
