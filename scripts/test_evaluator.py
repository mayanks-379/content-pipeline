"""python -m scripts.test_evaluator [--offline]  (offline = no judge)"""
import logging
import sys

from scripts.test_editor import GOOD, HYPE, SHORT, SOURCES
from src.agents.evaluator import judge_scores, rule_scores

# GOOD with the Domo and Beam lines removed from the body, but still listed under Sources.
LISTED_NOT_CITED = "\n".join(
    ln for ln in GOOD.split("\n") if "Beam.ai" not in ln and "Domo" not in ln
)

CASES = [
    ("GOOD (cites all 5 listed sources)", GOOD),
    ("LISTED_NOT_CITED (expect sources_cited_rate 0.6)", LISTED_NOT_CITED),
    ("SHORT (expect platform_fit 0, low density)", SHORT),
    ("HYPE (expect low tone and clarity)", HYPE),
]


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="WARNING: %(message)s")
    offline = "--offline" in sys.argv
    for name, draft in CASES:
        state = {"draft": draft, "sources": SOURCES,
                 "audience": "customer support leaders", "tone": "practical, not hype"}
        scores = {k: v for k, v in rule_scores(state).items() if k in ("sources_cited_rate", "platform_fit")}
        if not offline:
            scores.update(judge_scores(state))
        print(f"\n===== {name} =====")
        for k, v in scores.items():
            print(f"  {k:26} {v:.2f}")


if __name__ == "__main__":
    main()
