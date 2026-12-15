"""python -m scripts.run_researcher <idea>"""
import sys

from langfuse import get_client
from langfuse.langchain import CallbackHandler

from src.agents.researcher import researcher


def main() -> None:
    idea = " ".join(sys.argv[1:]) or "How AI agents are changing customer support"
    langfuse = get_client()
    config = {"callbacks": [CallbackHandler()], "run_name": "researcher"}

    out = researcher({"idea": idea}, config)
    print(f"IDEA: {idea}\nstatus: {out.get('status', 'ok')}  sources: {len(out['sources'])}\n")
    for s in out["sources"]:
        print(f"- {s.title}\n  {s.url}")
        for f in s.facts:
            print(f"    * {f}")
    langfuse.flush()


if __name__ == "__main__":
    main()
