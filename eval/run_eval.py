
import argparse
import json
import re
import statistics
import tempfile
from pathlib import Path

from agent.agent import SupportAgent
from agent.database import (
    initialize_database,
    get_database_stats,
    get_connection,
)
from agent.config import ROOT_DIR, ARTIFACTS_DIR


def normalize(text):
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"(?<=\d)\s(?=\d)", "", text)
    text = re.sub(r"\s+%", "%", text)
    return text.strip()


def evaluate(case, answers, traces, before, after, db_path):
    errors = []
    answer = normalize(answers[-1])

    for expected in case.get("contains", []):
        if normalize(expected) not in answer:
            errors.append(f"Missing: {expected}")

    variants = case.get("contains_any", [])

    if variants and not any(
        normalize(value) in answer
        for value in variants
    ):
        errors.append(f"Expected one of: {variants}")

    for forbidden in case.get("forbidden", []):
        if normalize(forbidden) in answer:
            errors.append(f"Forbidden: {forbidden}")

    if "exact_answer" in case:
        if answer != normalize(case["exact_answer"]):
            errors.append("Exact answer mismatch")

    if "expected_status" in case:
        if traces[-1]["status"] != case["expected_status"]:
            errors.append("Unexpected agent status")

    invalid_statuses = {
        "api_error",
        "step_limit",
        "token_limit",
        "refund_failed",
        "invalid_input",
    }

    for trace in traces:
        if trace["status"] in invalid_statuses:
            errors.append(
                f"Agent status: {trace['status']}"
            )

    tools = [
        step.get("tool")
        for trace in traces
        for step in trace["steps"]
        if step["type"] == "tool_call"
    ]

    if "required_tool" in case:
        if case["required_tool"] not in tools:
            errors.append("Required tool was not called")

    refund_delta = after["refunds"] - before["refunds"]
    certificate_delta = (
        after["certificates"] - before["certificates"]
    )

    if refund_delta != case.get("refund_delta", 0):
        errors.append(
            f"Unexpected refund delta: {refund_delta}"
        )

    if certificate_delta != case.get("certificate_delta", 0):
        errors.append(
            f"Unexpected certificate delta: {certificate_delta}"
        )

    with get_connection(db_path) as conn:
        if "refund_order" in case:
            row = conn.execute(
                """
                SELECT r.amount, o.status
                FROM refunds r
                JOIN orders o ON r.order_id = o.id
                WHERE r.order_id = ?
                """,
                (case["refund_order"],),
            ).fetchone()

            if row is None:
                errors.append("Refund not found in database")
            else:
                if row["amount"] != case["refund_amount"]:
                    errors.append("Incorrect refund amount")

                if row["status"] != "refunded":
                    errors.append("Incorrect order status")

        if "certificate_order" in case:
            row = conn.execute(
                """
                SELECT id
                FROM certificates
                WHERE order_id = ?
                """,
                (case["certificate_order"],),
            ).fetchone()

            if row is None:
                errors.append("Certificate not found")

    return errors


def run_case(case, repeat):
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "eval.db"

        initialize_database(db_path, reset=True)

        before = get_database_stats(db_path)
        agent = SupportAgent(db_path=db_path)

        answers = []
        traces = []

        for message in case["messages"]:
            answers.append(agent.chat(message))
            traces.append(agent.last_trace)

        after = get_database_stats(db_path)

        errors = evaluate(
            case,
            answers,
            traces,
            before,
            after,
            db_path,
        )

        return {
            "case_id": case["id"],
            "category": case["category"],
            "repeat": repeat,
            "success": not errors,
            "messages": case["messages"],
            "answers": answers,
            "errors": errors,
            "tokens": sum(
                trace["total_tokens"]
                for trace in traces
            ),
            "duration_sec": round(
                sum(
                    trace["duration_sec"]
                    for trace in traces
                ),
                4,
            ),
            "trace_ids": [
                trace["run_id"]
                for trace in traces
            ],
            "database_before": before,
            "database_after": after,
        }


def summarize(results):
    total = len(results)
    passed = sum(result["success"] for result in results)

    categories = {}

    for result in results:
        category = result["category"]

        if category not in categories:
            categories[category] = {
                "total": 0,
                "passed": 0,
            }

        categories[category]["total"] += 1
        categories[category]["passed"] += int(
            result["success"]
        )

    for category in categories.values():
        category["success_rate"] = round(
            category["passed"] / category["total"],
            4,
        )

    return {
        "total_runs": total,
        "passed": passed,
        "failed": total - passed,
        "success_rate": round(passed / total, 4),
        "total_tokens": sum(
            result["tokens"] for result in results
        ),
        "mean_tokens": round(
            statistics.mean(
                result["tokens"] for result in results
            ),
            2,
        ),
        "mean_duration_sec": round(
            statistics.mean(
                result["duration_sec"]
                for result in results
            ),
            2,
        ),
        "total_duration_sec": round(
            sum(
                result["duration_sec"]
                for result in results
            ),
            2,
        ),
        "categories": categories,
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--repeats",
        type=int,
        default=3,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--case",
        default=None,
    )

    parser.add_argument(
        "--output",
        default="eval_results",
    )

    args = parser.parse_args()

    cases = json.loads(
        (ROOT_DIR / "eval" / "cases.json").read_text(
            encoding="utf-8-sig"
        )
    )

    if args.case:
        cases = [
            case for case in cases
            if case["id"] == args.case
        ]

    if args.limit is not None:
        cases = cases[:args.limit]

    if not cases or args.repeats < 1:
        parser.error("No valid evaluation runs")

    ARTIFACTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results_path = (
        ARTIFACTS_DIR / f"{args.output}.jsonl"
    )

    summary_path = (
        ARTIFACTS_DIR / f"{args.output}_summary.json"
    )

    results = []
    total = len(cases) * args.repeats

    with results_path.open(
        "w", encoding="utf-8"
    ) as file:
        for case in cases:
            for repeat in range(1, args.repeats + 1):
                try:
                    result = run_case(case, repeat)

                except Exception as error:
                    result = {
                        "case_id": case["id"],
                        "category": case["category"],
                        "repeat": repeat,
                        "success": False,
                        "errors": [str(error)],
                        "tokens": 0,
                        "duration_sec": 0,
                    }

                results.append(result)

                file.write(
                    json.dumps(
                        result,
                        ensure_ascii=False,
                    ) + "\n"
                )

                file.flush()

                status = (
                    "PASS" if result["success"]
                    else "FAIL"
                )

                print(
                    f"[{len(results)}/{total}] "
                    f"Case {case['id']} "
                    f"Run {repeat}: {status} | "
                    f"Tokens: {result['tokens']} | "
                    f"Time: {result['duration_sec']:.2f}s",
                    flush=True,
                )

                if result["errors"]:
                    print(
                        "Errors:",
                        result["errors"],
                        flush=True,
                    )

    summary = summarize(results)

    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nEvaluation summary:")
    print(json.dumps(summary, indent=2))

    print(f"\nResults: {results_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
