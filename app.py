import html
import json
import time

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from config.llm import FAST_MODEL, MAIN_MODEL  # noqa: E402  (needs env loaded first)
from graph.workflow import graph  # noqa: E402

# ---------------------------------------------------------------------------
# Static data
# ---------------------------------------------------------------------------

AGENTS = [
    ("context", "Context Agent", "Identifică cursa și sesiunea", "🧭"),
    ("data_analyst", "Data Agent", "Interoghează OpenF1 cu tool-uri", "🛰️"),
    ("strategy_analyst", "Strategy Agent", "Analizează strategia și ritmul", "🧠"),
    ("race_engineer", "Race Engineer", "Scrie raportul final", "🎧"),
]
AGENT_IDS = [a[0] for a in AGENTS]

TOOL_LABELS = {
    "get_driver_info": "Profil pilot",
    "get_team_info": "Info echipă",
    "get_driver_standings": "Clasament piloți",
    "get_team_session_result": "Rezultat echipă",
    "get_weather": "Meteo pistă",
    "get_lap_times": "Timpi pe tur",
    "get_pit_stops": "Opriri la boxe",
    "get_race_control": "Direcția de cursă",
    "get_stints": "Stinturi anvelope",
    "get_position_history": "Istoric poziții",
    "get_driver_session_analysis": "Analiză completă pilot",
}

SUGGESTIONS = [
    ("📉", "Poziții pierdute", "De ce a pierdut Charles Leclerc poziții in Belgia 2023?"),
    ("⚙️", "Strategie anvelope", "Analizează strategia de anvelope a lui Max Verstappen în Belgia 2023."),
    ("🌡️", "Impact meteo", "Cum a influențat temperatura pistei performanța Ferrari în Belgia 2023?"),
    ("👤", "Profil pilot", "Spune-mi despre Lando Norris."),
]

# ---------------------------------------------------------------------------
# Page + styling
# ---------------------------------------------------------------------------

st.set_page_config(page_title="F1 Race Engineer AI", page_icon="🏎️", layout="wide")

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

html, body, [class*="css"], .stMarkdown, .stChatMessage, button, input, textarea {
    font-family: 'Inter', system-ui, sans-serif !important;
}
code, pre, .mono { font-family: 'JetBrains Mono', monospace !important; }

#MainMenu, footer, [data-testid="stDecoration"] { display: none !important; }
[data-testid="stHeader"] { background: transparent; }

