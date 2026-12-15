import logging
from urllib.parse import urlsplit

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from src.agents.editor import rule_issues
from src.config import invoke_resilient
from src.schemas import JudgeResult
from src.state import PipelineState

PROMPT_VERSION = "judge-v1"

SYSTEM_PROMPT = """You are a strict judge of LinkedIn post quality. Score each criterion from 1 to 5.
Use the full range: 3 is average, 5 is rare, 1 is poor. Give one short reason per score.

Criteria:
- hook: does line 1 make the target reader want to keep reading?
- clarity: easy to follow and scan; one idea per paragraph; no jargon dumps.
- information_density: concrete, specific facts (numbers, names) rather than filler or vague claims.
- actionability: does the reader finish with something to think about or do (a clear takeaway or a
  good closing question)? Judge this within the constraint that the post may only restate sourced facts.
- tone: matches the requested tone and suits the requested audience.

Do NOT judge whether facts are true: another agent checked that. Judge writing only."""


def _body(draft: str) -> str:
    return draft.split("\n\nSources:")[0]


def _key(text: str) -> str:
    """"Psychology Today" should match psychologytoday.com"""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _sources_cited_rate(draft: str, checks: list) -> float:
    """A listed URL counts if a claim cites it or the publisher is named."""
    if "\n\nSources:" not in draft:
        return 0.0
    urls = [ln.strip() for ln in draft.split("\n\nSources:", 1)[1].splitlines() if ln.strip()]
    if not urls:
        return 0.0
    body = _key(_body(draft))
    claimed = {c.source_url for c in checks if c.verdict == "supported"}
    cited = 0
    for u in urls:
        labels = [p for p in (urlsplit(u).hostname or "").split(".") if p and p != "www"]
        if u in claimed or (labels and _key(labels[0]) in body):
            cited += 1
    return cited / len(urls)


def rule_scores(state: PipelineState) -> dict[str, float]:
    draft = state.get("draft", "")
    urls = {s.url for s in state.get("sources", [])}
    checks = state.get("claim_checks", [])
    supported = [c for c in checks if c.verdict == "supported"]
    judged = [c for c in checks if c.verdict in ("supported", "unsupported")]
    return {
        "claim_support_rate": len(supported) / len(judged) if judged else 0.0,
        "citation_coverage": sum(c.source_url in urls for c in supported) / len(supported) if supported else 0.0,
        "sources_cited_rate": _sources_cited_rate(draft, checks),
        "platform_fit": 0.0 if rule_issues(draft, urls) else 1.0,
        "revision_rounds": float(state.get("revision_round", 0)),
    }


def judge_scores(state: PipelineState, config: RunnableConfig | None = None) -> dict[str, float]:
    messages = [
        SystemMessage(SYSTEM_PROMPT),
        HumanMessage(
            f"AUDIENCE: {state.get('audience') or 'professionals interested in the topic'}\n"
            f"TONE: {state.get('tone') or 'clear, practical, confident but not hype'}\n\n"
            f"POST:\n{_body(state['draft'])}"
        ),
    ]
    try:
        # no fallback: a different judge model would skew comparisons
        result = invoke_resilient(messages, role="judge", schema=JudgeResult, temperature=0, config=config,
                                  fallback=False)
    except Exception as err:
        logging.getLogger("pipeline.eval").warning("Judge failed, no quality scores for this post: %s", err)
        return {}
    parts = {name: getattr(result, name) for name in JudgeResult.model_fields}
    scores = {f"quality_{k}": float(v.score) for k, v in parts.items()}
    scores["quality_score"] = sum(v.score for v in parts.values()) / len(parts)
    return scores


def evaluator(state: PipelineState, config: RunnableConfig | None = None) -> dict:
    # keep 'escalated' so the approver can see it
    status = "escalated" if state.get("status") == "escalated" else "done"
    scores = rule_scores(state)
    scores.update(judge_scores(state, config))
    return {"scores": scores, "status": status}


def evaluator_stub(state: PipelineState) -> dict:
    status = "escalated" if state.get("status") == "escalated" else "done"
    return {"scores": {"quality_score": 0.0}, "status": status}
