"""Versioned curriculum variants and their snapshot builders."""

from collections.abc import Callable, Collection
from functools import partial

from app.math import oge17_candidates
from app.math.equations import ENABLED_FAMILIES as EQUATION_FAMILIES
from app.math.equations import (
    EQUATION_CANDIDATE_VERSION,
    EQUATION_EXAM_VERSION,
    EQUATION_VARIATION_VERSION,
    K3_PRACTICE_VERSION,
    L4A_EXAM_VERSION,
    generate_equation,
)
from app.math.formulas import (
    R002,
    R002_EXAM_VERSION,
    R004,
    R004_EXAM_VERSION,
    R005,
    R005_BANK_VERSION,
    R005_EXAM_VERSION,
    R005_QUADRILATERAL_VERSION,
    R010,
    R010_PRACTICE_VERSION,
    R014,
    R014_EXAM_VERSION,
)
from app.math.generator import (
    ARITHMETIC_EXAM_CONTENT_VERSION,
    ARITHMETIC_VARIATION_FAMILIES,
    ARITHMETIC_VARIATION_VERSION,
    FRACTION_ADDITION_PRACTICE_VERSION,
    UNIT_SUM_EXAM_VERSION,
)
from app.math.numbers import (
    FRAC_INTERVAL_EXAM_VERSION,
    FRAC_INTERVAL_FAMILY,
    FRAC_INTERVAL_PRACTICE_VERSION,
    ROOT_BOUNDS_EXAM_VERSION,
    ROOT_BOUNDS_FAMILY,
)
from app.math.oge07_graph import (
    FONT_GENERATOR_VERSION as NUMBER_LINE_VERSION,
)
from app.math.oge07_graph import (
    N01_FAMILY,
    N01_PRACTICE_VERSION,
    N02_EXAM_VERSION,
    N02_FAMILY,
    N03_EXAM_VERSION,
    N03_FAMILY,
    N05_EXAM_VERSION,
    N05_FAMILY,
)
from app.math.oge07_scheduler import build_task7_candidate_batch
from app.math.oge8 import (
    BINOMIAL_SQUARE_EXAM_VERSION,
    BINOMIAL_SQUARE_PRACTICE_VERSION,
    EVEN_POWER_EXAM_VERSION,
    LITERAL_POWERS_EXAM_VERSION,
    LITERAL_ROOT_EXAM_VERSION,
    NESTED_POWER_EXAM_VERSION,
    PERFECT_SQUARE_EXAM_VERSION,
    POWER_SUBSTITUTION_EXAM_VERSION,
    R02,
    R04,
    R07,
    R08,
    R09,
    R10,
    R11,
    R12,
    R13,
    RADICAL_DISTRIBUTION_EXAM_VERSION,
    ROOT_SQUARE_QUOTIENT_EXAM_VERSION,
)
from app.math.oge8_scheduler import build_task8_candidate_batch
from app.math.oge9_scheduler import build_task9_candidate_batch
from app.math.oge10_scheduler import build_task10_candidate_batch
from app.math.oge11 import (
    LINE_MATCH_EXAM_VERSION,
    LINE_RELATION_FAMILY,
    LINE_RELATION_PRACTICE_VERSION,
    ROOT_MATCH_EXAM_VERSION,
    ROOT_MATCH_FAMILY,
)
from app.math.oge11_scheduler import build_task11_candidate_batch
from app.math.oge12_scheduler import build_task12_candidate_batch
from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.oge15_complete import AREA_REARRANGEMENT_FAMILY, AREA_REARRANGEMENT_PRACTICE_VERSION
from app.math.oge15_complete import EXAM_BANK_FAMILIES as TRIANGLE_BANK_FAMILIES
from app.math.oge15_complete import EXAM_BANK_VERSION as TRIANGLE_BANK_VERSION
from app.math.oge15_complete import EXAM_VARIANT_FAMILIES as TRIANGLE_VARIANT_FAMILIES
from app.math.oge15_complete import EXAM_VARIANTS_VERSION as TRIANGLE_VARIANTS_VERSION
from app.math.oge15_scheduler import build_task15_candidate_batch
from app.math.oge16_circles import EXAM_VARIATION_FAMILIES as CIRCLE_FAMILIES
from app.math.oge16_circles import EXAM_VARIATION_VERSION as CIRCLE_VERSION
from app.math.oge16_circles import METRIC_VARIATION_FAMILIES as CIRCLE_METRIC_FAMILIES
from app.math.oge16_circles import METRIC_VARIATION_VERSION as CIRCLE_METRIC_VERSION
from app.math.oge16_scheduler import build_task16_candidate_batch
from app.math.oge17_exam import VARIED_FAMILIES as QUAD_FAMILIES
from app.math.oge17_models import EXAM_VARIATION_VERSION as QUAD_VERSION
from app.math.oge17_models import PRACTICE_GENERATOR_VERSION as OGE17_PRACTICE_VERSION
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.oge18 import (
    GRID_EXAM_FAMILIES,
    GRID_EXAM_VERSION,
    GRID_REVIEW_FAMILIES,
    GRID_REVIEW_VERSION,
    OBLIQUE_FAMILY,
)
from app.math.oge18 import PRACTICE_GENERATOR_VERSION as OGE18_PRACTICE_VERSION
from app.math.oge18_scheduler import build_task18_candidate_batch, finite_grid_reuse_history
from app.math.oge19 import EXAM_VARIATION_VERSION as STATEMENT_VERSION
from app.math.oge19 import PRACTICE_GENERATOR_VERSION as OGE19_PRACTICE_VERSION
from app.math.oge19 import PREVIOUS_EXAM_VARIATION_VERSION as PREVIOUS_STATEMENT_VERSION
from app.math.oge19_scheduler import FAMILY_THEMES, build_task19_candidate_batch
from app.math.probability import (
    COMPLEMENT,
    COMPLEMENT_PRACTICE_VERSION,
    CONTEXT_VERSION,
    DRAW_CATEGORY,
    EMPIRICAL,
    INDEPENDENT_TRIAL_FINGERPRINT_PREFIX,
    INDEPENDENT_TRIAL_VARIANT_COUNT,
    INDEPENDENT_TRIALS,
    INDEPENDENT_TRIALS_VERSION,
)
from app.math.progressions import A04, A10, A11
from app.math.progressions import EXAM_BANK_VERSION as PROGRESSION_BANK_VERSION
from app.math.progressions import EXAM_VARIANT_FAMILIES as PROGRESSION_VARIANT_FAMILIES
from app.math.progressions import EXAM_VARIANTS_VERSION as PROGRESSION_VARIANTS_VERSION
from app.math.progressions import PRACTICE_GENERATOR_VERSION as OGE14_PRACTICE_VERSION
from app.math.registry import (
    FRACTION_SUBTRACTION_FAMILY,
    MIXED_NOTATION_FAMILY,
    PARENTHESIZED_FRACTIONS_FAMILY,
)
from app.math.scheduler import build_candidate_batch

