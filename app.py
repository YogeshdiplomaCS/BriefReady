"""BriefReady: turn one pasted project request into an editable brief.

Run with:  streamlit run app.py
"""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from analyzer import (
    add_user_point, ai_available, analyze, check_ai_connection, apply_updates, propose_updates, readiness,
    refresh_missing,
)
from builder import (
    TONES, build_brief, build_checklist, build_questions, checklist_text, highlight_html,
    question_message, sort_points,
)
from database import Store
from models import (
    CATEGORIES, CONFIRMED, MAX_REPLY_CHARS, MAX_REQUEST_CHARS, MISSING, UNCLEAR, Point,
    get_setting,
)

st.set_page_config(page_title="BriefReady", page_icon="📝", layout="wide")

SAMPLES = {
    "Vague: modern website": "Build a modern website quickly.",
    "Mixed: bakery site": (
        "Hi! I need a website for my bakery. It should look clean and simple, with a "
        "contact form and an online ordering page. I will provide the photos and menu. "
        "Please finish by 20 March. Budget is around ₹25,000."),
    "Conflicting: portfolio": (
        "I want a one-page portfolio site, but with a separate contact page and a blog. "
        "No login needed. It is urgent, ASAP, though there is no rush on the blog."),
}
EMOJI = {"Deliverable": "📦", "Pages": "📄", "Features": "⚙️", "Content": "🖼️", "Deadline": "⏰",
         "Budget": "💰", "Responsibilities": "🤝", "Design": "🎨", "Definition of done": "✅",
         "Constraints": "🔧", "Scope": "🎯", "Conflict": "⚡"}
COLORS = {CONFIRMED: ("#16A34A", "#F0FDF4"), UNCLEAR: ("#D97706", "#FFFBEB"),
          MISSING: ("#DC2626", "#FEF2F2")}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap');
