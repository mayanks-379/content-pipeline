import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from src.config import invoke_resilient
from src.schemas import ClaimCheck, FactCheckResult
from src.state import PipelineState

PROMPT_VERSION = "fact-checker-v4"

SYSTEM_PROMPT = """You are a strict fact checker for a LinkedIn post.

You get the DRAFT and the SOURCES (facts extracted from web pages). List every FACTUAL claim in the
draft (statistics, named entities doing or saying something, predictions, causal statements) and judge each:

- verdict "supported": a listed fact says the same thing, with the same numbers, names and strength,
  and the draft attributes it to the right source. Set source_url to that fact's URL.
- verdict "unsupported": no listed fact backs it, or the draft changes it (different number, stronger wording
  such as "will" for "may", wrong publisher, a vendor claim stated as universal truth).
  Set failure_reason:
    "wording"        if a listed fact covers the topic but the draft misstates or overstates it,
    "missing_source" ONLY if the claim is a specific fact (a number, a named study, company or event) that no
                     listed fact covers, so new research could plausibly find it.
    "wording"        also for vague, general, linking or framing sentences ("research highlights shifts...",
                     "this allows teams to...") and for causes or implications: they need deleting or rewriting
                     with a listed fact, not more research. Say so in the note.
- verdict "not_checkable": ONLY questions to the reader and hashtag lines. Nothing else.
  Every other sentence must be judged. In particular, explanations ("this allows teams to..."), consequences,
  causes ("X directly supports Y"), and general statements ("leaders are seeing...") are factual claims:
  they are "unsupported" unless a listed fact says the same thing.

For every claim, copy the single closest listed fact into "evidence" EXACTLY, then compare the claim to it
word by word before choosing a verdict. A claim is "unsupported"/"wording" if its verbs or quantifiers are
stronger than the evidence, for example: "proves" for "reports", "eliminates" for "reduces", "will" for
"estimates"/"projected", "all"/"always" for "some", "guarantees" for "can". Same meaning in other words
is fine. In "note", name the exact words that differ, or say "same meaning".

Rules:
- Check the hook and closing line too: they must not assert anything the facts do not say.
- Judge only against the listed facts. Never use your own knowledge to mark a claim supported.
- source_url must be exactly one of the listed URLs, or null.
- note: one short sentence, what is wrong or which fact supports it.
- Ignore the final "Sources:" URL list."""

_NUM = re.compile(r"\d[\d,.]*")
# sources rarely use these, so flag them unless a fact does
ABSOLUTES = ("proves", "proven", "eliminates", "eliminated", "guarantees", "guaranteed",
             "always", "never", "revolutionizes", "revolutionises", "solves", "completely")


def _body(draft: str) -> str:
    return draft.split("\n\nSources:")[0]


def _numbers(text: str) -> set[str]:
    return {n.strip(",.") for n in _NUM.findall(text)}


def number_check(draft: str, facts_text: str) -> list[ClaimCheck]:
    known = _numbers(facts_text)
    return [
        ClaimCheck(
            claim=f"Number '{n}' in the post",
            verdict="unsupported",
            failure_reason="wording",
            note=f"The number {n} does not appear in any researcher fact.",
        )
        for n in sorted(_numbers(_body(draft)) - known)
    ]


def _words(text: str) -> set[str]:
    return set(re.findall("[a-z]+", text.lower()))


def absolutes_check(draft: str, facts_text: str) -> list[ClaimCheck]:
    used = _words(_body(draft)) & set(ABSOLUTES)
    return [
        ClaimCheck(
            claim=f"Absolute wording '{w}' in the post",
            verdict="unsupported",
            failure_reason="wording",
            note=f"'{w}' is stronger than anything in the researcher facts; use hedged wording.",
        )
        for w in sorted(used - _words(facts_text))
    ]


def _facts_block(state: PipelineState) -> str:
    return "\n\n".join(
        f"[{s.url}]\n" + "\n".join(f"- {f}" for f in s.facts) for s in state.get("sources", [])
    )


def fact_checker(state: PipelineState, config: RunnableConfig | None = None) -> dict:
    sources = state.get("sources", [])
    urls = {s.url for s in sources}
    facts_block = _facts_block(state)
    messages = [
        SystemMessage(SYSTEM_PROMPT),
        HumanMessage(f"DRAFT:\n{_body(state['draft'])}\n\nSOURCES:\n{facts_block}"),
    ]
    # deliberately not the writer's model
    def ask():
        return invoke_resilient(messages, role="checker", schema=FactCheckResult, temperature=0, config=config)

    try:
        try:
            result = ask()
        except Exception as err:
            messages.append(HumanMessage(f"Your last answer was invalid: {err}. Answer again in the required format."))
            result = ask()
        checks = list(result.checks)
    except Exception as err:
        return {"claim_checks": [ClaimCheck(
            claim="(fact checker output invalid)", verdict="unsupported",
            failure_reason="wording", note=str(err)[:200])]}

    for c in checks:
        if c.verdict == "supported" and c.source_url not in urls:
            c.verdict, c.failure_reason = "unsupported", "wording"
            c.note = f"Cited source is not one of the researcher's sources. {c.note}".strip()
        if c.verdict == "not_checkable" and not (c.claim.strip().endswith("?") or c.claim.strip().startswith("#")):
            # anything other than a question or hashtag is asserting something
            c.verdict, c.failure_reason = "unsupported", "wording"
            c.note = f"Statement is not a question or hashtag, so a fact must back it. {c.note}".strip()
        if c.verdict == "unsupported" and c.failure_reason is None:
            c.failure_reason = "wording"

    checks += number_check(state["draft"], facts_block)
    checks += absolutes_check(state["draft"], facts_block)
    return {"claim_checks": checks}


def fact_checker_stub(state: PipelineState) -> dict:
    scenario = state.get("stub_scenario", "pass")
    first_pass = state.get("revision_round", 0) == 0
    url = "https://example.com/source-1"

    if scenario == "missing_source_once" and first_pass:
        check = ClaimCheck(claim="Stub claim", verdict="unsupported", failure_reason="missing_source")
    elif scenario == "wording_once" and first_pass:
        check = ClaimCheck(claim="Stub claim", source_url=url, verdict="unsupported", failure_reason="wording")
    else:
        check = ClaimCheck(claim="Stub claim", source_url=url, verdict="supported")
    return {"claim_checks": [check]}
