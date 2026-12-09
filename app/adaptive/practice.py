"""Resolve the same learning scope for Telegram and Mini App."""

from collections.abc import Mapping, Sequence

from app.adaptive.taxonomy import load_taxonomy, skill_for_family
from app.config import get_settings
from app.math.inequalities import (
    EXAM_PRACTICE_REFERENCES,
    EXAM_PRACTICE_VERSION,
    PRACTICE_FAMILIES,
    PRACTICE_LEVELS,
)
from app.math.oge07_graph import N02_FAMILY
from app.math.oge8 import R08
from app.math.practice_variants import authored_versions, verified_versions

# Old Mini App selections and Telegram topic bits still resolve to their categories.
_TOPIC_EXPANSIONS = {
    "oge07_number_line": ("oge07_topic_rationals", "oge07_topic_roots"),
    "oge08_powers_and_roots": ("oge08_topic_powers", "oge08_topic_radicals"),
    "oge10_topic_single_events": (
        "oge10_topic_classical", "oge10_topic_operations", "oge10_topic_frequency",
    ),
    "oge10_topic_event_relations": ("oge10_topic_operations", "oge10_topic_models"),
    "oge10_topic_multi_step": ("oge10_topic_models",),
    "oge11_functions": (
        "oge11_topic_mixed", "oge11_topic_linear", "oge11_topic_parabolas",
        "oge11_topic_hyperbolas",
    ),
    "oge15_triangles": (
        "oge15_topic_angles_and_lines", "oge15_topic_similarity", "oge15_topic_right",
        "oge15_topic_area",
    ),
}
LEGACY_TOPIC_IDS = frozenset(_TOPIC_EXPANSIONS)


def resolve_topic_ids(topic_ids: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        topic for item in topic_ids for topic in _TOPIC_EXPANSIONS.get(item, (item,))
    ))


def practice_catalog(
    available: Mapping[str, int], *, include_authored_13: bool = False,
) -> dict[str, int]:
    result = dict(available)
    if 7 in available.values():
        result[N02_FAMILY] = 7
    if 13 in available.values():
        if include_authored_13 and get_settings().oge13_practice_enabled:
            result.update(dict.fromkeys(PRACTICE_FAMILIES, 13))
        else:
            result["OGE13-Q06"] = 13
    return result


def practice_versions(available: Mapping[str, int]) -> dict[str, str]:
    versions = authored_versions(available) if get_settings().oge_practice_variants_enabled else {}
    versions.pop(R08, None)
    versions.update(verified_versions(available))
    versions.update(dict.fromkeys(
        (family for family in EXAM_PRACTICE_REFERENCES if available.get(family) == 13),
        EXAM_PRACTICE_VERSION,
    ))
    return versions


def select_families(
    available: Mapping[str, int],
    *,
    number: int | None = None,
    topic_ids: Sequence[str] = (),
    skill_ids: Sequence[str] = (),
    family_ids: Sequence[str] = (),
    level: str | None = None,
) -> dict[str, int]:
    registry = load_taxonomy()
    topics = set(resolve_topic_ids(topic_ids))
    skills = set(skill_ids)
    families = set(family_ids)
    if not topics <= {topic.id for topic in registry.topics}:
        raise ValueError("Unknown topic")
    if not skills <= {skill.id for skill in registry.skills}:
        raise ValueError("Unknown skill")
    if not families <= available.keys():
        raise ValueError("Unknown family")
    if level is not None and (
        (number is not None and number != 13)
        or not get_settings().oge13_practice_enabled
        or level not in PRACTICE_LEVELS
    ):
        raise ValueError("Unknown practice level")
    selected = {}
    seen_topics: set[str] = set()
    seen_skills: set[str] = set()
    for family, task in available.items():
        if number is not None and task != number:
            continue
        if level is not None and family not in PRACTICE_LEVELS[level]:
            continue
        skill = skill_for_family(family)
        matches_topic = skill is not None and skill.topic_id in topics
        matches_skill = skill is not None and skill.id in skills
        if (topics or skills or families) and not (
            matches_topic or matches_skill or family in families
        ):
            continue
        if skill is not None:
            seen_topics.add(skill.topic_id)
            seen_skills.add(skill.id)
        selected[family] = task
    if not (topics <= seen_topics and skills <= seen_skills and families <= selected.keys()):
        raise ValueError("Requested practice scope is unavailable")
    return selected
