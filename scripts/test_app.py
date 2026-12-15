"""Headless UI test with stub agents: python -m scripts.test_app"""
import os
import re
import tempfile
from pathlib import Path

# set before importing the app so tests don't touch the real database
os.environ["STUB_CHECKPOINT_DB"] = str(Path(tempfile.mkdtemp()) / "app_test.sqlite")

from streamlit.testing.v1 import AppTest  # noqa: E402

failures = 0


def check(label: str, ok: bool) -> None:
    global failures
    failures += not ok
    print(f"  [{'OK' if ok else 'FAIL'}] {label}")


def button(at, label):
    return next(b for b in at.button if b.label == label)


def no_errors(at, where):
    check(f"no exception ({where})", not at.exception)


at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60)
at.run()
at.toggle(key="stub").set_value(True).run()
no_errors(at, "start page")


def new_run(idea: str) -> str:
    at.radio(key="page").set_value("New post").run()
    at.text_input(key="idea").input(idea)
    button(at, "Generate draft").click().run()
    msg = at.success[0].value if at.success else ""
    found = re.search(r"run ([0-9a-f]{8})", msg)
    check(f"'{idea}' produced a draft", bool(found))
    return found.group(1) if found else ""


def open_in_queue(tid: str):
    at.radio(key="page").set_value("Approval queue").run()
    at.selectbox(key="queue_pick").set_value(tid).run()


print("1. new post -> queue -> approve")
t1 = new_run("Idea one")
open_in_queue(t1)
check("post and claim checks shown", any(ta.key.startswith(f"post_{t1}") for ta in at.text_area))
check("stub run says it is a placeholder", any("placeholder" in w.value for w in at.warning))
check("unmeasured scores show '-', not 0% or fail",
      [m.value for m in at.metric][1:3] == ["-", "-"])
button(at, "Approve").click().run()
check("flash says approved", any("approved" in s.value for s in at.success))
no_errors(at, "approve")

print("2. reject needs comments, then sends the run back to the queue")
t2 = new_run("Idea two")
open_in_queue(t2)
button(at, "Reject and rewrite").click().run()
check("reject with empty comments shows an error", any("comments" in e.value for e in at.error))
open_in_queue(t2)
check("run still waiting after the refused reject", at.selectbox(key="queue_pick").value == t2)
at.text_area(key=f"comments_{t2}").input("Sharper hook please").run()
button(at, "Reject and rewrite").click().run()
check("flash says new draft is back in the queue", any("back in the queue" in s.value for s in at.success))
open_in_queue(t2)
check("new draft shown (human round 1)", any("human round 1" in ta.value for ta in at.text_area if ta.key.startswith(f"post_{t2}")))
no_errors(at, "reject")

print("3. edit and approve")
post_box = next(ta for ta in at.text_area if ta.key.startswith(f"post_{t2}"))
post_box.input("My own edited post.").run()
button(at, "Approve").click().run()
check("flash says approved", any("approved" in s.value for s in at.success))

print("4. discard needs a reason")
t3 = new_run("Idea three")
open_in_queue(t3)
button(at, "Discard run").click().run()
check("discard without a reason shows an error", any("reason" in e.value for e in at.error))
open_in_queue(t3)
at.text_input(key=f"reason_{t3}").input("Off topic").run()
button(at, "Discard run").click().run()
check("flash says discarded", any("discarded" in s.value for s in at.success))

print("5. queue empty, history shows all three with the right outcome")
at.radio(key="page").set_value("Approval queue").run()
check("queue empty", any("Nothing waiting" in i.value for i in at.info))
at.radio(key="page").set_value("History").run()
rows = {r["run"]: r for r in at.dataframe[0].value.to_dict("records")}
check("history statuses: approved, approved, discarded",
      [rows[t]["status"] for t in (t1, t2, t3)] == ["approved", "approved", "discarded"])
at.selectbox(key="history_pick").set_value(t2).run()
check("history shows the edited text as the final post",
      any(ta.value == "My own edited post." for ta in at.text_area))
check("edited approval recorded as 'edit'", "**edit** by" in " ".join(m.value for m in at.markdown))
check("history is read-only (no action buttons)", not any(b.label == "Approve" for b in at.button))
no_errors(at, "history")

print("\nAll app tests passed." if failures == 0 else f"\n{failures} app test(s) FAILED.")
