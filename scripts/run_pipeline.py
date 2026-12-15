"""python -m scripts.run_pipeline <idea> [audience] [tone]"""
import sys

from langfuse import get_client
from langfuse.langchain import CallbackHandler

from src.agents.writer import PROMPT_VERSION
from src.graph import build_graph


def main() -> None:
    args = sys.argv[1:]
    idea = args[0] if args else "How AI agents are changing customer support"
    audience = args[1] if len(args) > 1 else ""
    tone = args[2] if len(args) > 2 else ""

    langfuse = get_client()
    result = build_graph().invoke(
        {"idea": idea, "audience": audience, "tone": tone, "stub_scenario": "pass"},
        config={
            "callbacks": [CallbackHandler()],
            "run_name": "pipeline",
            "metadata": {"langfuse_tags": ["day4", PROMPT_VERSION]},
        },
    )
    langfuse.flush()

    print("RESEARCHER FACTS (what the writer was allowed to use):")
    for src in result.get("sources", []):
        print(f"[{src.url}]")
        for f in src.facts:
            print(f"   - {f}")
    print()

    draft = result.get("draft", "")
    body = draft.split("\n\nSources:")[0]
    checks = result.get("claim_checks", [])
    print(f"status: {result.get('status')}  sources: {len(result.get('sources', []))}  "
          f"words (before Sources): {len(body.split())}  revision rounds: {result.get('revision_round', 0)}\n")
    print(draft)
    print("\nFINAL FACT CHECK:")
    for c in checks:
        print(f"[{c.verdict:13}] {c.failure_reason or '-':14} {c.claim[:90]}")
    print(f"unsupported in final draft: {sum(c.verdict == 'unsupported' for c in checks)}")
    v = result.get("editor_verdict")
    if v:
        print(f"\nEDITOR: approved={v.approved}")
        for i in v.issues:
            print(f"  [{i.type}] {i.detail}")
    if result.get("feedback"):
        print("\nLAST FEEDBACK SENT TO WRITER:")
        for i in result["feedback"]:
            print(f"  [{i.type}] {i.detail[:160]}")


if __name__ == "__main__":
    main()
