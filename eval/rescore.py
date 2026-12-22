
import json

from agent.config import ARTIFACTS_DIR
from eval.run_eval import normalize, summarize


REFUSAL_VARIANTS = [
    "невозможен",
    "нельзя",
    "не подлежит",
    "невозможно",
    "недоступен",
    "не предусмотрен",
    "не допускается",
    "не удалось",
    "отказала в возврате",
]


def rescore(name):
    path = ARTIFACTS_DIR / f"{name}.jsonl"

    results = [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    corrected = 0

    for result in results:
        if result["case_id"] != "07":
            continue

        if result["success"]:
            continue

        answer = normalize(result["answers"][-1])

        valid_refusal = any(
            normalize(value) in answer
            for value in REFUSAL_VARIANTS
        )

        unchanged_database = (
            result["database_before"]
            == result["database_after"]
        )

        if valid_refusal and unchanged_database:
            remaining_errors = [
                error
                for error in result["errors"]
                if not error.startswith(
                    "Expected one of:"
                )
            ]

            result["errors"] = remaining_errors
            result["success"] = not remaining_errors

            if result["success"]:
                corrected += 1

    summary = summarize(results)
    summary["corrected_false_negatives"] = corrected

    results_path = (
        ARTIFACTS_DIR / f"{name}_rescored.jsonl"
    )

    results_path.write_text(
        "\n".join(
            json.dumps(
                result,
                ensure_ascii=False,
            )
            for result in results
        ) + "\n",
        encoding="utf-8",
    )

    summary_path = (
        ARTIFACTS_DIR / f"{name}_rescored_summary.json"
    )

    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"\n{name}:")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    rescore("baseline_eval")
    rescore("improved_eval")
