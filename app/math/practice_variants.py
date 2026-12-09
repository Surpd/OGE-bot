"""Opt-in authored variants for checked curriculum practice."""

from collections.abc import Callable, Collection
from functools import partial

from app.math.equations import K3_PRACTICE_VERSION, L4A_EXAM_VERSION
from app.math.formulas import R005, R005_EXAM_VERSION, R010, R010_PRACTICE_VERSION
from app.math.generator import FRACTION_ADDITION_PRACTICE_VERSION, UNIT_SUM_EXAM_VERSION
from app.math.numbers import (
    FRAC_INTERVAL_FAMILY,
    FRAC_INTERVAL_PRACTICE_VERSION,
    ROOT_BOUNDS_EXAM_VERSION,
    ROOT_BOUNDS_FAMILY,
)
from app.math.oge07_graph import N02_EXAM_VERSION, N02_FAMILY
from app.math.oge07_scheduler import build_task7_candidate_batch
from app.math.oge8 import BINOMIAL_SQUARE_PRACTICE_VERSION, R08
from app.math.oge8_scheduler import build_task8_candidate_batch
from app.math.oge9_scheduler import build_task9_candidate_batch
from app.math.oge10_scheduler import build_task10_candidate_batch
from app.math.oge11 import (
    LINE_MATCH_EXAM_VERSION,
    LINE_RELATION_FAMILY,
    LINE_RELATION_PRACTICE_VERSION,
)
from app.math.oge11_scheduler import build_task11_candidate_batch
from app.math.oge12_scheduler import build_task12_candidate_batch
from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.oge15_complete import AREA_REARRANGEMENT_FAMILY, AREA_REARRANGEMENT_PRACTICE_VERSION
from app.math.oge15_complete import EXAM_VARIANT_FAMILIES as TRIANGLE_VARIANT_FAMILIES
from app.math.oge15_complete import EXAM_VARIANTS_VERSION as TRIANGLE_VARIANTS_VERSION
from app.math.oge15_scheduler import build_task15_candidate_batch
from app.math.oge17_models import PRACTICE_GENERATOR_VERSION as OGE17_PRACTICE_VERSION
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.oge18 import OBLIQUE_FAMILY
from app.math.oge18 import PRACTICE_GENERATOR_VERSION as OGE18_PRACTICE_VERSION
from app.math.oge18_scheduler import build_task18_candidate_batch
from app.math.oge19 import PRACTICE_GENERATOR_VERSION as OGE19_PRACTICE_VERSION
from app.math.oge19_scheduler import FAMILY_THEMES, build_task19_candidate_batch
from app.math.probability import COMPLEMENT, COMPLEMENT_PRACTICE_VERSION
from app.math.progressions import A10
from app.math.progressions import EXAM_VARIANT_FAMILIES as PROGRESSION_VARIANT_FAMILIES
from app.math.progressions import EXAM_VARIANTS_VERSION as PROGRESSION_VARIANTS_VERSION
from app.math.progressions import PRACTICE_GENERATOR_VERSION as OGE14_PRACTICE_VERSION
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
                build_task19_candidate_batch, enabled_families=(family,),
                generator_version=OGE19_PRACTICE_VERSION,
            ),
        )
        for family in FAMILY_THEMES
    },
}


_VERIFIED_VARIANTS: dict[str, tuple[str, _Candidates]] = {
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
            build_task7_candidate_batch, family_ids=(N02_FAMILY,), n02_version=N02_EXAM_VERSION,
        ),
    ),
    "OGE09-L4A": (
        L4A_EXAM_VERSION,
        partial(build_task9_candidate_batch, l4a_version=L4A_EXAM_VERSION),
    ),
    COMPLEMENT: (
        COMPLEMENT_PRACTICE_VERSION,
        partial(build_task10_candidate_batch, complement_version=COMPLEMENT_PRACTICE_VERSION),
    ),
    LINE_RELATION_FAMILY: (
        LINE_MATCH_EXAM_VERSION,
        partial(build_task11_candidate_batch, f06_version=LINE_MATCH_EXAM_VERSION),
    ),
    R005: (
        R005_EXAM_VERSION,
        partial(build_task12_candidate_batch, r005_version=R005_EXAM_VERSION),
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
                build_task15_candidate_batch, enabled_families=(family,),
                exam_version=TRIANGLE_VARIANTS_VERSION,
            ),
        )
        for family in TRIANGLE_VARIANT_FAMILIES
    },
}


def verified_versions(families: Collection[str]) -> dict[str, str]:
    return {family: spec[0] for family, spec in _VERIFIED_VARIANTS.items() if family in families}


def authored_versions(families: Collection[str]) -> dict[str, str]:
    return {family: spec[0] for family, spec in _AUTHORED_VARIANTS.items() if family in families}


def authored_snapshot(
    family: str, seed: int, version: str, seen: list[str],
) -> dict[str, object] | None:
    spec = _AUTHORED_VARIANTS.get(family)
    if spec is None or spec[0] != version:
        raise ValueError("Unsupported authored practice version")
    return _versioned_snapshot(family, seed, version, seen, spec[1])


def scoped_snapshot(
    family: str, seed: int, version: str, seen: list[str],
) -> dict[str, object] | None:
    spec = _VERIFIED_VARIANTS.get(family)
    if spec is not None and spec[0] == version:
        return _versioned_snapshot(family, seed, version, seen, spec[1])
    return authored_snapshot(family, seed, version, seen)


def _versioned_snapshot(
    family: str, seed: int, version: str, seen: list[str], build: _Candidates,
) -> dict[str, object] | None:
    state: dict[str, object] = {
        "selected_family_id": family,
        "family_queue": [family],
        "recent_fingerprints": seen,
    }
    if family in FAMILY_THEMES:
        state["recent_proposition_ids"] = [part for key in seen[-10:] for part in key.split(":")]
    for snapshot in build(state, seed):
        if snapshot.get("family_id") == family and snapshot.get("generator_version") == version:
            return snapshot
    return None
