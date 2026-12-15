from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Source(BaseModel):
    url: str
    title: str
    facts: list[str] = Field(default_factory=list)


class SourceFacts(BaseModel):
    """Facts the LLM extracted from one search result."""
    url: str
    relevance: int = Field(
        ge=1,
        le=5,
        description="How directly this page addresses the idea: 1 = unrelated or only shares a keyword, 5 = directly about it.",
    )
    facts: list[str] = Field(
        default_factory=list,
        description="Self-contained factual statements taken from that page only.",
    )


class ResearchExtraction(BaseModel):
    sources: list[SourceFacts]


Verdict = Literal["supported", "unsupported", "not_checkable"]


class ClaimCheck(BaseModel):
    claim: str
    source_url: str | None = None
    verdict: Verdict
    # tells the router whether to go back to the researcher or the writer
    failure_reason: Literal["missing_source", "wording"] | None = None
    evidence: str = Field(
        default="",
        description="The listed fact that backs this claim, copied exactly. Empty if no fact backs it.",
    )
    note: str = Field(default="", description="One short sentence: what is wrong, or which fact supports it.")


class FactCheckResult(BaseModel):
    checks: list[ClaimCheck]


IssueType = Literal["structure", "length", "tone", "platform_fit", "other"]


class Issue(BaseModel):
    type: IssueType
    detail: str


class EditorVerdict(BaseModel):
    approved: bool
    issues: list[Issue] = Field(default_factory=list)


class JudgeScore(BaseModel):
    score: int = Field(ge=1, le=5)
    reason: str = Field(description="One short sentence justifying the score.")


class JudgeResult(BaseModel):
    """LLM-as-judge rubric scores, 1 (poor) to 5 (excellent)."""
    hook: JudgeScore
    clarity: JudgeScore
    information_density: JudgeScore
    actionability: JudgeScore
    tone: JudgeScore


class ApprovalDecision(BaseModel):
    action: Literal["approve", "edit", "reject", "discard"]
    approver: str = ""
    edited_text: str = ""  # required for "edit": published exactly as written
    comments: str = ""     # required for "reject" (sent to the writer); the reason for "discard"

    @model_validator(mode="after")
    def _check_required(self):
        if self.action == "edit" and not self.edited_text.strip():
            raise ValueError("'edit' needs the edited post text")
        if self.action == "reject" and not self.comments.strip():
            raise ValueError("'reject' needs comments for the writer")
        return self


# done/escalated = waiting for approval, failed = not enough sources
Status = Literal["running", "done", "escalated", "failed", "approved", "discarded"]
