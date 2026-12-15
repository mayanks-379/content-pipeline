from src.schemas import Issue
from src.state import MAX_REVISION_ROUNDS, PipelineState


def _fact_check_issues(state: PipelineState) -> list[Issue]:
    return [
        Issue(type="other", detail=f"Unsupported claim: \"{c.claim}\" ({c.failure_reason}). {c.note}".strip())
        for c in state.get("claim_checks", [])
        if c.verdict == "unsupported"
    ]


def route_after_research(state: PipelineState) -> str:
    return "end" if state.get("status") == "failed" else "writer"


def route_after_fact_check(state: PipelineState) -> str:
    failed = any(c.verdict == "unsupported" for c in state.get("claim_checks", []))
    return "revise" if failed else "editor"


def route_after_editor(state: PipelineState) -> str:
    return "evaluator" if state["editor_verdict"].approved else "revise"


def revise(state: PipelineState) -> dict:
    issues = _fact_check_issues(state)
    verdict = state.get("editor_verdict")
    if verdict and not verdict.approved:
        issues += verdict.issues

    rnd = state.get("revision_round", 0)
    if rnd >= MAX_REVISION_ROUNDS:
        return {"status": "escalated", "feedback": issues}
    return {"revision_round": rnd + 1, "feedback": issues}


def route_after_revise(state: PipelineState) -> str:
    if state.get("status") == "escalated":
        return "evaluator"
    # missing sources need research, anything else just a rewrite
    missing = any(
        c.failure_reason == "missing_source" for c in state.get("claim_checks", [])
    )
    return "researcher" if missing else "writer"