_Candidates = Callable[[dict[str, object], int], list[dict[str, object]]]
_AUTHORED_VARIANTS: dict[str, tuple[str, _Candidates]] = {
    "OGE06-F001-ADD": (
        FRACTION_ADDITION_PRACTICE_VERSION,
        partial(build_candidate_batch, fraction_add_version=FRACTION_ADDITION_PRACTICE_VERSION),
    ),
    FRAC_INTERVAL_FAMILY: (
        FRAC_INTERVAL_PRACTICE_VERSION,
        partial(build_task7_candidate_batch, c04_version=FRAC_INTERVAL_PRACTICE_VERSION),
    ),
    R08: (
        BINOMIAL_SQUARE_PRACTICE_VERSION,
        partial(build_task8_candidate_batch, r08_version=BINOMIAL_SQUARE_PRACTICE_VERSION),
    ),
    "OGE09-K3": (
        K3_PRACTICE_VERSION,
        partial(build_task9_candidate_batch, k3_version=K3_PRACTICE_VERSION),
    ),
    LINE_RELATION_FAMILY: (
        LINE_RELATION_PRACTICE_VERSION,
        partial(build_task11_candidate_batch, f06_version=LINE_RELATION_PRACTICE_VERSION),
    ),
    R010: (
        R010_PRACTICE_VERSION,
        partial(build_task12_candidate_batch, r010_version=R010_PRACTICE_VERSION),
    ),
    A10: (
        OGE14_PRACTICE_VERSION,
        partial(build_task14_candidate_batch, generator_version=OGE14_PRACTICE_VERSION),
    ),
    AREA_REARRANGEMENT_FAMILY: (
        AREA_REARRANGEMENT_PRACTICE_VERSION,
        partial(build_task15_candidate_batch, f20_version=AREA_REARRANGEMENT_PRACTICE_VERSION),
    ),
    "OGE17-T05": (
        OGE17_PRACTICE_VERSION,
        partial(build_task17_candidate_batch, generator_version=OGE17_PRACTICE_VERSION),
    ),
    OBLIQUE_FAMILY: (
        OGE18_PRACTICE_VERSION,
        partial(build_task18_candidate_batch, generator_version=OGE18_PRACTICE_VERSION),
    ),
    **{
        family: (
            OGE19_PRACTICE_VERSION,
            partial(
                build_task19_candidate_batch,
                enabled_families=(family,),
                generator_version=OGE19_PRACTICE_VERSION,
            ),
        )
        for family in FAMILY_THEMES
    },
}


