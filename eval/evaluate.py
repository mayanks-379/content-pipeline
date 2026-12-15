"""Run the test ideas through the pipeline and record scores. Finished ideas are skipped."""
import argparse
import json
import logging
import time
from pathlib import Path

HERE = Path(__file__).parent
CASES_FILE = HERE / "test_cases.json"
RESULTS_DIR = HERE / "results"

SCORE_COLUMNS = ["claim_support_rate", "sources_cited_rate", "platform_fit", "quality_score", "revision_rounds"]


def load_results(path: Path) -> dict[str, dict]:
    """Latest row per idea."""
    rows: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                rows[row["id"]] = row
    return rows


def needs_run(row: dict | None) -> bool:
    """Errored rows and rows without judge scores are run again."""
    if row is None or row.get("error"):
        return True
    return row.get("status") != "failed" and "quality_score" not in row.get("scores", {})


def is_daily_quota(err: Exception) -> bool:
    text = str(err)
    return "RESOURCE_EXHAUSTED" in text and ("PerDay" in text or "per day" in text)


def print_table(cases: list[dict], rows: dict[str, dict]) -> None:
    head = f"{'id':4} {'status':10} " + " ".join(f"{c[:12]:>12}" for c in SCORE_COLUMNS) + "  tricky"
    print("\n" + head + "\n" + "-" * len(head))
    sums: dict[str, list[float]] = {c: [] for c in SCORE_COLUMNS}
    for case in cases:
        row = rows.get(case["id"])
        if not row or row.get("error"):
            print(f"{case['id']:4} {'(not done)':10}")
            continue
        scores = row.get("scores", {})
        cells = []
        for c in SCORE_COLUMNS:
            if c in scores:
                sums[c].append(scores[c])
                cells.append(f"{scores[c]:12.2f}")
            else:
                cells.append(f"{'-':>12}")
        print(f"{case['id']:4} {row['status']:10} " + " ".join(cells) + ("  yes" if case.get("tricky") else ""))
    done = [r for r in rows.values() if not r.get("error")]
    print("-" * len(head))
    print(f"{'avg':15} " + " ".join(f"{(sum(v) / len(v)) if v else float('nan'):12.2f}" for v in sums.values()))
    print(f"\n{len(done)}/{len(cases)} ideas done; "
          f"{sum(r['status'] == 'escalated' for r in done)} escalated, {sum(r['status'] == 'failed' for r in done)} failed.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="baseline", help="name of this run, e.g. baseline or writer-v7")
    ap.add_argument("--limit", type=int, default=None, help="run at most N new ideas this session")
    ap.add_argument("--only", help="run just this idea id (overwrites its row)")
    ap.add_argument("--summary", action="store_true", help="print the table and exit")
    ap.add_argument("--sleep", type=float, default=5.0, help="seconds between ideas (rate limits)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="WARNING: %(message)s")

    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{args.label}.jsonl"
    rows = load_results(path)

    if not args.summary:
        from src.runner import run_idea  # imported late so --summary works without keys

        todo = [c for c in cases if (c["id"] == args.only if args.only else needs_run(rows.get(c["id"])))]
        if args.limit is not None:
            todo = todo[: args.limit]
        print(f"Run '{args.label}': {len(todo)} idea(s) to run, {len(rows)} already recorded.")
        for n, case in enumerate(todo):
            started = time.time()
            print(f"[{n + 1}/{len(todo)}] {case['id']}: {case['idea'][:70]}", flush=True)
            try:
                result, trace_id = run_idea(
                    case["idea"], case["audience"], case["tone"], tags=["eval", args.label, case["id"]]
                )
                row = {
                    "id": case["id"], "status": result.get("status"), "scores": result.get("scores", {}),
                    "draft": result.get("draft", ""), "trace_id": trace_id,
                    # saved so posts can be audited later
                    "sources": [s.model_dump() for s in result.get("sources", [])],
                    "claim_checks": [c.model_dump() for c in result.get("claim_checks", [])],
                    "seconds": round(time.time() - started, 1),
                }
                if "quality_score" not in row["scores"]:
                    row["note"] = "judge scores missing (judge unavailable); re-run this idea later"
            except Exception as err:
                row = {"id": case["id"], "error": str(err)[:400], "seconds": round(time.time() - started, 1)}
                print(f"   ERROR: {row['error'][:200]}")
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            rows[case["id"]] = row
            if row.get("error") and is_daily_quota(Exception(row["error"])):
                print("\nDaily free-tier quota exhausted. Re-run the same command later to resume.")
                break
            if n < len(todo) - 1:
                time.sleep(args.sleep)

    print_table(cases, rows)


if __name__ == "__main__":
    main()
