"""Student-facing topic/skill taxonomy for active OGE families 6–19."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

_DATA = Path(__file__).with_name("taxonomy.json")


@dataclass(frozen=True, slots=True)
class Topic:
    id: str
    number: int
    title: str


@dataclass(frozen=True, slots=True)
class Skill:
    id: str
    topic_id: str
    title: str
    family_ids: tuple[str, ...]
    summary: str
    status: str = "active"
    generator_version: str | None = None


@dataclass(frozen=True, slots=True)
class PracticeFamily:
    id: str
    skill_id: str
    status: str
    generator_version: str
    identity: str


@dataclass(frozen=True, slots=True)
class Taxonomy:
    topics: tuple[Topic, ...]
    skills: tuple[Skill, ...]
    practice_families: tuple[PracticeFamily, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topics": [vars_for(item) for item in self.topics],
            "skills": [vars_for(item) for item in self.skills],
            "practice_families": [vars_for(item) for item in self.practice_families],
        }

    def topic(self, topic_id: str) -> Topic | None:
        return next((item for item in self.topics if item.id == topic_id), None)

    def skill(self, skill_id: str) -> Skill | None:
        return next((item for item in self.skills if item.id == skill_id), None)

    def skill_for_family(self, family_id: str) -> Skill | None:
        active = next((item for item in self.skills if family_id in item.family_ids), None)
        if active is not None:
            return active
        candidate = self.practice_family(family_id)
        return self.skill(candidate.skill_id) if candidate is not None else None

    def topics_for_number(self, number: int) -> tuple[Topic, ...]:
        return tuple(item for item in self.topics if item.number == number)

    def skills_for_number(
        self, number: int, *, include_practice: bool = False
    ) -> tuple[Skill, ...]:
        topics = self.topics_for_number(number)
        topic_order = {item.id: index for index, item in enumerate(topics)}
        entries = (
            item for item in self.skills
            if item.topic_id in topic_order and (include_practice or item.status == "active")
        )
        # The number-10 callback keeps its original type bits across topic regrouping.
        if number == 10:
            return tuple(entries)
        return tuple(sorted(entries, key=lambda item: topic_order[item.topic_id]))

    def topic_for_skill(self, skill_id: str) -> Topic | None:
        skill = self.skill(skill_id)
        return self.topic(skill.topic_id) if skill is not None else None

    def practice_family(self, family_id: str) -> PracticeFamily | None:
        return next((item for item in self.practice_families if item.id == family_id), None)


def vars_for(value: Any) -> dict[str, Any]:
    return {name: getattr(value, name) for name in value.__dataclass_fields__}


def _build(raw: dict[str, Any]) -> Taxonomy:
    topics = tuple(Topic(**item) for item in raw["topics"])
    skills = tuple(
        Skill(
            id=item["id"], topic_id=item["topic_id"], title=item["title"],
            family_ids=tuple(item["family_ids"]), summary=item["summary"],
            status=item.get("status", "active"),
            generator_version=item.get("generator_version"),
        )
        for item in raw["skills"]
    )
    practice = tuple(PracticeFamily(**item) for item in raw.get("practice_families", ()))
    result = Taxonomy(topics, skills, practice)
    validate_taxonomy(result)
    return result


def validate_taxonomy(
    taxonomy: Taxonomy, expected_families: Iterable[str] | None = None
) -> None:
    """Fail closed on duplicate IDs, invalid references, or catalog drift."""
    topic_by_id = {topic.id: topic for topic in taxonomy.topics}
    skill_by_id = {skill.id: skill for skill in taxonomy.skills}
    if len(topic_by_id) != len(taxonomy.topics) or len(skill_by_id) != len(taxonomy.skills):
        raise ValueError("Duplicate topic or skill ID in OGE taxonomy")
    if any(skill.topic_id not in topic_by_id for skill in taxonomy.skills):
        raise ValueError("Skill references an unknown topic")
    if any(topic_by_id[skill.topic_id].number not in range(6, 20) for skill in taxonomy.skills):
        raise ValueError("Taxonomy scope must remain OGE 6–19")
    mapped = [family for skill in taxonomy.skills for family in skill.family_ids]
    if len(mapped) != len(set(mapped)):
        raise ValueError("A regular generator family is mapped to multiple skills")
    candidate_ids = [item.id for item in taxonomy.practice_families]
    if len(candidate_ids) != len(set(candidate_ids)) or set(mapped).intersection(candidate_ids):
        raise ValueError("Practice-only family IDs must be unique and separate")
    if any(item.skill_id not in skill_by_id for item in taxonomy.practice_families):
        raise ValueError("Practice-only family references an unknown skill")
    if any(item.status != "practice_only" for item in taxonomy.practice_families):
        raise ValueError("Unconfirmed practice family must remain practice_only")
    if expected_families is not None:
        expected = set(expected_families)
        actual = set(mapped)
        missing, extra = expected - actual, actual - expected
        if missing or extra:
            raise ValueError(
                f"Taxonomy/catalog mismatch: missing={sorted(missing)}, extra={sorted(extra)}"
            )


@lru_cache(maxsize=1)
def load_taxonomy() -> Taxonomy:
    raw = json.loads(_DATA.read_text(encoding="utf-8-sig"))
    return _build(raw)


def get_skill(skill_id: str) -> Skill | None:
    return load_taxonomy().skill(skill_id)


def skill_for_family(family_id: str) -> Skill | None:
    return load_taxonomy().skill_for_family(family_id)


def skills_for_number(
    number: int, *, include_practice: bool = False
) -> tuple[Skill, ...]:
    return load_taxonomy().skills_for_number(number, include_practice=include_practice)


def topics_for_number(number: int) -> tuple[Topic, ...]:
    return load_taxonomy().topics_for_number(number)


def topic_for_skill(skill_id: str) -> Topic | None:
    return load_taxonomy().topic_for_skill(skill_id)


def topic_for_number(number: int) -> Topic | None:
    return next((topic for topic in load_taxonomy().topics if topic.number == number), None)


def practice_family(family_id: str) -> PracticeFamily | None:
    return load_taxonomy().practice_family(family_id)


def validate_active_families(family_ids: Iterable[str]) -> None:
    validate_taxonomy(load_taxonomy(), family_ids)


def validate_current_catalog() -> None:
    """Compare against the actual public adaptive catalog when dependencies are available."""
    from app.bot.adaptive import catalog

    validate_active_families(family for family, number in catalog().items() if 6 <= number <= 19)
