"""Streamlit UI. Run with: streamlit run app.py"""

import streamlit as st

from src.approval import (all_runs, decide, default_approver, get_run, open_graph, open_stub_graph,
                          start_run)

st.set_page_config(page_title="Content pipeline", page_icon="📝", layout="wide")

# gradient background with white cards
st.html("""<style>
[data-testid="stAppViewContainer"] {
    background: linear-gradient(135deg, #e0ecff 0%, #efe4ff 45%, #ffe4f0 75%, #fff1dd 100%);
    background-attachment: fixed;
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0a66c2 0%, #5b3fc4 60%, #9b2f8f 100%); }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] p, [data-testid="stSidebar"] label,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color: #ffffff; }
[data-testid="stSidebar"] input { color: #1f2430; background: #ffffff; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { opacity: 1; }
[data-testid="stMain"] h1 {
    width: fit-content;
    background: linear-gradient(90deg, #0a66c2, #7b3fd1, #d6336c);
    -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent;
}
[data-testid="stForm"], [data-testid="stMetric"] {
    background: #ffffff; border-radius: 14px; box-shadow: 0 6px 22px rgba(60, 50, 140, 0.12);
}
[data-testid="stTabs"] [role="tabpanel"] { background: rgba(255, 255, 255, 0.85); border-radius: 12px; padding: 0.75rem; }
[data-testid="stExpander"] { background: #ffffff; border-radius: 12px; }
</style>""")

STATUS = {  # status -> (label, badge colour)
    "done": ("Ready for review", "blue"),
    "escalated": ("Escalated: needs your attention", "orange"),
    "approved": ("Approved", "green"),
    "discarded": ("Discarded", "gray"),
    "failed": ("Failed: too few sources", "red"),
    "running": ("Running", "violet"),
}
STEPS = {
    "researcher": "🔎 Research finished",
    "writer": "✍️ Draft written",
    "fact_checker": "🧾 Facts checked",
    "editor": "🧐 Editor reviewed",
    "revise": "🔁 Sending back for a rewrite",
    "evaluator": "📊 Scored",
}
CLAIM_ICON = {"supported": "✅", "unsupported": "❌", "not_checkable": "➖"}
PAGES = {"New post": "✨ New post", "Approval queue": "📥 Approval queue", "History": "🗂️ History"}


def status_label(status: str) -> str:
    return STATUS.get(status, (status, "gray"))[0]


def esc(text: str) -> str:
    """Escape markdown so "$" and friends show literally."""
    for ch in ("\\", "`", "*", "_", "$", "[", "]", "<", ">", "~", "#"):
        text = text.replace(ch, "\\" + ch)
    return text


@st.cache_resource
def get_graph(stub: bool):
    return open_stub_graph() if stub else open_graph()


def tracing(stub: bool):
    if stub:
        return None
    from langfuse.langchain import CallbackHandler
    return [CallbackHandler()]


def open_in_queue(tid: str) -> None:
    st.session_state["page"] = "Approval queue"
    st.session_state["queue_pick"] = tid


st.sidebar.title("📝 Content pipeline")
st.sidebar.caption("Fact-checked LinkedIn posts. You approve each one, then post it yourself.")
page = st.sidebar.radio("Page", list(PAGES), format_func=PAGES.get, key="page", label_visibility="collapsed")
st.sidebar.divider()
stub = st.sidebar.toggle("Stub mode (no LLM calls)", key="stub",
                         help="Stub agents and a separate test database: free, for trying the buttons.")
if stub:
    st.sidebar.warning("Stub mode is on: posts are placeholders.")
approver = st.sidebar.text_input("Approver name", value=default_approver(), key="approver")
graph = get_graph(stub)
waiting_count = st.sidebar.empty()  # filled at the end so it includes this run's decision


def render_post(v: dict, tid: str, actions: bool) -> str:
    text = v.get("final_text") or v.get("draft", "")
    if actions:
        edit_tab, preview_tab = st.tabs(["✏️ Edit", "👀 Preview"])
        with edit_tab:
            # new key per rejection, otherwise the box keeps the old draft
            text = st.text_area("Post (you can edit it before approving)", value=text, height=440,
                                key=f"post_{tid}_{v.get('human_round', 0)}")
    elif v.get("status") == "approved":
        copy_tab, preview_tab = st.tabs(["📋 Copy", "👀 Preview"])
        with copy_tab:
            st.caption("Hover over the post and click the copy icon in its top right corner, then paste it into LinkedIn.")
            st.code(text, language=None, wrap_lines=True, height=440)
    else:
        preview_tab, text_tab = st.tabs(["👀 Preview", "📄 Plain text"])
        with text_tab:
            st.text_area("Post", value=text, height=440, disabled=True, key=f"view_{tid}")
    with preview_tab:
        with st.container(border=True):
            st.markdown("**You** · now")
            st.markdown("  \n".join(esc(line) for line in text.splitlines()) or "_(empty)_")
    body = text.split("\n\nSources:")[0]
    st.caption(f"{len(body.split())} words before Sources (target 150-300)")
    return text


