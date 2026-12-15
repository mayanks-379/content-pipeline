"""Check routing with stub agents: python -m scripts.run_stub_graph"""
from src.agents.editor import editor_stub
from src.agents.evaluator import evaluator_stub
from src.agents.fact_checker import fact_checker_stub
from src.agents.researcher import researcher_stub
from src.agents.writer import writer_stub
from src.graph import build_graph

# scenario -> (expected path, expected status, expected revision rounds)
SCENARIOS = {
    "pass": ("researcher > writer > fact_checker > editor > evaluator", "done", 0),
    "wording_once": (
        "researcher > writer > fact_checker > revise > writer > fact_checker > editor > evaluator",
        "done",
        1,
    ),
    "missing_source_once": (
        "researcher > writer > fact_checker > revise > researcher > writer > fact_checker > editor > evaluator",
        "done",
        1,
    ),
    "editor_reject_once": (
        "researcher > writer > fact_checker > editor > revise > writer > fact_checker > editor > evaluator",
        "done",
        1,
    ),
    "always_reject": (
        "researcher > writer > fact_checker > editor > revise > writer > fact_checker > editor"
        " > revise > writer > fact_checker > editor > revise > evaluator",
        "escalated",
        2,
    ),
}


def main() -> None:
    graph = build_graph(researcher_node=researcher_stub, writer_node=writer_stub, fact_checker_node=fact_checker_stub, editor_node=editor_stub, evaluator_node=evaluator_stub)
    ok = True
    for name, (want_path, want_status, want_rounds) in SCENARIOS.items():
        path, final = [], {}
        for update in graph.stream(
            {"idea": "AI agents in support", "stub_scenario": name}, stream_mode="updates"
        ):
            for node, out in update.items():
                path.append(node)
                final.update(out)
        got = " > ".join(path)
        good = (
            got == want_path
            and final.get("status") == want_status
            and final.get("revision_round", 0) == want_rounds
        )
        ok &= good
        print(f"[{'OK' if good else 'FAIL'}] {name}: status={final.get('status')} "
              f"rounds={final.get('revision_round', 0)}")
        print(f"       {got}")
    print("\nAll scenarios passed." if ok else "\nSome scenarios FAILED.")


if __name__ == "__main__":
    main()
