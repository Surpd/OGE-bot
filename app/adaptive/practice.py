"""Resolve the same learning scope for Telegram and Mini App."""

from collections.abc import Mapping, Sequence

from app.adaptive.content_types import TYPES_BY_ID, practice_topic_id
from app.adaptive.taxonomy import load_taxonomy, skill_for_family
from app.config import get_settings
from app.math.inequalities import (
    EXAM_BANK_REFERENCES,
    EXAM_BANK_VERSION,
    EXAM_DIFFERENCE_HINT_VERSION,
    EXAM_PRACTICE_REFERENCES,
    EXAM_PRACTICE_VERSION,
    LINEAR_VARIATION_REFERENCES,
    LINEAR_VARIATION_VERSION,
    PRACTICE_FAMILIES,
    PRACTICE_LEVELS,
)
from app.math.numbers import FRAC_INTERVAL_FAMILY
from app.math.oge8 import R08
from app.math.oge18 import OBLIQUE_FAMILY
from app.math.oge19_scheduler import FAMILY_THEMES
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
    "oge18_topic_lengths": ("oge18_topic_distances", "oge18_topic_elements"),
    "oge16_circles": (
        "oge16_topic_angles", "oge16_topic_chords", "oge16_topic_tangents",
        "oge16_topic_incircle", "oge16_topic_circumcircle",
    ),
    "oge17_quadrilaterals": (
        "oge17_topic_parallelograms", "oge17_topic_rhombi", "oge17_topic_rectangles",
        "oge17_topic_trapezoids",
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
    active_numbers = set(available.values())
    registry = load_taxonomy()
    for item in registry.practice_families:
        topic = registry.topic_for_skill(item.skill_id)
        if topic is not None and topic.number in active_numbers:
            if verified_versions((item.id,)) or item.id in EXAM_VERSIONS_BY_FAMILY:
                result[item.id] = topic.number
    if 13 in active_numbers and include_authored_13 and get_settings().oge13_practice_enabled:
        result.update(dict.fromkeys(PRACTICE_FAMILIES, 13))
    return result


EXAM_VERSIONS_BY_FAMILY = {
    **dict.fromkeys(EXAM_PRACTICE_REFERENCES, EXAM_PRACTICE_VERSION),
    "OGE13-Q06": EXAM_DIFFERENCE_HINT_VERSION,
    **dict.fromkeys(LINEAR_VARIATION_REFERENCES, LINEAR_VARIATION_VERSION),
    **dict.fromkeys(EXAM_BANK_REFERENCES, EXAM_BANK_VERSION),
}


def confirmed_versions(available: Mapping[str, int]) -> dict[str, str]:
    versions = verified_versions(available)
    versions.update(
        (family, version) for family, version in EXAM_VERSIONS_BY_FAMILY.items()
        if available.get(family) == 13
    )
    return versions


# These families offered an opt-in author mode before their verified versions.
_PRESERVED_AUTHOR_CHOICES = frozenset({
    "OGE06-F001-ADD", FRAC_INTERVAL_FAMILY, "OGE09-K3", "OGE17-T05", OBLIQUE_FAMILY,
    *FAMILY_THEMES,
})


def practice_versions(available: Mapping[str, int]) -> dict[str, str]:
    authored = authored_versions(available) if get_settings().oge_practice_variants_enabled else {}
    authored.pop(R08, None)
    versions = {**authored, **confirmed_versions(available)}
    versions.update(
        (family, version)
        for family, version in authored.items()
        if family in _PRESERVED_AUTHOR_CHOICES
    )
    return versions


def session_catalog(base: dict[str, int], versions: Mapping[str, str] | None) -> dict[str, int]:
    """Resume with the variant families available when the session was planned."""
    if versions is None:
        return base
    return {
        family: number for family, number in practice_catalog(base).items()
        if family in base or family in versions
    }


def select_families(
    available: Mapping[str, int],
    *,
    number: int | None = None,
    topic_ids: Sequence[str] = (),
    skill_ids: Sequence[str] = (),
    type_ids: Sequence[str] = (),
    family_ids: Sequence[str] = (),
    level: str | None = None,
) -> dict[str, int]:
    registry = load_taxonomy()
    topics = set(resolve_topic_ids(topic_ids))
    skills = set(skill_ids)
    families = set(family_ids)
    types = set(type_ids)
    if not topics <= {topic.id for topic in registry.topics}:
        raise ValueError("Unknown topic")
    if not skills <= {skill.id for skill in registry.skills}:
        raise ValueError("Unknown skill")
    if not types <= TYPES_BY_ID.keys():
        raise ValueError("Unknown mathematical type")
    if not families <= available.keys():
        raise ValueError("Unknown family")
    if level is not None and (
        (number is not None and number != 13)
        or not get_settings().oge13_practice_enabled
        or level not in PRACTICE_LEVELS
    ):
        raise ValueError("Unknown practice level")
    selected = {}
    seen_types: set[str] = set()
    requested_types = {
        family: type_id for type_id in types for family in TYPES_BY_ID[type_id].family_ids
    }
    seen_topics: set[str] = set()
    seen_skills: set[str] = set()
    for family, task in available.items():
        if number is not None and task != number:
            continue
        if level is not None and family not in PRACTICE_LEVELS[level]:
            continue
        skill = skill_for_family(family)
        topic = practice_topic_id(family, skill.topic_id) if skill is not None else None
        matches_topic = topic in topics
        matches_skill = skill is not None and skill.id in skills
        type_id = requested_types.get(family)
        if (topics or skills or families or types) and not (
            matches_topic or matches_skill or family in families or type_id
        ):
            continue
        if skill is not None:
            assert topic is not None
            seen_topics.add(topic)
            seen_skills.add(skill.id)
        if type_id:
            seen_types.add(type_id)
        selected[family] = task
    if not (
        topics <= seen_topics and skills <= seen_skills and families <= selected.keys()
        and types <= seen_types
    ):
        raise ValueError("Requested practice scope is unavailable")
    return selected