def render_evidence(v: dict) -> None:
    checks, sources = v.get("claim_checks", []), v.get("sources", [])
    log, scores = v.get("approval_log", []), v.get("scores", {})
    bad = sum(c.verdict == "unsupported" for c in checks)
    claims_tab, sources_tab, scores_tab, log_tab = st.tabs(
        [f"Claims ({bad} flagged)" if bad else "Claims", f"Sources ({len(sources)})", "Scores",
         f"Decisions ({len(log)})"])
    with claims_tab, st.container(height=440):
        for c in checks:
            st.markdown(f"{CLAIM_ICON[c.verdict]} {esc(c.claim)}")
            if c.verdict == "unsupported" and c.note:
                st.caption(esc(c.note))
        if not checks:
            st.caption("No claim checks.")
    with sources_tab, st.container(height=440):
        for s in sources:
            st.markdown(f"**{esc(s.title)}**  \n{s.url}")
            for f in s.facts:
                st.markdown(f"- {esc(f)}")
    with scores_tab, st.container(height=440):
        for name, value in scores.items():
            st.markdown(f"{name.replace('_', ' ').capitalize()}: **{value:.2f}**")
        if not scores:
            st.caption("No scores.")
    with log_tab, st.container(height=440):
        for rec in log:
            st.markdown(f"**{rec['action']}** by {esc(rec['approver'])} at {rec['at']}"
                        + (f"  \n> {esc(rec['comments'])}" if rec.get("comments") else ""))
        if not log:
            st.caption("No decisions yet.")


def render_run(r: dict, actions: bool) -> None:
    v, tid = r["values"], r["thread_id"]
    status = v.get("status", "?")
    label, colour = STATUS.get(status, (status, "gray"))
    st.subheader(esc(v.get("idea", "")))
    st.badge(label, color=colour)
    st.caption(f"Run {tid} · audience: {esc(v.get('audience') or '-')} · tone: {esc(v.get('tone') or '-')} · "
               f"human rejections: {v.get('human_round', 0)}")
    if r["pause_info"] and r["pause_info"].get("open_issues"):
        st.warning("**The agents could not fix these:**\n\n"
                   + "\n".join(f"- {esc(i)}" for i in r["pause_info"]["open_issues"]))
    if stub:
        st.warning("Stub mode: this is a placeholder, not a real post. Turn off 'Stub mode' in the "
                   "sidebar and use 'New post' to generate real content.")

    scores = v.get("scores", {})
    if scores:
        # show "-" for unmeasured scores, not 0 or "fail"
        def shown(key, fmt):
            return fmt(scores[key]) if key in scores else "-"
        cols = st.columns(4)
        cols[0].metric("Quality (judge, 1-5)", shown("quality_score", lambda x: f"{x:.1f}"), border=True)
        cols[1].metric("Claims supported", shown("claim_support_rate", lambda x: f"{x:.0%}"), border=True)
        cols[2].metric("LinkedIn rules", shown("platform_fit", lambda x: "pass" if x == 1.0 else "fail"),
                       border=True)
        cols[3].metric("Agent rewrites", shown("revision_rounds", lambda x: f"{x:.0f}"), border=True)

    left, right = st.columns([3, 2], gap="large")
    with left:
        edited = render_post(v, tid, actions)
    with right:
        render_evidence(v)

    if actions:
        render_actions(v, tid, edited)


def render_actions(v: dict, tid: str, edited: str) -> None:
    # don't disable these: typed text only registers on blur, so the first click gets lost
    st.subheader("Your decision")
    a, b, c = st.columns(3, gap="large")
    with a, st.container(border=True):
        st.markdown("**✅ Approve**")
        st.caption("If you edited the post, your version is the one saved. Copy it from History.")
        if st.button("Approve", type="primary", key=f"approve_{tid}", width="stretch"):
            if edited.strip() != (v.get("draft") or "").strip():
                act(tid, "edit", edited_text=edited)
            else:
                act(tid, "approve")
    with b, st.container(border=True):
        st.markdown("**🔁 Ask for a rewrite**")
        comments = st.text_area("Comments for the writer", key=f"comments_{tid}", height=100,
                                placeholder="e.g. Open with the strongest number")
        if st.button("Reject and rewrite", key=f"reject_{tid}", width="stretch"):
            if comments.strip():
                act(tid, "reject", comments=comments)
            else:
                st.error("Write comments for the writer first.")
    with c, st.container(border=True):
        st.markdown("**🗑️ Discard**")
        reason = st.text_input("Reason", key=f"reason_{tid}", placeholder="Ends the run with no post")
        if st.button("Discard run", key=f"discard_{tid}", width="stretch"):
            if reason.strip():
                act(tid, "discard", comments=reason)
            else:
                st.error("Give a reason for discarding.")


