from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from src.config import invoke_resilient
from src.schemas import EditorVerdict, Issue
from src.state import PipelineState

PROMPT_VERSION = "editor-v3"
MIN_WORDS, MAX_WORDS = 150, 300
MIN_TAGS, MAX_TAGS = 2, 4
MAX_LLM_ISSUES = 3

SYSTEM_PROMPT = """You are the editor of a LinkedIn post. Judge writing quality and LinkedIn fit only.
Another agent already checks facts, so do NOT comment on whether claims are true or sourced.

Review against this rubric:
- hook: line 1 makes a reader want to continue (not a vague opener, not clickbait)
- structure: easy to scan on a phone, short paragraphs, a clear closing question or takeaway
- tone: matches the requested tone and suits the requested audience
- platform_fit: reads like a LinkedIn post, not an article or a list of citations

Rules:
- Approve unless there is a MATERIAL problem a reader would notice. Do not nitpick or restyle.
- At most {max_issues} issues. Each issue: a type (structure, tone, platform_fit, other) and one concrete,
  actionable sentence telling the writer what to change. Never use type "length": length is checked elsewhere.
- Source attributions ("Per Devoteam", "Zendesk says") are required by the fact checker. Never ask the writer to remove
  or hide them; you may ask to merge facts from one source into one sentence or to vary the phrasing.
- Do not ask for new facts, statistics or examples, and do not ask for explanations, context, implications
  or takeaways: the writer may only restate the researcher's sourced facts, so such sentences would be rejected
  by the fact checker. Fix structure, hook, tone and wording only.
- approved is true only if you list no issues."""


def _body(draft: str) -> str:
    return draft.split("\n\nSources:")[0]


def rule_issues(draft: str, allowed_urls: set[str]) -> list[Issue]:
    body = _body(draft)
    issues: list[Issue] = []

    words = len(body.split())
    if words < MIN_WORDS:
        issues.append(Issue(type="length", detail=f"Post body is {words} words; it must be {MIN_WORDS}-{MAX_WORDS}. Add more detail from the existing facts."))
    elif words > MAX_WORDS:
        issues.append(Issue(type="length", detail=f"Post body is {words} words; it must be {MIN_WORDS}-{MAX_WORDS}. Cut it down."))

    tags = [w for w in body.split() if w.startswith("#") and len(w) > 1 and w[1:].isalnum()]
    if not MIN_TAGS <= len(tags) <= MAX_TAGS:
        issues.append(Issue(type="platform_fit", detail=f"Post has {len(tags)} hashtags; use {MIN_TAGS}-{MAX_TAGS}, together on the last line."))

    if "**" in body or any(line.startswith("# ") or line.startswith("## ") for line in body.splitlines()):
        issues.append(Issue(type="structure", detail="Remove markdown headings and bold; LinkedIn shows them as raw symbols."))

    if "\n\nSources:" not in draft:
        issues.append(Issue(type="platform_fit", detail="Add a blank line, then 'Sources:' followed by one URL per line."))
    else:
        listed = [ln.strip() for ln in draft.split("\n\nSources:", 1)[1].splitlines() if ln.strip()]
        for url in listed:
            if not url.startswith("http") or (allowed_urls and url not in allowed_urls):
                issues.append(Issue(type="platform_fit", detail=f"Sources line is not one of the researched URLs: {url}"))
    return issues


def editor(state: PipelineState, config: RunnableConfig | None = None) -> dict:
    draft = state["draft"]
    issues = rule_issues(draft, {s.url for s in state.get("sources", [])})

    messages = [
        SystemMessage(SYSTEM_PROMPT.format(max_issues=MAX_LLM_ISSUES)),
        HumanMessage(
            f"AUDIENCE: {state.get('audience') or 'professionals interested in the topic'}\n"
            f"TONE: {state.get('tone') or 'clear, practical, confident but not hype'}\n\n"
            f"POST:\n{_body(draft)}"
        ),
    ]
    def ask():
        return invoke_resilient(messages, role="editor", schema=EditorVerdict, temperature=0, config=config)

    try:
        try:
            review = ask()
        except Exception as err:
            messages.append(HumanMessage(f"Your last answer was invalid: {err}. Answer again in the required format."))
            review = ask()
        llm_issues = [i for i in review.issues if i.type != "length"][:MAX_LLM_ISSUES]
    except Exception as err:
        llm_issues = [Issue(type="other", detail=f"Editor review failed, treat as rejection: {str(err)[:150]}")]

    issues += llm_issues
    return {"editor_verdict": EditorVerdict(approved=not issues, issues=issues)}


def editor_stub(state: PipelineState) -> dict:
    scenario = state.get("stub_scenario", "pass")
    first_pass = state.get("revision_round", 0) == 0
    reject = scenario == "always_reject" or (scenario == "editor_reject_once" and first_pass)
    if reject:
        verdict = EditorVerdict(approved=False, issues=[Issue(type="tone", detail="Stub: tone is off")])
    else:
        verdict = EditorVerdict(approved=True)
    return {"editor_verdict": verdict}
