"""Resolve the same learning scope for Telegram and Mini App."""

from collections.abc import Mapping, Sequence

from app.adaptive.taxonomy import load_taxonomy, skill_for_family
from app.config import get_settings
from app.math.inequalities import EXAM_PRACTICE_REFERENCES, EXAM_PRACTICE_VERSION, PRACTICE_LEVELS
from app.math.practice_variants import authored_versions


def practice_catalog(available: Mapping[str, int]) -> dict[str, int]:
    published = dict(available)
    if 13 in available.values():
        published["OGE13-Q06"] = 13
    return published


def practice_versions(available: Mapping[str, int]) -> dict[str, str]:
    versions = authored_versions(available) if get_settings().oge_practice_variants_enabled else {}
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
    topics = set(topic_ids)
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
