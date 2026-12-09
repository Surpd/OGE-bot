"""Report finite or sampled diversity of a versioned OGE 13 practice pool."""

import argparse
import json
from collections import Counter

from app.math.inequalities import (
    EXAM_PRACTICE_REFERENCES,
    EXAM_PRACTICE_VERSION,
    PRACTICE_FAMILIES,
    PRACTICE_GENERATOR_VERSION,
    generate,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=300)
    parser.add_argument("--budget", type=int, default=1200)
    parser.add_argument("--exam", action="store_true", help="Audit the confirmed practice pool")
    args = parser.parse_args()
    if not 1 <= args.samples <= args.budget <= 1200:
        parser.error("Expected 1 <= samples <= budget <= 1200")

    version = EXAM_PRACTICE_VERSION if args.exam else PRACTICE_GENERATOR_VERSION
    families = tuple(EXAM_PRACTICE_REFERENCES) if args.exam else PRACTICE_FAMILIES
    output = {}
    for family in families:
        seen: set[str] = set()
        forms: Counter[str] = Counter()
        locations: Counter[int] = Counter()
        comparisons: Counter[str] = Counter()
        layouts: Counter[str] = Counter()
        denominators: Counter[int] = Counter()
        for seed in range(args.budget):
            task = generate(family, seed, version)
            seen.add(task.fingerprint)
            if seed < args.samples:
                snapshot = task.to_snapshot()
                layouts.update([str(snapshot["choice_layout"])])
                denominators.update({
                    boundary.denominator for interval in task.solution_set
                    for boundary in (interval.left, interval.right) if boundary is not None
                })
                forms.update([task.special_cases[0]])
                locations.update([task.correct_option_number])
                formula = (
                    task.option_texts[task.correct_option_number - 1]
                    if (family == "OGE13-Q05")
                    else task.condition
                )
                comparisons.update(op for op in formula.split() if op in ("<", "<=", ">", ">="))
            if seed + 1 >= args.samples and len(seen) >= 200:
                break
        output[family] = {
            "seeds": seed + 1,
            "unique_conditions": len(seen),
            "structures": forms,
            "correct_positions": locations,
            "visible_comparisons": comparisons,
            "choice_layouts": layouts,
            "boundary_denominators": denominators,
        }
    print(
        json.dumps({"generator_version": version, "families": output}, indent=2)
    )


if __name__ == "__main__":
    main()