def act(tid: str, action: str, **kwargs) -> None:
    label = "The agents are rewriting the post (about a minute)..." if action == "reject" else "Saving..."
    with st.spinner(label):
        try:
            r = decide(graph, tid, action, approver=approver, callbacks=tracing(stub), **kwargs)
        except Exception as err:
            st.error(str(err))
            return
    st.session_state["flash"] = (f"Run {tid}: new draft is back in the queue." if r["waiting"]
                                 else f"Run {tid}: {r['values'].get('status')}."
                                 + (" Copy it from History." if r["values"].get("status") == "approved" else ""))
    st.rerun()


if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

if page == "New post":
    st.title("New post")
    st.caption("Give one idea. The agents research it, write it, check the facts, and bring it to you for approval.")
    with st.form("new_post"):
        idea = st.text_input("Idea", key="idea", placeholder="How AI agents are changing customer support")
        col1, col2 = st.columns(2)
        audience = col1.text_input("Audience (optional)", key="audience", placeholder="customer support leaders")
        tone = col2.text_input("Tone (optional)", key="tone", placeholder="practical, not hype")
        go = st.form_submit_button("Generate draft", type="primary")
    if go:
        st.session_state.pop("last_tid", None)
        if not idea.strip():
            st.error("Enter an idea first.")
        else:
            with st.status("The agents are working (about a minute)...", expanded=True) as box:
                try:
                    tid = start_run(graph, idea.strip(), audience.strip(), tone.strip(), callbacks=tracing(stub),
                                    on_step=lambda node: box.write(STEPS.get(node, node)))
                except Exception as err:
                    box.update(label="The run failed", state="error")
                    st.error(f"The run failed: {err}")
                    st.stop()
                box.update(label="Finished", state="complete", expanded=False)
            r = get_run(graph, tid)
            if r["waiting"]:
                st.success(f"Draft ready (run {tid}).")
                st.session_state["last_tid"] = tid
            else:
                st.warning(f"Run {tid} ended without a draft: {status_label(r['values'].get('status'))}.")
    if "last_tid" in st.session_state:
        st.button("Review it now →", type="primary", on_click=open_in_queue, args=(st.session_state["last_tid"],))

elif page == "Approval queue":
    st.title("Approval queue")
    waiting = [r for r in all_runs(graph) if r["waiting"]]
    if not waiting:
        st.info("Nothing waiting for approval. Start one on 'New post'.")
    else:
        labels = {r["thread_id"]: f"{r['values'].get('idea', '')[:70]} · "
                                  f"{status_label(r['values'].get('status'))} · {r['thread_id']}" for r in waiting}
        tid = st.selectbox(f"{len(waiting)} run(s) waiting", list(labels), format_func=labels.get, key="queue_pick")
        st.divider()
        render_run(get_run(graph, tid), actions=True)

else:
    st.title("History")
    runs = all_runs(graph)
    if not runs:
        st.info("No runs yet.")
    else:
        st.dataframe(
            [{"run": r["thread_id"], "status": r["values"].get("status"), "idea": r["values"].get("idea"),
              "quality": r["values"].get("scores", {}).get("quality_score"),
              "rejections": r["values"].get("human_round", 0), "waiting": r["waiting"]} for r in runs],
            hide_index=True, width="stretch",
            column_config={"run": "Run", "status": "Status", "idea": st.column_config.TextColumn("Idea", width="large"),
                           "quality": st.column_config.NumberColumn("Quality", format="%.1f"),
                           "rejections": "Rejections", "waiting": "Waiting"})
        labels = {r["thread_id"]: f"{r['values'].get('idea', '')[:70]} · {r['thread_id']}" for r in runs}
        tid = st.selectbox("Open a run", list(labels), format_func=labels.get, key="history_pick")
        st.divider()
        render_run(get_run(graph, tid), actions=False)

count = sum(r["waiting"] for r in all_runs(graph))
waiting_count.caption(f"📥 {count} run(s) waiting for your approval")
