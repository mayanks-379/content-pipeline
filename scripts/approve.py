"""Review and approve runs from the command line.

  python -m scripts.approve start "idea" [--audience A] [--tone T]
  python -m scripts.approve list [--all]
  python -m scripts.approve show RUN_ID
  python -m scripts.approve approve RUN_ID
  python -m scripts.approve edit RUN_ID --file edited_post.txt
  python -m scripts.approve reject RUN_ID "comments for the writer"
  python -m scripts.approve discard RUN_ID "reason"

Add --stub to any command to try it without LLM calls."""
import argparse
import sys
from pathlib import Path

from src.approval import (DEFAULT_DB, all_runs, decide, get_run, open_graph, open_stub_graph,
                          pending_runs, start_run)


def graph_for(stub: bool):
    return open_stub_graph() if stub else open_graph(DEFAULT_DB)


def tracing(stub: bool):
    if stub:
        return None
    from langfuse.langchain import CallbackHandler
    return [CallbackHandler()]


def summary_line(r: dict) -> str:
    v = r["values"]
    q = v.get("scores", {}).get("quality_score")
    return (f"{r['thread_id']}  {v.get('status', '?'):10} quality={q if q is not None else '-':<4} "
            f"rejections={v.get('human_round', 0)}  {v.get('idea', '')[:60]}")


def show(r: dict) -> None:
    v = r["values"]
    print(f"Run {r['thread_id']}  status={v.get('status')}  waiting for you={r['waiting']}")
    print(f"Idea: {v.get('idea')}  | audience: {v.get('audience') or '-'} | tone: {v.get('tone') or '-'}")
    if r["pause_info"] and r["pause_info"].get("open_issues"):
        print("\nESCALATED - the agents could not fix these:")
        for issue in r["pause_info"]["open_issues"]:
            print(f"  ! {issue}")
    print("\n----- POST -----\n" + (v.get("final_text") or v.get("draft", "(no draft)")) + "\n----------------")
    print("\nSOURCES AND FACTS:")
    for s in v.get("sources", []):
        print(f"  {s.url}")
        for f in s.facts:
            print(f"     - {f}")
    print("\nCLAIM CHECKS:")
    for c in v.get("claim_checks", []):
        print(f"  [{c.verdict:13}] {c.claim[:100]}")
    if v.get("scores"):
        print("\nSCORES: " + ", ".join(f"{k}={val:.2f}" for k, val in v["scores"].items()))
    for rec in v.get("approval_log", []):
        print(f"\nDECISION {rec['at']} by {rec['approver']}: {rec['action']}"
              + (f" - {rec['comments']}" if rec.get("comments") else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stub", action="store_true", help="stub agents + test database (no LLM)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start"); p.add_argument("idea"); p.add_argument("--audience", default=""); p.add_argument("--tone", default="")
    p = sub.add_parser("list"); p.add_argument("--all", action="store_true")
    for name in ("show", "approve"):
        sub.add_parser(name).add_argument("run_id")
    p = sub.add_parser("edit"); p.add_argument("run_id"); p.add_argument("--file", required=True, type=Path)
    p = sub.add_parser("reject"); p.add_argument("run_id"); p.add_argument("comments")
    p = sub.add_parser("discard"); p.add_argument("run_id"); p.add_argument("reason")
    args = ap.parse_args()

    graph = graph_for(args.stub)
    try:
        if args.cmd == "start":
            print("Running the agents (this takes a minute with real agents)...")
            tid = start_run(graph, args.idea, args.audience, args.tone, callbacks=tracing(args.stub))
            r = get_run(graph, tid)
            print(summary_line(r))
            print(f"\nWaiting for your decision. See it with:  python -m scripts.approve{' --stub' if args.stub else ''} show {tid}"
                  if r["waiting"] else f"\nRun ended without a post (status {r['values'].get('status')}).")
        elif args.cmd == "list":
            runs = all_runs(graph) if args.all else pending_runs(graph)
            print(f"{len(runs)} run(s) {'in total' if args.all else 'waiting for approval'}:")
            for r in runs:
                print("  " + summary_line(r))
        elif args.cmd == "show":
            show(get_run(graph, args.run_id))
        else:
            kwargs = {"approve": {}, "edit": {"edited_text": args.file.read_text(encoding="utf-8") if args.cmd == "edit" else ""},
                      "reject": {"comments": getattr(args, "comments", "")},
                      "discard": {"comments": getattr(args, "reason", "")}}[args.cmd]
            if args.cmd == "reject":
                print("Sending your comments to the writer; the agents are re-running...")
            r = decide(graph, args.run_id, args.cmd, callbacks=tracing(args.stub), **kwargs)
            print(summary_line(r))
            if r["waiting"]:
                print("New draft is waiting for your decision (use 'show').")
    except (KeyError, ValueError) as err:
        sys.exit(f"Error: {err}")


if __name__ == "__main__":
    main()