def _common_factor(state: dict[str, object], seed: int) -> list[dict[str, object]]:
    recent = state.get("recent_fingerprints", [])
    for offset in range(32):
        p = generate_equation("OGE09-K1", (seed + offset) % 2**63, EQUATION_CANDIDATE_VERSION)
        if isinstance(recent, list) and p.fingerprint not in recent:
            return [p.to_snapshot()]
    return []


_VERIFIED_VARIANTS: dict[str, tuple[str, _Candidates]] = {
    "OGE09-K1": (EQUATION_CANDIDATE_VERSION, _common_factor),
    **{
        family: (
            oge17_candidates.VERSION,
            partial(
                build_task17_candidate_batch,
                enabled_families=(family,),
                generator_version=oge17_candidates.VERSION,
            ),
        )
        for family in ("OGE17-P04", "OGE17-R05", "OGE17-R06", "OGE17-T03", "OGE17-T09", "OGE17-T10")
    },
    **{
        family: (
            ARITHMETIC_EXAM_CONTENT_VERSION,
            partial(
                build_candidate_batch,
                exam_content=True,
                family_ids=(family,),
            ),
        )
        for family in (
            FRACTION_SUBTRACTION_FAMILY,
            MIXED_NOTATION_FAMILY,
            PARENTHESIZED_FRACTIONS_FAMILY,
        )
    },
    "OGE06-F003-UNIT-SUM": (
        UNIT_SUM_EXAM_VERSION,
        partial(build_candidate_batch, unit_sum_version=UNIT_SUM_EXAM_VERSION),
    ),
    ROOT_BOUNDS_FAMILY: (
        ROOT_BOUNDS_EXAM_VERSION,
        partial(build_task7_candidate_batch, c02_version=ROOT_BOUNDS_EXAM_VERSION),
    ),
    N02_FAMILY: (
        N02_EXAM_VERSION,
        partial(
            build_task7_candidate_batch,
            family_ids=(N02_FAMILY,),
            n02_version=N02_EXAM_VERSION,
        ),
    ),
    N03_FAMILY: (
        N03_EXAM_VERSION,
        partial(
            build_task7_candidate_batch, family_ids=(N03_FAMILY,), n03_version=N03_EXAM_VERSION
        ),
    ),
    N05_FAMILY: (
        N05_EXAM_VERSION,
        partial(
            build_task7_candidate_batch, family_ids=(N05_FAMILY,), n05_version=N05_EXAM_VERSION
        ),
    ),
    R04: (
        EVEN_POWER_EXAM_VERSION,
        partial(build_task8_candidate_batch, r04_version=EVEN_POWER_EXAM_VERSION),
    ),
    R07: (
        RADICAL_DISTRIBUTION_EXAM_VERSION,
        partial(
            build_task8_candidate_batch,
            family_ids=(R07,),
            r07_version=RADICAL_DISTRIBUTION_EXAM_VERSION,
        ),
    ),
    R08: (
        BINOMIAL_SQUARE_EXAM_VERSION,
        partial(build_task8_candidate_batch, r08_version=BINOMIAL_SQUARE_EXAM_VERSION),
    ),
    R09: (
        ROOT_SQUARE_QUOTIENT_EXAM_VERSION,
        partial(build_task8_candidate_batch, r09_version=ROOT_SQUARE_QUOTIENT_EXAM_VERSION),
    ),
    R10: (
        LITERAL_POWERS_EXAM_VERSION,
        partial(
            build_task8_candidate_batch, family_ids=(R10,), r10_version=LITERAL_POWERS_EXAM_VERSION
        ),
    ),
    R11: (
        POWER_SUBSTITUTION_EXAM_VERSION,
        partial(
            build_task8_candidate_batch,
            family_ids=(R11,),
            r11_version=POWER_SUBSTITUTION_EXAM_VERSION,
        ),
    ),
    R12: (
        PERFECT_SQUARE_EXAM_VERSION,
        partial(
            build_task8_candidate_batch, family_ids=(R12,), r12_version=PERFECT_SQUARE_EXAM_VERSION
        ),
    ),
    R13: (
        LITERAL_ROOT_EXAM_VERSION,
        partial(build_task8_candidate_batch, r13_version=LITERAL_ROOT_EXAM_VERSION),
    ),
    **dict.fromkeys(
        ("OGE09-L1", "OGE09-K2"),
        (
            EQUATION_EXAM_VERSION,
            partial(build_task9_candidate_batch, bank_version=EQUATION_EXAM_VERSION),
        ),
    ),
    "OGE09-L4A": (
        L4A_EXAM_VERSION,
        partial(build_task9_candidate_batch, l4a_version=L4A_EXAM_VERSION),
    ),
    INDEPENDENT_TRIALS: (
        INDEPENDENT_TRIALS_VERSION,
        partial(build_task10_candidate_batch, enabled_families=(INDEPENDENT_TRIALS,)),
    ),
    COMPLEMENT: (
        COMPLEMENT_PRACTICE_VERSION,
        partial(build_task10_candidate_batch, complement_version=COMPLEMENT_PRACTICE_VERSION),
    ),
    LINE_RELATION_FAMILY: (
        LINE_MATCH_EXAM_VERSION,
        partial(build_task11_candidate_batch, f06_version=LINE_MATCH_EXAM_VERSION),
    ),
    ROOT_MATCH_FAMILY: (
        ROOT_MATCH_EXAM_VERSION,
        partial(build_task11_candidate_batch, enabled_families=(ROOT_MATCH_FAMILY,)),
    ),
    R002: (
        R002_EXAM_VERSION,
        partial(build_task12_candidate_batch, r002_version=R002_EXAM_VERSION),
    ),
    R004: (
        R004_EXAM_VERSION,
        partial(build_task12_candidate_batch, r004_version=R004_EXAM_VERSION),
    ),
    R005: (
        R005_BANK_VERSION,
        partial(build_task12_candidate_batch, r005_version=R005_BANK_VERSION),
    ),
    R014: (
        R014_EXAM_VERSION,
        partial(build_task12_candidate_batch, r014_version=R014_EXAM_VERSION),
    ),
    **dict.fromkeys(
        PROGRESSION_VARIANT_FAMILIES,
        (
            PROGRESSION_VARIANTS_VERSION,
            partial(build_task14_candidate_batch, generator_version=PROGRESSION_VARIANTS_VERSION),
        ),
    ),
    **{
        family: (
            TRIANGLE_VARIANTS_VERSION,
            partial(
                build_task15_candidate_batch,
                enabled_families=(family,),
                exam_version=TRIANGLE_VARIANTS_VERSION,
            ),
        )
        for family in TRIANGLE_VARIANT_FAMILIES
    },
    **{
        family: (
            PROGRESSION_BANK_VERSION,
            partial(
                build_task14_candidate_batch,
                family_ids=(family,),
                generator_version=PROGRESSION_BANK_VERSION,
            ),
        )
        for family in (A04, A11)
    },
    **{
        family: (
            TRIANGLE_BANK_VERSION,
            partial(
                build_task15_candidate_batch,
                enabled_families=(family,),
                bank_version=TRIANGLE_BANK_VERSION,
            ),
        )
        for family in TRIANGLE_BANK_FAMILIES
    },
}

