import getpass
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command, interrupt

from src.schemas import ApprovalDecision, Issue
from src.state import PipelineState

DEFAULT_DB = Path(os.getenv("CHECKPOINT_DB", "data/checkpoints.sqlite"))

# types stored in checkpoints have to be allow-listed
CHECKPOINT_TYPES = [("src.schemas", name) for name in ("Source", "ClaimCheck", "EditorVerdict", "Issue")]


def default_approver() -> str:
    load_dotenv()
    return os.getenv("APPROVER_NAME") or getpass.getuser()


def human_approval(state: PipelineState) -> dict:
    """Resuming re-runs this node from the top, so no side effects before interrupt()."""
    raw = interrupt({
        "message": "Waiting for human approval",
        "status": state.get("status"),
        "open_issues": [i.detail for i in state.get("feedback", [])] if state.get("status") == "escalated" else [],
    })
    d = ApprovalDecision.model_validate(raw)
    record = {
        "action": d.action,
        "approver": d.approver,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status_before": state.get("status"),
        "draft": state.get("draft", ""),
    }
    if d.action == "edit":
        record["edited_text"] = d.edited_text
    if d.comments:
        record["comments"] = d.comments
    update: dict = {"approval_log": [*state.get("approval_log", []), record]}

    if d.action == "approve":
        update.update(final_text=state.get("draft", ""), status="approved")
    elif d.action == "edit":
        update.update(final_text=d.edited_text, status="approved")
    elif d.action == "reject":
        # human rejections don't count against the agent cap
        update.update(
            feedback=[Issue(type="other", detail=f"Human approver: {d.comments}")],
            human_instructions=[*state.get("human_instructions", []), d.comments],
            revision_round=0,
            human_round=state.get("human_round", 0) + 1,
            status="running",
        )
    else:
        update.update(status="discarded")
    return update


def route_after_approval(state: PipelineState) -> str:
    return {"approved": "publisher", "running": "writer"}.get(state.get("status"), "end")


def open_graph(db_path: Path = DEFAULT_DB, **node_overrides):
    from src.graph import build_graph  # avoids a circular import

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    saver = SqliteSaver(conn, serde=JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_TYPES))
    return build_graph(checkpointer=saver, approval=True, **node_overrides)


STUB_DB = Path(os.getenv("STUB_CHECKPOINT_DB", "data/checkpoints-stub.sqlite"))


def open_stub_graph(db_path: Path = STUB_DB):
    from src.agents.editor import editor_stub
    from src.agents.evaluator import evaluator_stub
    from src.agents.fact_checker import fact_checker_stub
    from src.agents.researcher import researcher_stub
    from src.agents.writer import writer_stub
    return open_graph(db_path, researcher_node=researcher_stub, writer_node=writer_stub,
                      fact_checker_node=fact_checker_stub, editor_node=editor_stub,
                      evaluator_node=evaluator_stub)


def _config(thread_id: str, callbacks=None) -> dict:
    cfg = {"configurable": {"thread_id": thread_id}, "run_name": "pipeline"}
    if callbacks:
        cfg["callbacks"] = callbacks
    return cfg


def start_run(graph, idea: str, audience: str = "", tone: str = "", extra: dict | None = None,
              callbacks=None, on_step=None) -> str:
    thread_id = uuid.uuid4().hex[:8]
    for update in graph.stream({"idea": idea, "audience": audience, "tone": tone, **(extra or {})},
                               _config(thread_id, callbacks), stream_mode="updates"):
        if on_step:
            for node in update:
                if not node.startswith("__"):
                    on_step(node)
    return thread_id


def get_run(graph, thread_id: str) -> dict:
    snap = graph.get_state(_config(thread_id))
    if not snap.values:
        raise KeyError(f"No run with id {thread_id}")
    return {"thread_id": thread_id, "waiting": bool(snap.interrupts), "values": snap.values,
            "pause_info": snap.interrupts[0].value if snap.interrupts else None}


def all_runs(graph) -> list[dict]:
    seen: list[str] = []
    for cp in graph.checkpointer.list(None):
        tid = cp.config["configurable"]["thread_id"]
        if tid not in seen:
            seen.append(tid)
    return [get_run(graph, t) for t in seen]


def pending_runs(graph) -> list[dict]:
    return [r for r in all_runs(graph) if r["waiting"]]


def decide(graph, thread_id: str, action: str, comments: str = "", edited_text: str = "",
           approver: str | None = None, callbacks=None) -> dict:
    decision = ApprovalDecision(action=action, comments=comments, edited_text=edited_text,
                                approver=approver or default_approver())
    if not get_run(graph, thread_id)["waiting"]:
        raise ValueError(f"Run {thread_id} is not waiting for approval")
    graph.invoke(Command(resume=decision.model_dump()), _config(thread_id, callbacks))
    return get_run(graph, thread_id)