.stApp p,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp label,.stApp button,
.stApp input,.stApp textarea,.stApp li{font-family:'Inter',sans-serif}
.stApp{background:linear-gradient(180deg,#FBFAFF 0%,#F5F0FF 100%)}
.block-container{padding-top:1.2rem;max-width:1250px}
/* ---------- sidebar ---------- */
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#F3E8FF 0%,#FFE4F1 100%);
  border-right:1px solid #E9D5FF}
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"]{background:#fff;
  border:1px solid #E9D5FF;border-radius:14px;box-shadow:0 2px 8px rgba(124,58,237,.10)}
section[data-testid="stSidebar"] h5{color:#4C1D95;margin:0 0 4px 0;font-weight:800}
section[data-testid="stSidebar"] .stButton>button{width:100%;border-radius:10px;font-weight:600}
.brand{display:flex;align-items:center;gap:12px;padding:14px;border-radius:16px;color:#fff;
  background:linear-gradient(120deg,#7C3AED,#DB2777);margin-bottom:10px;
  box-shadow:0 6px 16px rgba(124,58,237,.30)}
.brand .logo{font-size:1.7rem;background:rgba(255,255,255,.22);border-radius:12px;padding:4px 10px}
.brand b{font-size:1.15rem;color:#fff}.brand span{font-size:.8rem;color:#fff;opacity:.92}
.badge{display:inline-block;border-radius:999px;padding:3px 10px;font-size:.75rem;font-weight:700;
  margin:0 6px 10px 0}
.badge.on{background:#DCFCE7;color:#166534}.badge.off{background:#FEF3C7;color:#92400E}
.badge.db{background:#E0E7FF;color:#3730A3}
/* ---------- main ---------- */
.hero{background:linear-gradient(120deg,#7C3AED 0%,#DB2777 55%,#F59E0B 100%);border-radius:20px;
  padding:28px 32px;color:#fff;margin-bottom:18px;box-shadow:0 10px 28px rgba(124,58,237,.28)}
.hero h1{margin:0;font-size:2.3rem;color:#fff;font-weight:800}
.hero p{margin:6px 0 12px 0;font-size:1.08rem;color:#fff;opacity:.95}
.chip{display:inline-block;background:rgba(255,255,255,.22);border-radius:999px;padding:3px 12px;
  margin:2px 6px 2px 0;font-size:.85rem;color:#fff}
.how{border-radius:16px;padding:18px;color:#1F1B3A;height:100%;box-shadow:0 3px 10px rgba(0,0,0,.07)}
.how h4{margin:4px 0;color:#1F1B3A}.how p{margin:0;font-size:.92rem;color:#374151}
.stat{border-radius:16px;padding:14px 18px;color:#fff;box-shadow:0 5px 14px rgba(0,0,0,.14)}
.stat b{font-size:2rem;display:block;line-height:1.1;color:#fff}.stat span{font-size:.9rem;opacity:.95;color:#fff}
.ringbox{display:flex;align-items:center;gap:14px;border-radius:16px;padding:10px 16px;background:#fff;
  box-shadow:0 5px 14px rgba(0,0,0,.10);color:#1F1B3A}
.ring{width:84px;height:84px;border-radius:50%;display:grid;place-items:center;
  background:conic-gradient(var(--c) calc(var(--p)*1%),#E5E7EB 0)}
.ring-in{width:62px;height:62px;border-radius:50%;background:#fff;display:flex;flex-direction:column;
  align-items:center;justify-content:center;line-height:1}
.ring-in b{font-size:1.3rem}.ring-in small{font-size:.65rem;color:#6B7280}
.pcard{border-left:6px solid var(--c);background:var(--bg);border-radius:12px;padding:11px 15px;
  margin-bottom:4px;color:#1F1B3A;box-shadow:0 1px 4px rgba(0,0,0,.06)}
.pcard.sel{outline:3px solid #7C3AED}
.pill{display:inline-block;background:var(--c);color:#fff;border-radius:999px;padding:1px 10px;
  font-size:.74rem;font-weight:700;letter-spacing:.04em;margin-right:6px}
.pcard .q{font-style:italic;color:#374151;margin-top:4px}
.pcard .meta{font-size:.82rem;color:#4B5563;margin-top:4px}
.stTabs [data-baseweb="tab-list"]{gap:8px;border-bottom:none;flex-wrap:wrap}
.stTabs [data-baseweb="tab"]{background:#fff;border:1px solid #E9D5FF;border-radius:999px;
  padding:8px 18px;height:auto}
.stTabs [data-baseweb="tab"] p{font-size:1rem;font-weight:700;color:#4C1D95}
.stTabs [aria-selected="true"]{background:linear-gradient(90deg,#7C3AED,#DB2777);border-color:transparent}
.stTabs [aria-selected="true"] p{color:#fff}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none}
.stTextArea textarea{border-radius:12px;border:2px solid #DDD6FE}
button[data-testid="stBaseButton-primary"]{background:linear-gradient(90deg,#7C3AED,#DB2777);
  border:none;color:#fff;font-weight:700;border-radius:10px}
button[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.08)}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource
def get_store() -> Store:
    return Store()


store = get_store()
esc = html.escape


# --------------------------------------------------------------------------
# State helpers
# --------------------------------------------------------------------------
def init_state() -> None:
    defaults = dict(
        text="", points=[], mode="", notes=[], dismissed=[], selected=None, ver=0,
        token=None, proposals=[], saved_brief=None, saved_questions=None, q_current=None,
        loaded_from_url=False, input_text="", reply_text="", auto_run=False, add_msg=None,
        add_quote="", add_detail="")
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def set_points(points: list[Point]) -> None:
    """Replace the review. New widget keys reset the brief, checklist and questions."""
    st.session_state.points = points
    st.session_state.ver += 1
    st.session_state.saved_brief = None
    st.session_state.saved_questions = None


def find_point(uid: str) -> Point | None:
    return next((p for p in st.session_state.points if p.uid == uid), None)


def refresh() -> None:
    set_points(refresh_missing(st.session_state.points, set(st.session_state.dismissed)))


def on_highlight(uid: str) -> None:
    st.session_state.selected = uid


def on_label(uid: str, key: str) -> None:
    p = find_point(uid)
    if p:
        p.label = st.session_state[key]
        p.note = "Label set by the user"
        if p.label == UNCLEAR and not p.question and p.quotes:
            p.question = f"Please clarify “{p.quotes[0]}”."
        refresh()


def on_remove(uid: str) -> None:
    p = find_point(uid)
    if not p:
        return
    if p.label == MISSING:
        st.session_state.dismissed.append(p.category)
    st.session_state.points = [x for x in st.session_state.points if x.uid != uid]
    refresh()


def on_quick(name: str) -> None:
    st.session_state.input_text = SAMPLES[name]
    st.session_state.auto_run = True


def on_sample() -> None:
    st.session_state.input_text = SAMPLES[st.session_state.sample_choice]


def on_add_point() -> None:
    s = st.session_state
    try:
        p = add_user_point(s.text, s.add_category, s.add_label, s.add_quote, s.add_detail)
        s.points = s.points + [p]
        refresh()
        s.add_msg = ("ok", "Point added.")
        s.add_quote, s.add_detail = "", ""
    except ValueError as err:
        s.add_msg = ("err", str(err))


def load_saved(token: str) -> bool:
    data = store.load(token.strip())
    if not data:
        return False
    st.session_state.update(
        text=data["original"], input_text=data["original"], mode=data["mode"], notes=[],
        dismissed=data["dismissed"], selected=None, token=token.strip(), proposals=[])
    set_points(data["points"])
    st.session_state.saved_brief = data["brief"]
    if data["questions"]:
        st.session_state.saved_questions = pd.DataFrame(data["questions"])
    return True


init_state()

url_id = st.query_params.get("id")
if url_id and not st.session_state.loaded_from_url:
    st.session_state.loaded_from_url = True
    if not load_saved(url_id):
        st.warning("That saved brief was not found. It may have been deleted.")

# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
with st.sidebar:
    st.markdown('<div class="brand"><div class="logo">📝</div><div><b>BriefReady</b><br>'
                "<span>Clear briefs from vague requests</span></div></div>", unsafe_allow_html=True)
    badge_slot = st.container()

    with st.container(border=True):
        st.markdown("##### 🤖 AI settings")
        use_ai = False
        if ai_available():
            st.caption("✅ API key found")
            st.caption(f"Model: `{get_setting('OPENROUTER_MODEL', 'openrouter/auto')}`")
            use_ai = st.toggle("Use AI extraction", value=True,
                               help="Sends the pasted text to OpenRouter and its model provider.")
            if st.button("Test AI connection"):
                with st.spinner("Testing..."):
                    ok, msg = check_ai_connection()
                (st.success if ok else st.error)(msg)
        else:
            st.caption("⚠️ No API key found, so the rule-based mode is used. Add your key to the "
                       "`.env` file. Nothing leaves this app.")

    with st.container(border=True):
        st.markdown("##### ⚡ Quick start")
        st.selectbox("Sample request", list(SAMPLES), key="sample_choice",
                     label_visibility="collapsed")
        st.button("Load sample", on_click=on_sample)

    with st.container(border=True):
        st.markdown("##### 📂 Open saved brief")
        open_id = st.text_input("Private ID", placeholder="Paste your private ID",
                                label_visibility="collapsed")
        if st.button("Open brief") and open_id:
            if load_saved(open_id):
                st.success("Opened.")
            else:
                st.error("No brief with that ID.")

    with st.container(border=True):
        st.markdown("##### 🔒 Privacy")
        st.caption("Saved briefs open only with their long private ID. Remove confidential "
                   "details before pasting. Nothing is sent to the client automatically.")

    ai_badge = '<span class="badge on">🤖 AI on</span>' if use_ai else \
               '<span class="badge off">🧩 Rule-based</span>'
    badge_slot.markdown(ai_badge + f'<span class="badge db">💾 {store.backend.upper()}</span>',
                        unsafe_allow_html=True)
    if store.warning:
        st.warning(store.warning)

# --------------------------------------------------------------------------
# Hero and input
# --------------------------------------------------------------------------
st.markdown(
    '<div class="hero"><h1>📝 BriefReady</h1>'
    "<p>Turn a vague client request into a clear brief, and know exactly what to ask.</p>"
    '<span class="chip">✅ Confirmed</span><span class="chip">❓ Unclear</span>'
    '<span class="chip">🕳️ Missing</span><span class="chip">💬 Client questions</span></div>',
    unsafe_allow_html=True)

st.text_area("✍️ Paste the project request", key="input_text", height=140,
             max_chars=MAX_REQUEST_CHARS, placeholder="Example: Build a modern website quickly.")
run_clicked = st.button("🚀 Analyse request", type="primary")
if run_clicked or st.session_state.pop("auto_run", False):
    try:
        with st.spinner("Reviewing the request..."):
            result = analyze(st.session_state.input_text, use_ai=use_ai)
        st.session_state.update(
            text=st.session_state.input_text.strip(), mode=result.mode, notes=result.notes,
            dismissed=[], selected=None, token=None, proposals=[])
        set_points(result.points)
        st.toast("Analysis ready", icon="✅")
    except ValueError as err:
        st.error(str(err))

points: list[Point] = st.session_state.points
text: str = st.session_state.text

if not points:
    st.subheader("How it works")
    cols = st.columns(4)
    steps = [("#EDE9FE", "1️⃣", "Paste", "Drop in the client's message, exactly as received."),
             ("#FCE7F3", "2️⃣", "Review", "See what is confirmed, unclear or missing, with quotes."),
             ("#FEF3C7", "3️⃣", "Edit", "Fix labels, add points, edit the brief and checklist."),
             ("#DCFCE7", "4️⃣", "Ask", "Copy prioritised questions, then paste the reply back in.")]
    for col, (bg, icon, title, body) in zip(cols, steps):
        col.markdown(f'<div class="how" style="background:{bg}"><h4>{icon} {title}</h4>'
                     f"<p>{body}</p></div>", unsafe_allow_html=True)
    st.write("")
    st.subheader("Or try an example in one click")
    qcols = st.columns(len(SAMPLES))
    for col, name in zip(qcols, SAMPLES):
        col.button(f"▶ {name}", on_click=on_quick, args=(name,), key=f"quick_{name}")
    st.stop()

# --------------------------------------------------------------------------
# Scoreboard
# --------------------------------------------------------------------------
score, verdict = readiness(points)
ring_colour = "#16A34A" if score >= 80 else "#F59E0B" if score >= 50 else "#EF4444"
counts = {lab: sum(1 for p in points if p.label == lab) for lab in (CONFIRMED, UNCLEAR, MISSING)}
k1, k2, k3, k4 = st.columns([1, 1, 1, 1.6])
for col, (lab, grad, icon) in zip(
        (k1, k2, k3),
        ((CONFIRMED, "linear-gradient(135deg,#16A34A,#4ADE80)", "✅"),
         (UNCLEAR, "linear-gradient(135deg,#D97706,#FBBF24)", "❓"),
         (MISSING, "linear-gradient(135deg,#DC2626,#FB7185)", "🕳️"))):
    col.markdown(f'<div class="stat" style="background:{grad}"><b>{counts[lab]}</b>'
                 f"<span>{icon} {lab}</span></div>", unsafe_allow_html=True)
k4.markdown(
    f'<div class="ringbox"><div class="ring" style="--p:{score};--c:{ring_colour}">'
    f'<div class="ring-in"><b>{score}</b><small>/100</small></div></div>'
    f"<div><b>Readiness</b><br>{esc(verdict)}</div></div>", unsafe_allow_html=True)

mode_label = "AI + quote check" if st.session_state.mode == "ai" else "Rule-based analysis"
st.caption(f"Analysed with: **{mode_label}**. This is a draft. Check each point against the original.")
for note in st.session_state.notes:
    st.warning(note)
st.write("")

ver = st.session_state.ver
tab_review, tab_brief, tab_check, tab_questions, tab_reply, tab_save = st.tabs(
    ["🔍 Review", "📄 Brief", "☑️ Checklist", "💬 Questions", "📨 Client reply", "💾 Save"])


def card_html(p: Point) -> str:
    colour, bg = COLORS[p.label]
    sel = " sel" if p.uid == st.session_state.selected else ""
    parts = [f'<div class="pcard{sel}" style="--c:{colour};--bg:{bg}">',
             f'<span class="pill">{p.label.upper()}</span>'
             f"{EMOJI.get(p.category, '•')} <b>{esc(p.category)}</b>: {esc(p.text)}"]
    parts += [f'<div class="q">“{esc(q)}”</div>' for q in p.quotes]
    meta = []
    if p.source == "client reply":
        meta.append("From the client's reply")
    if p.note:
        meta.append(esc(p.note))
    if p.question and p.label != CONFIRMED:
        meta.append("Ask: " + esc(p.question))
    if meta:
        parts.append(f'<div class="meta">{" · ".join(meta)}</div>')
    parts.append("</div>")
    return "".join(parts)


# --------------------------------------------------------------------------
# Tab 1: review beside the original
# --------------------------------------------------------------------------
with tab_review:
    left, right = st.columns(2)
    with left:
        st.subheader("Original request")
        st.caption("✓ confirmed phrase · ? unclear phrase. Press “Show in request” on a point to find it here.")
        st.markdown(highlight_html(text, points, st.session_state.selected),
                    unsafe_allow_html=True)
    with right:
        st.subheader("Review")
        f1, f2 = st.columns(2)
        choice = f1.radio("Show", ["All", CONFIRMED, UNCLEAR, MISSING], horizontal=True)
        cats = ["All categories"] + sorted({p.category for p in points})
        cat = f2.selectbox("Category", cats)
        shown = [p for p in sort_points(points, text)
                 if (choice == "All" or p.label == choice)
                 and (cat == "All categories" or p.category == cat)]
        if not shown:
            st.write("Nothing here.")
        for p in shown:
            st.markdown(card_html(p), unsafe_allow_html=True)
            b1, b2, b3 = st.columns([1.3, 1.1, 1])
            if p.quotes and p.source == "request":
                b1.button("🔦 Show in request", key=f"hl_{p.uid}_{ver}",
                          on_click=on_highlight, args=(p.uid,))
            if p.quotes:
                b2.selectbox("Label", [CONFIRMED, UNCLEAR], key=f"lbl_{p.uid}_{ver}",
                             index=0 if p.label == CONFIRMED else 1,
                             label_visibility="collapsed",
                             on_change=on_label, args=(p.uid, f"lbl_{p.uid}_{ver}"))
            b3.button("🙈 Not needed" if p.label == MISSING else "🗑️ Remove",
                      key=f"rm_{p.uid}_{ver}", on_click=on_remove, args=(p.uid,))
        with st.expander("➕ Add a point the tool missed"):
            st.caption("The quote must be copied exactly from the original request.")
            st.selectbox("Category", [c for c in CATEGORIES if c != "Conflict"], key="add_category")
            st.radio("Label", [CONFIRMED, UNCLEAR], horizontal=True, key="add_label")
            st.text_input("Quote from the request", key="add_quote")
            st.text_input("Short description (optional)", key="add_detail")
            st.button("Add point", on_click=on_add_point)
            if st.session_state.add_msg:
                kind, msg = st.session_state.add_msg
                (st.success if kind == "ok" else st.error)(msg)
                st.session_state.add_msg = None

# --------------------------------------------------------------------------
# Tab 2: editable brief
# --------------------------------------------------------------------------
brief_key = f"brief_{ver}"
if brief_key not in st.session_state:
    st.session_state[brief_key] = st.session_state.saved_brief or build_brief(points)

with tab_brief:
    st.write("Built from **confirmed details only**. Edit it freely.")
    st.text_area("Brief (editable)", key=brief_key, height=480)
    st.caption("Changing a label in the review rebuilds this brief and replaces manual edits.")
    st.download_button("⬇️ Download brief (.md)", st.session_state[brief_key],
                       file_name="project_brief.md", mime="text/markdown")
    with st.expander("Copy-ready version"):
        st.code(st.session_state[brief_key], language="markdown", wrap_lines=True)

# --------------------------------------------------------------------------
# Tab 3: checklist
# --------------------------------------------------------------------------
with tab_check:
    st.write("Deliverables checklist. Unsettled areas say **To be confirmed**.")
    edited_check = st.data_editor(
        build_checklist(points), key=f"chk_{ver}", num_rows="dynamic", hide_index=True,
        width="stretch",
        column_config={
            "Done": st.column_config.CheckboxColumn("Done"),
            "Status": st.column_config.TextColumn("Status", disabled=True),
            "Evidence": st.column_config.TextColumn("Evidence (client's words)"),
        })
    done = int(edited_check["Done"].fillna(False).astype(bool).sum()) if len(edited_check) else 0
    st.progress(done / max(len(edited_check), 1), text=f"{done} of {len(edited_check)} items done")
    st.download_button("⬇️ Download checklist (.csv)", edited_check.to_csv(index=False),
                       file_name="checklist.csv", mime="text/csv")
    with st.expander("Copy-ready checklist"):
        st.code(checklist_text(edited_check), language="markdown", wrap_lines=True)

# --------------------------------------------------------------------------
# Tab 4: questions
# --------------------------------------------------------------------------
with tab_questions:
    st.write("Most important first: what blocks starting work, then deadline and cost, "
             "then finish quality. Tick, edit or delete questions.")
    base = st.session_state.saved_questions
    if base is None:
        base = build_questions(points)
    edited_q = st.data_editor(
        base, key=f"q_{ver}", num_rows="dynamic", hide_index=True, width="stretch",
        column_config={
            "Include": st.column_config.CheckboxColumn("Include"),
            "Priority": st.column_config.TextColumn("Priority", disabled=True),
            "Question": st.column_config.TextColumn("Question", width="large"),
        })
    st.session_state.q_current = edited_q
    st.subheader("Message to copy")
    tone = st.radio("Tone", TONES, horizontal=True)
    message = question_message(edited_q, tone)
    st.code(message, language=None, wrap_lines=True)
    st.download_button("⬇️ Download message (.txt)", message, file_name="client_questions.txt")

# --------------------------------------------------------------------------
# Tab 5: client reply merge
# --------------------------------------------------------------------------
with tab_reply:
    st.write("Paste the client's answer. BriefReady proposes updates; nothing changes until you approve.")
    st.text_area("Client reply", key="reply_text", height=130, max_chars=MAX_REPLY_CHARS)
    if st.button("🔎 Find updates"):
        try:
            st.session_state.proposals = propose_updates(
                points, st.session_state.reply_text, use_ai=use_ai)
            if not st.session_state.proposals:
                st.info("Nothing in the reply matched an open point or added a new confirmed detail.")
        except ValueError as err:
            st.error(str(err))
    proposals = st.session_state.proposals
    approved = []
    for i, prop in enumerate(proposals):
        new_desc = "; ".join(f"{n.text} (“{n.quotes[0]}”)" for n in prop.new_points)
        if st.checkbox(f"{prop.old_text}  →  {new_desc}", value=True, key=f"prop_{i}_{ver}"):
            approved.append(prop)
    if proposals and st.button("✅ Apply approved updates", type="primary"):
        updated = apply_updates(points, approved, set(st.session_state.dismissed))
        set_points(updated)
        st.session_state.proposals = []
        if readiness(updated)[0] >= 80:
            st.balloons()
        st.toast("Brief updated", icon="🎉")
        st.rerun()

# --------------------------------------------------------------------------
# Tab 6: save / delete
# --------------------------------------------------------------------------
with tab_save:
    st.write("Save this brief to the database. You will get a private ID to reopen it.")
    if st.button("💾 Save brief", type="primary"):
        q_rows = []
        if st.session_state.q_current is not None:
            qdf = st.session_state.q_current.fillna({"Include": False, "Priority": "", "Question": ""})
            q_rows = [r for r in qdf.to_dict("records") if str(r["Question"]).strip()]
        try:
            token = store.save(st.session_state.token, text, st.session_state.mode, points,
                               st.session_state[brief_key], q_rows, st.session_state.dismissed)
            st.session_state.token = token
            st.success("Saved.")
        except Exception as exc:
            st.error(f"Could not save ({type(exc).__name__}). Your draft is still on screen; try again.")
    if st.session_state.token:
        st.code(st.session_state.token, language=None)
        st.caption("Reopen with the sidebar, or add ?id=<this ID> to the app address.")
        if st.button("🗑️ Delete this saved brief"):
            store.delete(st.session_state.token)
            st.session_state.token = None
            st.success("Deleted from the database.")