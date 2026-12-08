"""Measure planner accuracy.   python evaluate.py offline     python evaluate.py ai
A question counts as correct when dataset, tool and measurement all match."""
import csv
import json
import sys
import time
from pathlib import Path

import agent
import llm
import loader

BASE = Path(__file__).parent


def main(mode):
    llm.load_env()
    if mode == "ai" and not llm.provider():
        sys.exit("No AI provider configured. Add a free key to .env first.")
    data = {}
    for file in sorted((BASE / "tests" / "fixtures").glob("*.csv")):
        data.update(loader.load(file.name, file.read_bytes()))
    questions = json.loads((BASE / "eval" / "questions.json").read_text(encoding="utf-8"))
    rows, correct, unreachable = [], 0, 0
    for number, item in enumerate(questions, 1):
        got, note = {}, ""
        try:
            plan = agent.make_plan(item["question"], data, mode=mode)[0]
            got = plan[0]
        except agent.ToolError as error:
            note = str(error)[:150]
            unreachable += any(w in note for w in ("returned error", "Could not reach", "is missing"))
        ok = (got.get("dataset") == item["dataset"] and got.get("tool") == item["tool"]
              and (not item["metric"] or got.get("args", {}).get("metric") == item["metric"]))
        correct += ok
        rows.append([number, item["question"], "correct" if ok else "wrong", got.get("dataset", ""),
                     got.get("tool", ""), got.get("args", {}).get("metric", ""), note])
        if mode == "ai":
            print(number, "ok" if ok else "X", flush=True)
            if llm.provider() != "ollama":
                time.sleep(8)              # stay inside free-tier limits
    out = BASE / "eval" / f"results_{mode}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["no", "question", "result", "dataset", "tool", "metric", "message"])
        writer.writerows(rows)
    print(f"{mode}: {correct}/{len(rows)} correct ({correct / len(rows):.0%}). Details: {out}")
    if unreachable:
        print(f"WARNING: {unreachable} question(s) failed because the service did not answer. Do not report this score.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("offline", "ai") else "offline")
