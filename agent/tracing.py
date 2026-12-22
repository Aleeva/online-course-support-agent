
import json
import time
from datetime import datetime, timezone
from uuid import uuid4

from agent.config import ARTIFACTS_DIR


class Trace:
    def __init__(self):
        self.run_id = uuid4().hex
        self.started_at = datetime.now(
            timezone.utc
        ).isoformat()
        self.start_time = time.perf_counter()
        self.steps = []
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0

    def add_step(self, step_type, **details):
        self.steps.append({
            "step": len(self.steps) + 1,
            "type": step_type,
            "elapsed_sec": round(
                time.perf_counter() - self.start_time,
                4,
            ),
            **details,
        })

    def add_usage(self, usage):
        if usage is None:
            self.add_step("usage_missing")
            return

        self.prompt_tokens += usage.prompt_tokens or 0
        self.completion_tokens += usage.completion_tokens or 0
        self.total_tokens += usage.total_tokens or 0

    def finish(self, status="completed", save=True):
        result = {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "status": status,
            "duration_sec": round(
                time.perf_counter() - self.start_time,
                4,
            ),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "steps": self.steps,
        }

        if save:
            ARTIFACTS_DIR.mkdir(
                parents=True,
                exist_ok=True,
            )

            path = ARTIFACTS_DIR / "traces.jsonl"

            with path.open("a", encoding="utf-8") as file:
                file.write(
                    json.dumps(
                        result,
                        ensure_ascii=False,
                    ) + "\n"
                )

        return result