.stApp {
    background:
        radial-gradient(900px 500px at 85% -10%, rgba(255,59,78,.14), transparent 60%),
        radial-gradient(800px 500px at -10% 10%, rgba(124,92,255,.14), transparent 60%),
        #0B0D12;
}
.block-container { max-width: 980px; padding-top: 2.2rem; padding-bottom: 7rem; }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {
    background: rgba(17,20,29,.92);
    border-right: 1px solid rgba(255,255,255,.06);
}
.brand { display:flex; align-items:center; gap:.7rem; margin:.2rem 0 1.2rem; }
.brand-logo {
    width:42px; height:42px; border-radius:12px; display:grid; place-items:center; font-size:1.35rem;
    background: linear-gradient(135deg,#FF3B4E,#7C5CFF); box-shadow:0 6px 24px rgba(255,59,78,.35);
}
.brand-name { font-weight:800; font-size:1.05rem; letter-spacing:-.01em; line-height:1.1; }
.brand-sub { font-size:.75rem; color:#8B93A7; }
.side-label {
    font-size:.68rem; font-weight:700; letter-spacing:.12em; text-transform:uppercase;
    color:#6B7387; margin:1.3rem 0 .55rem;
}
.model-card {
    border:1px solid rgba(255,255,255,.07); border-radius:12px; padding:.7rem .85rem;
    background:rgba(255,255,255,.025); font-size:.82rem;
}
.model-card .row { display:flex; justify-content:space-between; padding:.15rem 0; color:#9AA2B5; }
.model-card .row b { color:#E8EAF0; font-weight:600; }
.dot-live { display:inline-block; width:7px; height:7px; border-radius:50%; background:#2EE59D;
            box-shadow:0 0 0 4px rgba(46,229,157,.15); margin-right:.4rem; }

/* ---------- agent pipeline ---------- */
.pipeline { display:flex; flex-direction:column; gap:.35rem; }
.pipeline.horizontal { flex-direction:row; gap:.5rem; margin:.2rem 0 .6rem; }
.agent {
    display:flex; align-items:center; gap:.6rem; padding:.55rem .7rem; border-radius:11px;
    border:1px solid rgba(255,255,255,.06); background:rgba(255,255,255,.02);
    transition: all .25s ease; flex:1; min-width:0;
}
.agent .ic { width:30px; height:30px; border-radius:9px; display:grid; place-items:center;
             background:rgba(255,255,255,.05); font-size:.95rem; flex-shrink:0; }
.agent .nm { font-size:.8rem; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.agent .ds { font-size:.7rem; color:#7D859A; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.agent.active { border-color:rgba(255,59,78,.55); background:rgba(255,59,78,.08);
                box-shadow:0 0 0 3px rgba(255,59,78,.08); }
.agent.active .ic { animation:pulse 1.2s ease-in-out infinite; background:rgba(255,59,78,.2); }
.agent.done { border-color:rgba(46,229,157,.35); }
.agent.done .ic { background:rgba(46,229,157,.15); }
.agent.skipped { opacity:.38; }
@keyframes pulse { 0%,100% { transform:scale(1); } 50% { transform:scale(1.12); } }

/* ---------- hero ---------- */
.hero { text-align:center; padding:3.2rem 0 1.6rem; }
.hero-badge {
    display:inline-flex; align-items:center; gap:.45rem; padding:.32rem .8rem; border-radius:999px;
    font-size:.75rem; color:#C9CEDB; border:1px solid rgba(255,255,255,.1); background:rgba(255,255,255,.03);
}
.hero h1 {
    font-size:3rem; font-weight:800; letter-spacing:-.035em; margin:1rem 0 .4rem; line-height:1.05;
    background:linear-gradient(120deg,#FFFFFF 10%,#FF8A96 45%,#A48BFF 90%);
    -webkit-background-clip:text; background-clip:text; color:transparent;
}
.hero p { color:#8B93A7; font-size:1.02rem; max-width:560px; margin:0 auto; }

.stButton > button {
    border-radius:12px; border:1px solid rgba(255,255,255,.08); background:rgba(255,255,255,.025);
    color:#D5D9E3; transition:all .2s ease;
}
.stButton > button:hover {
    border-color:rgba(255,59,78,.55); background:rgba(255,59,78,.07); color:#fff; transform:translateY(-1px);
}
.st-key-sugg-grid .stButton > button { min-height:120px; align-items:flex-start; width:100%; padding:.8rem 1rem; white-space:normal;
    justify-content:flex-start; }
.st-key-sugg-grid .stButton > button * {
    text-align:left !important; white-space:normal !important; overflow:visible !important;
    text-overflow:clip !important; justify-content:flex-start !important; }
.st-key-sugg-grid .stButton > button p { font-size:.86rem; line-height:1.45; color:#9AA2B5; margin:0; }
.st-key-sugg-grid .stButton > button strong { display:block; color:#fff; font-size:.92rem; margin-bottom:.25rem; }

/* ---------- chat ---------- */
[data-testid="stChatMessage"] { background:transparent; padding:.4rem 0; }
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"] { border-radius:10px; }
[data-testid="stChatInput"] {
    border-radius:16px !important; border:1px solid rgba(255,255,255,.1) !important;
    background:rgba(20,24,34,.85) !important; backdrop-filter:blur(12px);
}
[data-testid="stChatInput"]:focus-within { border-color:rgba(255,59,78,.6) !important;
    box-shadow:0 0 0 4px rgba(255,59,78,.1); }

.chips { display:flex; flex-wrap:wrap; gap:.4rem; margin:.1rem 0 .9rem; }
.chip {
    display:inline-flex; align-items:center; gap:.35rem; padding:.26rem .65rem; border-radius:999px;
    font-size:.74rem; border:1px solid rgba(255,255,255,.09); background:rgba(255,255,255,.035); color:#C9CEDB;
}
.chip b { color:#fff; font-weight:600; }
.chip.accent { border-color:rgba(124,92,255,.4); background:rgba(124,92,255,.1); }

.report-card {
    border:1px solid rgba(255,255,255,.07); border-radius:16px; padding:1.2rem 1.4rem .6rem;
    background:linear-gradient(180deg, rgba(255,255,255,.035), rgba(255,255,255,.012));
}
.report-head { display:flex; align-items:center; gap:.5rem; font-size:.72rem; font-weight:700;
               letter-spacing:.12em; text-transform:uppercase; color:#8B93A7; margin-bottom:.6rem; }

/* tool trace */
.trace { display:flex; flex-direction:column; gap:.3rem; }
.tcall {
    display:flex; align-items:center; gap:.6rem; padding:.45rem .65rem; border-radius:10px;
    background:rgba(255,255,255,.025); border:1px solid rgba(255,255,255,.05); font-size:.8rem;
}
.tcall .rd { font-size:.66rem; color:#6B7387; font-weight:700; min-width:44px; }
.tcall .tn { font-weight:600; color:#E8EAF0; }
.tcall .ta { color:#7D859A; font-size:.72rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; flex:1; }
.tcall .tm { color:#8B93A7; font-size:.72rem; }
.tcall .st { width:8px; height:8px; border-radius:50%; flex-shrink:0; }
.st.ok { background:#2EE59D; } .st.err { background:#FF5C6C; }
.st.run { background:#FFB020; animation:pulse 1s infinite; }

.thinking {
    display:flex; align-items:center; gap:.65rem; padding:.7rem .9rem; border-radius:12px; margin-bottom:.5rem;
    background:linear-gradient(90deg, rgba(255,59,78,.10), rgba(124,92,255,.10));
    border:1px solid rgba(255,255,255,.08); font-size:.88rem; font-weight:500;
}
.thinking .elapsed { margin-left:auto; color:#8B93A7; font-size:.78rem; font-variant-numeric:tabular-nums; }
.spin { width:16px; height:16px; border-radius:50%; border:2px solid rgba(255,255,255,.15);
        border-top-color:#FF3B4E; border-right-color:#A48BFF; animation:spin .8s linear infinite; }
@keyframes spin { to { transform:rotate(360deg); } }

.stTabs [data-baseweb="tab-list"] { gap:.3rem; }
.stTabs [data-baseweb="tab"] { border-radius:9px; padding:.35rem .8rem; font-size:.82rem; }
table { font-size:.85rem; }
</style>
""",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------


def pipeline_html(states: dict, horizontal: bool = False) -> str:
    items = []
    for agent_id, name, desc, icon in AGENTS:
        cls = states.get(agent_id, "")
        items.append(
            f'<div class="agent {cls}"><div class="ic">{icon}</div>'
            f'<div style="min-width:0"><div class="nm">{name}</div><div class="ds">{desc}</div></div></div>'
        )
    return f'<div class="pipeline {"horizontal" if horizontal else ""}">{"".join(items)}</div>'


def trace_html(tools: list) -> str:
    if not tools:
        return '<div class="tcall"><span class="ta">Niciun tool apelat încă…</span></div>'
    rows = []
    for t in tools:
        status = "run" if t.get("running") else ("ok" if t.get("ok", True) else "err")
        args = ", ".join(f"{k}={v}" for k, v in (t.get("args") or {}).items())
        timing = "" if t.get("running") else f'{t.get("seconds", 0)}s · {t.get("chars", 0):,} car.'
        label = TOOL_LABELS.get(t["tool"], t["tool"])
        rows.append(
            f'<div class="tcall"><span class="st {status}"></span>'
            f'<span class="rd">RUNDA {t.get("round", "?")}</span>'
            f'<span class="tn">{html.escape(label)}</span>'
            f'<span class="ta mono">{html.escape(t["tool"])}({html.escape(args)})</span>'
            f'<span class="tm">{timing}</span></div>'
        )
    return f'<div class="trace">{"".join(rows)}</div>'


def chips_html(msg: dict) -> str:
    ctx = msg.get("context") or {}
    chips = []
    if ctx.get("country_name"):
        chips.append(f'<span class="chip">📍 <b>{html.escape(str(ctx["country_name"]))}</b></span>')
    if ctx.get("year"):
        chips.append(f'<span class="chip">📅 <b>{ctx["year"]}</b></span>')
    if ctx.get("session_name"):
        chips.append(f'<span class="chip">🏁 <b>{html.escape(str(ctx["session_name"]))}</b></span>')
    if ctx.get("session_key"):
        chips.append(f'<span class="chip mono">session_key {ctx["session_key"]}</span>')
    n_tools = len(msg.get("tools") or [])
    chips.append(f'<span class="chip accent">🛠️ <b>{n_tools}</b> tool-uri</span>')
    if msg.get("elapsed"):
        chips.append(f'<span class="chip">⏱️ <b>{msg["elapsed"]:.0f}s</b></span>')
    return f'<div class="chips">{"".join(chips)}</div>'


def render_assistant(msg: dict):
    if msg.get("error"):
        st.error(msg["error"])
        return

    st.markdown(chips_html(msg), unsafe_allow_html=True)

    tab_report, tab_strategy, tab_trace, tab_raw = st.tabs(
        ["📋 Raport", "🧠 Analiză strategică", "🛠️ Trace agenți", "🗂️ Date brute"]
    )
    with tab_report:
        st.markdown(
            '<div class="report-head"><span class="dot-live"></span>Raportul inginerului de cursă</div>',
            unsafe_allow_html=True,
        )
        st.markdown(msg.get("report") or "_Nu a fost generat niciun raport._")
    with tab_strategy:
        st.markdown(msg.get("strategy") or "_Strategy Agent nu a rulat pentru această întrebare._")
    with tab_trace:
        st.markdown(pipeline_html(msg.get("agents") or {}, horizontal=True), unsafe_allow_html=True)
        st.markdown(trace_html(msg.get("tools") or []), unsafe_allow_html=True)
    with tab_raw:
        raw = msg.get("raw")
        if raw:
            text = raw if isinstance(raw, str) else json.dumps(raw, indent=2, ensure_ascii=False, default=str)
            st.code(text[:30000], language="text")
        else:
            st.caption("Nu există date brute.")


def final_agent_states(done: list) -> dict:
    """Agents that finished -> done; agents before the last finished one that never ran -> skipped."""
    states = {a: "done" for a in done}
    if done:
        last = max(AGENT_IDS.index(a) for a in done)
        for a in AGENT_IDS[:last]:
            states.setdefault(a, "skipped")
    return states


def live_agent_states(done: list, tool_running: bool) -> dict:
    states = final_agent_states(done)
    if tool_running or (done and done[-1] in ("context",)):
        states["data_analyst"] = "active"
    else:
        nxt = next((a for a in AGENT_IDS if a not in states), None)
        if nxt:
            states[nxt] = "active"
    return states


# ---------------------------------------------------------------------------
# Running the agents
# ---------------------------------------------------------------------------


def run_agents(question: str) -> dict:
    started = time.perf_counter()
    done, tools, final_state = [], [], {}
    label = {"text": "Router-ul alege traseul prin agenți…"}

    status_ph, pipe_ph, trace_ph, stream_ph = st.empty(), st.empty(), st.empty(), st.empty()
    streamed = []

    def refresh(tool_running=False):
        secs = time.perf_counter() - started
        status_ph.markdown(
            f'<div class="thinking"><span class="spin"></span><span>{html.escape(label["text"])}</span>'
            f'<span class="elapsed">{secs:.0f}s</span></div>',
            unsafe_allow_html=True,
        )
        pipe_ph.markdown(pipeline_html(live_agent_states(done, tool_running), horizontal=True), unsafe_allow_html=True)
        trace_ph.markdown(trace_html(tools), unsafe_allow_html=True)

    refresh()
    try:
        for mode, chunk in graph.stream({"question": question}, stream_mode=["updates", "custom", "messages"]):
            if mode == "messages":
                # Token stream: show the final report as it is being written.
                token, meta = chunk
                if meta.get("langgraph_node") == "race_engineer" and isinstance(token.content, str) and token.content:
                    if not streamed:
                        label["text"] = "Race Engineer scrie raportul…"
                        refresh()
                    streamed.append(token.content)
                    stream_ph.markdown("".join(streamed) + " ▌")
                continue
            if mode == "custom":
                if chunk.get("type") == "tool_start":
                    tools.append({**chunk, "running": True})
                    label["text"] = f"Data Agent apelează {TOOL_LABELS.get(chunk['tool'], chunk['tool'])}…"
                    refresh(tool_running=True)
                elif chunk.get("type") == "tool_end":
                    for t in reversed(tools):
                        if t["tool"] == chunk["tool"] and t.get("args") == chunk.get("args") and t.get("running"):
                            t.update(chunk, running=False)
                            break
                    label["text"] = "Data Agent decide dacă mai are nevoie de date…"
                    refresh(tool_running=True)
            else:
                for node, values in chunk.items():
                    if node in AGENT_IDS and node not in done:
                        done.append(node)
                    if values:
                        final_state.update(values)
                    nxt = next((a for a in AGENTS if a[0] not in final_agent_states(done)), None)
                    if nxt:
                        label["text"] = f"{nxt[1]}: {nxt[2].lower()}…"
                refresh()
    except Exception as exc:
        status_ph.empty()
        stream_ph.empty()
        message = f"Eroare: {exc}"
        if "rate_limit" in str(exc) or "429" in str(exc):
            message = ("Limita de utilizare Groq a fost atinsă (tokeni pe minut sau pe zi). "
                       "Încearcă din nou peste câteva minute. Detaliu: " + str(exc)[:300])
        return {"role": "assistant", "error": message, "tools": tools, "agents": final_agent_states(done)}

    status_ph.empty()
    pipe_ph.empty()
    trace_ph.empty()
    stream_ph.empty()

    return {
        "role": "assistant",
        "report": final_state.get("report"),
        "strategy": final_state.get("strategy_analysis"),
        "raw": final_state.get("tool_result"),
        "context": {k: final_state.get(k) for k in ("country_name", "year", "session_name", "session_key")},
        "tools": tools,
        "agents": final_agent_states(done),
        "elapsed": time.perf_counter() - started,
    }


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-logo">🏎️</div><div>'
        '<div class="brand-name">Race Engineer AI</div>'
        '<div class="brand-sub">Multi-agent · LangGraph</div></div></div>',
        unsafe_allow_html=True,
    )
    if st.button("＋  Conversație nouă", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.markdown('<div class="side-label">Echipa de agenți</div>', unsafe_allow_html=True)
    st.markdown(pipeline_html({}), unsafe_allow_html=True)

    st.markdown('<div class="side-label">Model</div>', unsafe_allow_html=True)
    model_name = f"{MAIN_MODEL.split('/')[-1]} → {FAST_MODEL.split('/')[-1]}"
    st.markdown(
        f'<div class="model-card">'
        f'<div class="row"><span><span class="dot-live"></span>Status</span><b>Online</b></div>'
        f'<div class="row"><span>LLM</span><b class="mono" style="font-size:.74rem">{html.escape(str(model_name))}</b></div>'
        f'<div class="row"><span>Provider</span><b>Groq</b></div>'
        f'<div class="row"><span>Date</span><b>OpenF1 API</b></div>'
        f'<div class="row"><span>Tool-uri</span><b>{len(TOOL_LABELS)}</b></div>'
        f"</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="side-label">Notă</div>'
        '<div style="font-size:.76rem;color:#7D859A;line-height:1.5">Fiecare întrebare e analizată '
        "independent; agenții nu țin minte mesajele anterioare.</div>",
        unsafe_allow_html=True,
    )

# Empty state: hero + suggestion cards
pending = None
if not st.session_state.messages:
    st.markdown(
        '<div class="hero"><span class="hero-badge"><span class="dot-live"></span>'
        "4 agenți AI · 10 tool-uri · date reale OpenF1</span>"
        "<h1>Inginerul tău de cursă,<br>alimentat de AI</h1>"
        "<p>Pune o întrebare despre orice cursă, pilot sau echipă. Agenții identifică sesiunea, "
        "extrag datele și îți explică ce s-a întâmplat.</p></div>",
        unsafe_allow_html=True,
    )
    with st.container(key="sugg-grid"):
        cols = st.columns(2)
        for i, (icon, title, prompt) in enumerate(SUGGESTIONS):
            with cols[i % 2]:
                if st.button(f"{icon}  **{title}**\n\n{prompt}", key=f"sugg{i}", use_container_width=True):
                    pending = prompt

# Chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "🏎️"):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            render_assistant(msg)

typed = st.chat_input("Întreabă despre o cursă, un pilot sau o strategie…")
question = typed or pending

if question:
    if pending and not typed:
        # Suggestion clicked from the hero: rerun so the hero disappears first.
        st.session_state.messages.append({"role": "user", "content": question})
        st.session_state.pending_run = True
        st.rerun()
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(question)
    st.session_state.pending_run = True

if st.session_state.get("pending_run"):
    st.session_state.pending_run = False
    last_question = st.session_state.messages[-1]["content"]
    with st.chat_message("assistant", avatar="🏎️"):
        result = run_agents(last_question)
    st.session_state.messages.append(result)
    st.rerun()
