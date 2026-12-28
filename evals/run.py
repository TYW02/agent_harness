import argparse
import json
import time
from pathlib import Path

import harness

TASKS_PATH = Path("evals/tasks.json")
RESULTS_PATH = Path("evals/results.json")


def evaluate_task(task: dict) -> dict:
    expect = task.get("expect", {})
    max_steps = expect.get("max_steps", 6)

    res = harness.run_agent(
        task["prompt"],
        max_steps=max_steps,
        return_metrics=True,
    )

    answer = res["answer"].lower()
    tools_used = res["tools_used"]
    steps = res["steps"]
    tokens = res["tokens"]

    reasons = []
    passed = True

    # Check required tools
    for tool in expect.get("tools_used", []):
        if tool not in tools_used:
            passed = False
            reasons.append(f"missing tool '{tool}'")

    # Check exact substring
    if "final_contains" in expect:
        if expect["final_contains"].lower() not in answer:
            passed = False
            reasons.append(f"missing '{expect['final_contains']}'")

    # Check any-of substrings
    if "final_contains_any" in expect:
        if not any(s.lower() in answer for s in expect["final_contains_any"]):
            passed = False
            reasons.append(f"missing any of {expect['final_contains_any']}")

    return {
        "id": task["id"],
        "category": task["category"],
        "passed": passed,
        "steps": steps,
        "tokens": tokens,
        "tools_used": tools_used,
        "notes": "ok" if passed else "; ".join(reasons),
        "answer_preview": res["answer"][:120],
    }


def main():
    parser = argparse.ArgumentParser(description="Run the agent harness eval suite")
    parser.add_argument("--category", default=None, help="Run only one category (e.g. happy, permission)")
    parser.add_argument("--delay", type=float, default=0.0, help="Seconds to sleep between tasks")
    args = parser.parse_args()

    tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    if args.category:
        tasks = [t for t in tasks if t["category"] == args.category]

    results = []
    print(f"\nRunning {len(tasks)} eval tasks...\n")
    print(f"{'Task ID':<24} | {'Pass':<4} | {'Steps':<5} | {'Tokens':<6} | Notes")
    print("-" * 75)

    for i, task in enumerate(tasks):
        r = evaluate_task(task)
        results.append(r)
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{r['id']:<24} | {mark:<4} | {r['steps']:<5} | {r['tokens']:<6} | {r['notes']}")
        if args.delay > 0 and i < len(tasks) - 1:
            time.sleep(args.delay)

    passed_count = sum(1 for r in results if r["passed"])
    avg_steps = sum(r["steps"] for r in results) / len(results) if results else 0
    avg_tokens = sum(r["tokens"] for r in results) / len(results) if results else 0

    summary = {
        "total": len(results),
        "passed": passed_count,
        "pass_rate": round(passed_count / len(results), 3) if results else 0,
        "avg_steps": round(avg_steps, 2),
        "avg_tokens": round(avg_tokens, 1),
        "results": results,
    }
    RESULTS_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("-" * 75)
    print(f"Summary: {passed_count}/{len(results)} passed | avg steps {avg_steps:.1f} | avg tokens {avg_tokens:.0f}")
    print(f"Saved full results to {RESULTS_PATH}")


if __name__ == "__main__":
    main()