"""Exercise every point of the closed №17 domains, including the final PNG."""

import json
from collections import Counter
from typing import Any

from app.math.oge17_candidates import SOURCES, VERSION, domain
from app.math.oge17_generator import from_snapshot, generate


def check(family: str) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    fingerprints: set[str] = set()
    prompts: set[str] = set()
    answers: set[str] = set()
    for seed, params in enumerate(domain(family)):
        problem = generate(family, seed, VERSION)
        data = problem.to_snapshot()
        source = data["sources"][0]["task_id"]
        if counts[source] == 0:
            replay = from_snapshot(data, expected_problem_id=data["problem_id"])
            if replay != problem:
                raise ValueError(f"{family}/{seed}: snapshot changed")
        if data["exact_model"]["parameters"] != params:
            raise ValueError(f"{family}/{seed}: wrong parameters")
        if problem.fingerprint in fingerprints or data["condition"] in prompts:
            raise ValueError(f"{family}/{seed}: duplicate")
        counts[source] += 1
        fingerprints.add(problem.fingerprint)
        prompts.add(data["condition"])
        answers.add(data["correct_answer"])
    if set(counts) != set(SOURCES[family]):
        raise ValueError(f"{family}: missing source")
    return {
        "family": family, "unique_conditions": len(prompts), "unique_answers": len(answers),
        "by_source": dict(sorted(counts.items())),
    }


if __name__ == "__main__":
    print(json.dumps({"version": VERSION, "public": False,
                      "checks": [check(f) for f in SOURCES]}, indent=2))
