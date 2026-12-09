"""Opt-in authored variants for checked curriculum practice."""

from collections.abc import Callable, Collection
from functools import partial

from app.math.equations import K3_PRACTICE_VERSION
from app.math.formulas import R010, R010_PRACTICE_VERSION
from app.math.generator import FRACTION_ADDITION_PRACTICE_VERSION
from app.math.numbers import FRAC_INTERVAL_FAMILY, FRAC_INTERVAL_PRACTICE_VERSION
from app.math.oge07_scheduler import build_task7_candidate_batch
from app.math.oge8 import BINOMIAL_SQUARE_PRACTICE_VERSION, R08
from app.math.oge8_scheduler import build_task8_candidate_batch
from app.math.oge9_scheduler import build_task9_candidate_batch
from app.math.oge11 import LINE_RELATION_FAMILY, LINE_RELATION_PRACTICE_VERSION
from app.math.oge11_scheduler import build_task11_candidate_batch
from app.math.oge12_scheduler import build_task12_candidate_batch
from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.oge15_complete import AREA_REARRANGEMENT_FAMILY, AREA_REARRANGEMENT_PRACTICE_VERSION
from app.math.oge15_scheduler import build_task15_candidate_batch
from app.math.oge17_models import PRACTICE_GENERATOR_VERSION as OGE17_PRACTICE_VERSION
from app.math.oge17_scheduler import build_task17_candidate_batch
from app.math.oge18 import OBLIQUE_FAMILY
from app.math.oge18 import PRACTICE_GENERATOR_VERSION as OGE18_PRACTICE_VERSION
from app.math.oge18_scheduler import build_task18_candidate_batch
from app.math.oge19 import PRACTICE_GENERATOR_VERSION as OGE19_PRACTICE_VERSION
from app.math.oge19_scheduler import FAMILY_THEMES, build_task19_candidate_batch
from app.math.progressions import A10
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


def authored_versions(families: Collection[str]) -> dict[str, str]:
    return {family: spec[0] for family, spec in _AUTHORED_VARIANTS.items() if family in families}


def authored_snapshot(
    family: str, seed: int, version: str, seen: list[str],
) -> dict[str, object] | None:
    spec = _AUTHORED_VARIANTS.get(family)
    if spec is None or spec[0] != version:
        raise ValueError("Unsupported authored practice version")
    state: dict[str, object] = {
        "selected_family_id": family,
        "family_queue": [family],
        "recent_fingerprints": seen,
    }
    if family in FAMILY_THEMES:
        state["recent_proposition_ids"] = [part for key in seen[-10:] for part in key.split(":")]
    for snapshot in spec[1](state, seed):
        if snapshot.get("family_id") == family and snapshot.get("generator_version") == version:
            return snapshot
    return None
