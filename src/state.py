from typing import TypedDict

from src.schemas import ClaimCheck, EditorVerdict, Issue, Source, Status

MAX_REVISION_ROUNDS = 2


class PipelineState(TypedDict, total=False):
    # User input
    idea: str
    audience: str
    tone: str
    # Researcher
    sources: list[Source]
    # Writer
    draft: str
    # Fact checker
    claim_checks: list[ClaimCheck]
    # Editor
    editor_verdict: EditorVerdict
    # Router
    feedback: list[Issue]
    revision_round: int  # starts at 0
    # Evaluator
    scores: dict[str, float]
    # Graph
    status: Status
    # Human approval
    approval_log: list[dict]  # one record per decision: who, when, action, texts, comments
    human_round: int          # human rejections so far; separate from the agent revision cap
    human_instructions: list[str]  # every reject comment; the writer sees them on every rewrite
    final_text: str           # the text to publish (the draft, or the approver's edit)
    post_url: str  # set by the publisher
    # test only: drives the stub agents
    stub_scenario: str
