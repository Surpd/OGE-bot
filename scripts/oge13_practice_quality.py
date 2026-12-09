"""Report finite or sampled diversity of the extended OGE 13 practice generator."""

import argparse
import json
from collections import Counter

from app.math.inequalities import PRACTICE_FAMILIES, PRACTICE_GENERATOR_VERSION, generate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=300)
    parser.add_argument("--budget", type=int, default=1200)
    args = parser.parse_args()
    if not 1 <= args.samples <= args.budget <= 1200:
        parser.error("Expected 1 <= samples <= budget <= 1200")

    output = {}
    for family in PRACTICE_FAMILIES:
        seen: set[str] = set()
        forms: Counter[str] = Counter()
        locations: Counter[int] = Counter()
        comparisons: Counter[str] = Counter()
        for seed in range(args.budget):
            task = generate(family, seed, PRACTICE_GENERATOR_VERSION)
            seen.add(task.fingerprint)
            if seed < args.samples:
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
        }
    print(
        json.dumps({"generator_version": PRACTICE_GENERATOR_VERSION, "families": output}, indent=2)
    )


if __name__ == "__main__":
    main()
