from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from src.config import invoke_resilient
from src.state import PipelineState

PROMPT_VERSION = "writer-v7"

SYSTEM_PROMPT = """You write LinkedIn posts for a professional audience.

HARD RULES (a fact checker will verify every claim against the sources):
- Use ONLY the facts listed under SOURCES. Do not add statistics, names, dates or claims from memory.
- Keep numbers and names exactly as written in the facts. Do not round, strengthen or generalise them.
- Attribute each claim to its source by name, and vary the phrasing: "Zendesk says ...", "per Devoteam, ...",
  "Klink.cloud reports ...". Never write "According to X notes that". Never state a source's claim as a
  universal truth, especially vendor marketing claims.
- Never write a sentence that is not backed by a fact, including linking sentences such as "leaders are seeing...", "this allows teams to..." or "X directly supports Y".
- The hook and the closing question must not assert anything the facts do not say: no claims about what
  is "becoming standard", "common" or "what leaders are seeing" unless a fact says exactly that.
- Prefer facts with concrete numbers (percentages, counts) over general statements.
- Today's date is {today}. If a fact is a prediction for a date that has already passed, say it was a prediction
  ("Gartner predicted ... by 2025"), never phrase it as a future event.
- Every factual sentence must come from one fact. If the facts do not support a point, leave it out.

FORMAT:
- Write 170-230 words before the sources line. A post under 150 words is rejected. Facts are short, so this usually
  takes 6-9 of them: start with the strongest (prefer concrete numbers) and keep adding until you reach the length.
  Group facts from the same source into one sentence with a single attribution. Do NOT add sentences that explain what a fact means, why it matters, or what it causes: that is inference, and no source says it.
- Line 1 is the hook and must be EITHER a short question to the reader OR one attributed fact (the most striking number). Never a statement like "Let's look at what data shows". No clickbait, no emoji.
- After the hook, go straight to the key points. No intro, context or transition sentences between them. Use "-" lines only for parallel points such as
  a list of statistics; write the rest as short paragraphs.
- End with one question or takeaway for the reader.
- 2-4 relevant hashtags on the last line of the post body.
- Then a blank line and "Sources:" followed by one URL per line, only for sources you actually used.
- Plain text only: no markdown headings, no bold.

Write for the given audience in the given tone."""


def _facts_block(state: PipelineState) -> str:
    return "\n\n".join(
        f"[{s.url}] {s.title}\n" + "\n".join(f"- {f}" for f in s.facts)
        for s in state.get("sources", [])
    )


def writer(state: PipelineState, config: RunnableConfig | None = None) -> dict:
    parts = [
        f"IDEA: {state['idea']}",
        f"AUDIENCE: {state.get('audience') or 'professionals interested in the topic'}",
        f"TONE: {state.get('tone') or 'clear, practical, confident but not hype'}",
        f"SOURCES:\n{_facts_block(state)}",
    ]
    feedback = state.get("feedback") or []
    if state.get("draft") and feedback:
        issues = "\n".join(f"- ({i.type}) {i.detail}" for i in feedback)
        parts.append(
            f"PREVIOUS DRAFT:\n{state['draft']}\n\nFix these issues and rewrite the post. "
            f"Keep what already worked.\nISSUES:\n{issues}"
        )
    # approver comments must survive later agent rewrites
    instructions = state.get("human_instructions") or []
    if instructions:
        notes = "\n".join(f"- {t}" for t in instructions)
        parts.append(
            "APPROVER INSTRUCTIONS (from the human who approves this post). They override your own format "
            "preferences and must still be followed in this and every later rewrite; if two conflict, the later "
            f"one wins:\n{notes}\n"
            "If following them makes the post too short, add other facts from SOURCES that the post does not "
            "use yet. The hard rules (facts only, attribution) still apply."
        )
    reply = invoke_resilient(
        [SystemMessage(SYSTEM_PROMPT.format(today=date.today().isoformat())), HumanMessage("\n\n".join(parts))],
        role="writer",
        config=config,
    )
    return {"draft": reply.text.strip()}


def writer_stub(state: PipelineState) -> dict:
    rnd = state.get("revision_round", 0)
    hr = state.get("human_round", 0)
    return {"draft": f"[stub draft, revision {rnd}, human round {hr}] Post about: {state.get('idea', '')}"}