_FINAL_VARIANTS: dict[str, tuple[str, _Candidates]] = {
    **{
        family: (version, partial(builder, enabled_families=(family,), generator_version=version))
        for families, version, builder in (
            (CIRCLE_FAMILIES, CIRCLE_VERSION, build_task16_candidate_batch),
            (CIRCLE_METRIC_FAMILIES, CIRCLE_METRIC_VERSION, build_task16_candidate_batch),
            (QUAD_FAMILIES, QUAD_VERSION, build_task17_candidate_batch),
            (GRID_EXAM_FAMILIES, GRID_EXAM_VERSION, build_task18_candidate_batch),
            (GRID_REVIEW_FAMILIES, GRID_REVIEW_VERSION, build_task18_candidate_batch),
        )
        for family in families
    },
    **{
        family: (
            STATEMENT_VERSION,
            partial(
                build_task19_candidate_batch, enabled_families=(family,),
                generator_version=STATEMENT_VERSION,
            ),
        )
        for family in FAMILY_THEMES
    },
    R005: (
        R005_QUADRILATERAL_VERSION,
        partial(build_task12_candidate_batch, r005_version=R005_QUADRILATERAL_VERSION),
    ),
    N01_FAMILY: (
        N01_PRACTICE_VERSION,
        partial(
            build_task7_candidate_batch,
            family_ids=(N01_FAMILY,),
            n01_version=N01_PRACTICE_VERSION,
        ),
    ),
    **{
        family: (
            ARITHMETIC_VARIATION_VERSION,
            partial(
                build_candidate_batch,
                exam_content=True,
                variation=True,
                family_ids=(family,),
            ),
        )
        for family in ARITHMETIC_VARIATION_FAMILIES
    },
    FRAC_INTERVAL_FAMILY: (
        FRAC_INTERVAL_EXAM_VERSION,
        partial(build_task7_candidate_batch, c04_version=FRAC_INTERVAL_EXAM_VERSION),
    ),
    R02: (
        NESTED_POWER_EXAM_VERSION,
        partial(build_task8_candidate_batch, r02_version=NESTED_POWER_EXAM_VERSION),
    ),
    **dict.fromkeys(
        EQUATION_FAMILIES,
        (
            EQUATION_VARIATION_VERSION,
            partial(
                build_task9_candidate_batch,
                variation_version=EQUATION_VARIATION_VERSION,
            ),
        ),
    ),
    **{
        family: (
            CONTEXT_VERSION,
            partial(
                build_task10_candidate_batch,
                enabled_families=(family,),
                context_version=CONTEXT_VERSION,
            ),
        )
        for family in (DRAW_CATEGORY, COMPLEMENT, EMPIRICAL)
    },
    N02_FAMILY: (
        NUMBER_LINE_VERSION,
        partial(
            build_task7_candidate_batch, family_ids=(N02_FAMILY,), n02_version=NUMBER_LINE_VERSION,
        ),
    ),
    N03_FAMILY: (
        NUMBER_LINE_VERSION,
        partial(
            build_task7_candidate_batch, family_ids=(N03_FAMILY,), n03_version=NUMBER_LINE_VERSION,
        ),
    ),
    N05_FAMILY: (
        NUMBER_LINE_VERSION,
        partial(
            build_task7_candidate_batch, family_ids=(N05_FAMILY,), n05_version=NUMBER_LINE_VERSION,
        ),
    ),
}

