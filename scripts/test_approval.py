"""Approval pause/resume tests: python -m scripts.test_approval"""
import tempfile
from pathlib import Path

from src.agents.editor import editor_stub
from src.agents.evaluator import evaluator_stub
from src.agents.fact_checker import fact_checker_stub
from src.agents.researcher import researcher_stub
from src.agents.writer import writer_stub
from src.approval import all_runs, decide, get_run, open_graph, pending_runs, start_run

STUBS = dict(researcher_node=researcher_stub, writer_node=writer_stub, fact_checker_node=fact_checker_stub,
             editor_node=editor_stub, evaluator_node=evaluator_stub)
DB = Path(tempfile.mkdtemp()) / "test_checkpoints.sqlite"
failures = 0


def fresh():
    """New connection, like an app restart."""
    return open_graph(DB, **STUBS)


def check(label: str, ok: bool) -> None:
    global failures
    failures += not ok
    print(f"  [{'OK' if ok else 'FAIL'}] {label}")


def start(scenario: str = "pass") -> str:
    return start_run(fresh(), "AI agents in support", extra={"stub_scenario": scenario})


print("1. approve")
t = start()
r = get_run(fresh(), t)
check("paused and waiting after the evaluator", r["waiting"] and r["values"]["status"] == "done")
r = decide(fresh(), t, "approve", approver="tester")
v = r["values"]
check("status approved, run finished", v["status"] == "approved" and not r["waiting"])
check("final_text is the draft", v["final_text"] == v["draft"])
check("decision recorded with approver and time",
      len(v["approval_log"]) == 1 and v["approval_log"][0]["approver"] == "tester" and v["approval_log"][0]["at"])

print("2. edit and approve")
t = start()
r = decide(fresh(), t, "edit", edited_text="My edited post.", approver="tester")
v = r["values"]
check("final_text is the edited text", v["final_text"] == "My edited post." and v["status"] == "approved")
check("original and edited text both recorded",
      v["approval_log"][0]["draft"] == v["draft"] and v["approval_log"][0]["edited_text"] == "My edited post.")

print("3. reject with comments, then approve")
t = start()
r = decide(fresh(), t, "reject", comments="Make the hook sharper.", approver="tester")
v = r["values"]
check("back in the approval queue with a new draft", r["waiting"] and "human round 1" in v["draft"])
check("comments sent to the writer as feedback", any("Make the hook sharper." in i.detail for i in v["feedback"]))
check("human_round 1, agent rounds reset to 0", v["human_round"] == 1 and v.get("revision_round", 0) == 0)
check("rejected draft kept in the log", "human round 0" in v["approval_log"][0]["draft"])
r = decide(fresh(), t, "approve", approver="tester")
check("then approved, 2 decisions logged", r["values"]["status"] == "approved" and len(r["values"]["approval_log"]) == 2)

print("4. discard")
t = start()
r = decide(fresh(), t, "discard", comments="Off-brand topic.", approver="tester")
check("status discarded, run finished", r["values"]["status"] == "discarded" and not r["waiting"])

print("5. escalated run reaches the approver; a human reject gives the agents 2 fresh rounds")
t = start("always_reject")
r = get_run(fresh(), t)
check("waiting with status escalated", r["waiting"] and r["values"]["status"] == "escalated")
check("open issues shown to the approver", bool(r["pause_info"]["open_issues"]))
r = decide(fresh(), t, "reject", comments="Try a different angle.", approver="tester")
v = r["values"]
check("agents ran 2 fresh rounds, escalated again, back in the queue",
      r["waiting"] and v["status"] == "escalated" and v["revision_round"] == 2 and v["human_round"] == 1)

check("human comments survive the agent rounds that replaced 'feedback'",
      v["human_instructions"] == ["Try a different angle."]
      and not any("Try a different angle." in i.detail for i in v["feedback"]))

print("5b. the real writer's prompt carries approver instructions (prompt captured, no LLM)")
import types
import src.agents.writer as W
from src.schemas import Issue

captured = []
W.invoke_resilient = lambda messages, **kw: captured.append(messages[1].content) or types.SimpleNamespace(text="x")
base = {"idea": "i", "draft": "old draft", "sources": [],
        "feedback": [Issue(type="length", detail="Post body is 144 words; it must be 150-300.")]}
W.writer(base)
W.writer({**base, "human_instructions": ["Open with the McKinsey 14% finding"]})
check("without approver comments the prompt has no approver block (eval runs unchanged)",
      "APPROVER INSTRUCTIONS" not in captured[0])
check("with them, the block and the comment are in the prompt next to the editor's length issue",
      "APPROVER INSTRUCTIONS" in captured[1] and "Open with the McKinsey 14% finding" in captured[1]
      and "144 words" in captured[1])
check("prompt is otherwise identical", captured[1].startswith(captured[0]))

print("6. bad input is refused without changing the run")
t = start()
for label, kwargs in [("reject without comments", dict(action="reject")),
                      ("edit without text", dict(action="edit")),
                      ("unknown action", dict(action="publish"))]:
    try:
        decide(fresh(), t, **kwargs)
        check(f"{label} refused", False)
    except Exception:
        check(f"{label} refused", True)
check("run still waiting after refused decisions", get_run(fresh(), t)["waiting"])
done = [r["thread_id"] for r in all_runs(fresh()) if r["values"]["status"] == "approved"][0]
try:
    decide(fresh(), done, "approve")
    check("deciding on a finished run refused", False)
except ValueError:
    check("deciding on a finished run refused", True)
try:
    get_run(fresh(), "nosuchid")
    check("unknown run id refused", False)
except KeyError:
    check("unknown run id refused", True)

print("7. queue after a restart")
waiting = pending_runs(fresh())
check(f"pending queue has the 2 waiting runs (escalated + test 6), found {len(waiting)}", len(waiting) == 2)

print("\nAll approval tests passed." if failures == 0 else f"\n{failures} approval test(s) FAILED.")