_OLDER_VERIFIED_VARIANTS: dict[tuple[str, str], _Candidates] = {
    **{
        (family, version): build
        for family, (version, build) in _VERIFIED_VARIANTS.items()
        if family in _FINAL_VARIANTS
    },
    **{
        (family, PREVIOUS_STATEMENT_VERSION): partial(
            build_task19_candidate_batch, enabled_families=(family,),
            generator_version=PREVIOUS_STATEMENT_VERSION,
        )
        for family in FAMILY_THEMES
    },
    **{
        (family, GRID_EXAM_VERSION): partial(
            build_task18_candidate_batch, generator_version=GRID_EXAM_VERSION,
        )
        for family in set(GRID_EXAM_FAMILIES) & set(GRID_REVIEW_FAMILIES)
    },
    (R005, R005_EXAM_VERSION): partial(
        build_task12_candidate_batch, r005_version=R005_EXAM_VERSION
    ),
}


_VERIFIED_VARIANTS.update(_FINAL_VARIANTS)


def finite_trial_reuse_history(
    family: str, seen: list[str], version: str | None = None,
) -> list[str] | None:
    """On a complete cycle, release just the oldest independent-trials condition."""
    if version == oge17_candidates.VERSION and family in oge17_candidates.ANGLES:
        from app.math.oge17_generator import fingerprint

        pool = {fingerprint(family, p) for p in oge17_candidates.domain(family)}
        ordered = dict.fromkeys(fp for fp in seen if fp in pool)
        if len(ordered) != len(pool):
            return None
        oldest = next(iter(ordered))
        return [fp for fp in seen if fp != oldest]
    if family != INDEPENDENT_TRIALS:
        return finite_grid_reuse_history(family, seen, version)
    used = list(
        dict.fromkeys(fp for fp in seen if fp.startswith(INDEPENDENT_TRIAL_FINGERPRINT_PREFIX))
    )
    if len(used) != INDEPENDENT_TRIAL_VARIANT_COUNT:
        return None
    return used[1:]


def verified_versions(families: Collection[str]) -> dict[str, str]:
    return {family: spec[0] for family, spec in _VERIFIED_VARIANTS.items() if family in families}


def authored_versions(families: Collection[str]) -> dict[str, str]:
    return {family: spec[0] for family, spec in _AUTHORED_VARIANTS.items() if family in families}


def authored_snapshot(
    family: str,
    seed: int,
    version: str,
    seen: list[str],
) -> dict[str, object] | None:
    spec = _AUTHORED_VARIANTS.get(family)
    if spec is None or spec[0] != version:
        raise ValueError("Unsupported authored practice version")
    return _versioned_snapshot(family, seed, version, seen, spec[1])


def scoped_snapshot(
    family: str,
    seed: int,
    version: str,
    seen: list[str],
    *, projection_source: str | None = None,
) -> dict[str, object] | None:
    spec = _VERIFIED_VARIANTS.get(family)
    if spec is not None and spec[0] == version:
        return _versioned_snapshot(family, seed, version, seen, spec[1], projection_source)
    older = _OLDER_VERIFIED_VARIANTS.get((family, version))
    if older is not None:
        return _versioned_snapshot(family, seed, version, seen, older)
    return authored_snapshot(family, seed, version, seen)


def _versioned_snapshot(
    family: str,
    seed: int,
    version: str,
    seen: list[str],
    build: _Candidates,
    projection_source: str | None = None,
) -> dict[str, object] | None:
    state: dict[str, object] = {
        "selected_family_id": family,
        "family_queue": [family],
        "recent_fingerprints": seen,
    }
    if projection_source and family == "OGE17-T03":
        state["projection_source"] = projection_source
    if family in FAMILY_THEMES:
        state["recent_proposition_ids"] = [part for key in seen[-10:] for part in key.split(":")]
    for snapshot in build(state, seed):
        if snapshot.get("family_id") == family and snapshot.get("generator_version") == version:
            return snapshot
    return None
