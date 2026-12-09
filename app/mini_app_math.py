"""Adapters to the checked catalogue, snapshots and answer policies."""

import json
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

from app.adaptive.practice import practice_catalog
from app.adaptive.skills import title, written
from app.adaptive.sources import scenario_variant
from app.adaptive.taxonomy import load_taxonomy, skill_for_family
from app.bot.adaptive import catalog, generate
from app.bot.family_display import typeset_family_text
from app.bot.math_notation import math_spans
from app.bot.mixed_training import _render_image, _scenario_question
from app.bot.scenario_materials import prepare_scenario_materials
from app.bot.scenario_training import STORY_NAMES, public_registry
from app.bot.task_view import question_text, task13_choice_labels
from app.bot.trainings import PART2_TRAININGS, TRAININGS
from app.math.inequalities import EXAM_PRACTICE_VERSION
from app.math.oge8 import R13 as LITERAL_ROOT
from app.math.scenario_engine import (
    PracticeMode,
    PracticeRequest,
    ScenarioSnapshot,
    snapshot_digest,
)
from app.math.scenarios.mobile_photos import _photo_indexes
from app.math.scenarios.recent_questions import rotated_plan

STORIES = {**STORY_NAMES, "ROUTE": "Маршруты"}
STORY_MATERIALS = {
    "TYRES": ("Таблица размеров", "Схема шины"),
    "PAPER": ("Таблица форматов", "Схема листа"),
    "STOVE": ("Каталог печей", "Размеры дверцы"),
    "TARIFF": ("График расходов", "Таблица тарифов"),
    "GARDEN": ("План участка", "Таблица отопления"),
    "FLAT": ("План квартиры",),
}


def public_catalog(written_available: set[str]) -> dict[str, Any]:
    registry = public_registry()
    families = practice_catalog(catalog())
    stories: list[dict[str, Any]] = []
    for story, name in STORIES.items():
        items = [
            {"id": f.family_id, "number": f.position, "title": title(f.family_id),
             "available": f.family_id in families}
            for f in registry.adapter(story).family_registry
        ]
        stories.append({
            "id": story, "title": name,
            "available": story in registry.available_stories(PracticeMode.FULL),
            "families": items,
        })
    numbers: list[dict[str, Any]] = [
        {"number": entry.number, "title": entry.title, "available": entry.available,
         "families": [{"id": f, "title": title(f), "available": True}
                      for f, n in families.items() if n == entry.number]}
        for entry in TRAININGS
    ]
    taxonomy = load_taxonomy()
    for number_entry in numbers:
        topics = []
        for topic in taxonomy.topics:
            if topic.number != number_entry["number"]:
                continue
            skill_groups: dict[str, list[str]] = {}
            for family, number in families.items():
                if number == topic.number and (skill := skill_for_family(family)):
                    if skill.topic_id == topic.id:
                        skill_groups.setdefault(skill.id, []).append(family)
            if skill_groups:
                topics.append({
                    "id": topic.id, "title": topic.title,
                    "skills": [{"id": skill_id, "title": title(skill_id), "family_ids": ids}
                               for skill_id, ids in skill_groups.items()],
                })
        if topics:
            number_entry["topics"] = topics

    for entry in PART2_TRAININGS:
        subtypes = [
            {"id": f, "title": title(f), "available": f in written_available}
            for f in written() if f.startswith(f"OGE{entry.number}-")
        ]
        numbers.append({
            "number": entry.number, "title": entry.title, "families": subtypes,
            "available": any(f["available"] for f in subtypes),
        })
    return {"numbers": numbers, "stories": stories}


def make_scene(story: str | None, seed: int, recent: list[str]) -> dict[str, Any]:
    return rotated_plan(
        PracticeRequest(PracticeMode.FULL, seed, story), public_registry(), recent,
    ).snapshot.to_snapshot()


def story_question(scene_data: dict[str, Any], number: int) -> dict[str, Any]:
    scene = ScenarioSnapshot.from_snapshot(scene_data)
    return {
        **_scenario_question(scene_data, number), "problem_id": str(uuid4()),
        "number": number, "fingerprint": scenario_variant(scene, number),
        "scenario_digest": snapshot_digest(scene),
    }


def ordinary_question(
    family: str, seen: list[str], *, generator_version: str | None = None,
) -> dict[str, Any] | None:
    snapshot = generate(family, seen, generator_version=generator_version)
    if snapshot is None or snapshot["fingerprint"] in seen:
        return None
    return snapshot


@lru_cache(maxsize=12)
def saved_materials(number: int, serialized: str, owner: UUID) -> tuple[str, tuple[bytes, ...]]:
    # Keep the cache scoped to the owner even when participants share a challenge.
    snapshot = json.loads(serialized)
    if number <= 5:
        scene = ScenarioSnapshot.from_snapshot(snapshot["scenario_snapshot"])
        if snapshot.get("scenario_digest") != snapshot_digest(scene):
            raise ValueError("Invalid saved scenario identity")
        return prepare_scenario_materials(scene, number)
    image = _render_image(number, snapshot)
    return "", (image,) if image else ()


def practice_math_text(text: str, snapshot: dict[str, Any]) -> str:
    family = str(snapshot.get("family_id", ""))
    if family != LITERAL_ROOT and not (
        family.startswith("OGE13-") and snapshot.get("generator_version") == EXAM_PRACTICE_VERSION
    ):
        return text
    formatted = typeset_family_text(text, snapshot)
    return "".join(
        rf"\({span.latex}\)" if span.latex else span.source for span in math_spans(formatted)
    )


def prompt_text(number: int, snapshot: dict[str, Any]) -> str:
    value = (
        str(snapshot.get("condition", ""))
        if number == 13 and task13_choice_labels(snapshot)
        else question_text(number, snapshot)
    )
    if not value.strip():
        raise ValueError("Invalid saved question text")
    return practice_math_text(value, snapshot)


def input_spec(number: int, snapshot: dict[str, Any]) -> dict[str, Any]:
    if number == 11:
        return {"input": "matching", "letters": ["А", "Б", "В"], "allowed_digits": "123"}
    if number in {7, 13}:
        spec: dict[str, Any] = {"input": "choice", "allowed_digits": "1234"}
        if number == 13 and (choices := task13_choice_labels(snapshot)):
            spec["choices"] = [practice_math_text(choice, snapshot) for choice in choices]
        return spec
    policy = snapshot.get("answer_policy_id", "")
    if number == 19:
        return {
            "input": "choice" if policy == "oge19.answer-single-true" else "code",
            "allowed_digits": "123",
        }
    if policy == "paper.mapping_four":
        return {"input": "code", "allowed_digits": "1234"}
    if policy == "digit_sequence_exact_3":
        return {"input": "code", "allowed_digits": "123"}
    if isinstance(policy, str) and policy.endswith("months-minutes"):
        return {"input": "code", "allowed_digits": "0123456789"}
    return {"input": "numeric", "allow_minus": True, "allow_decimal": True}


def materials_meta(
    number: int, snapshot: dict[str, Any], count: int,
) -> list[tuple[str, str]]:
    if number <= 5 and count:
        scene = ScenarioSnapshot.from_snapshot(snapshot["scenario_snapshot"])
        labels = STORY_MATERIALS.get(scene.story_code, ())
        indexes = list(dict.fromkeys(_photo_indexes(scene, number)))
        names = [
            (f"{scene.story_code}:{index}", labels[index])
            for index in indexes if index < len(labels)
        ]
        if scene.questions[number - 1].math_model.get("answer_grid"):
            names.append((f"answer-grid:{number}", "Таблица для ответа"))
        if len(names) == count:
            return names
    title_by_number = {10: "Диаграмма", 11: "Графики функций", 13: "Графики ответов"}
    if snapshot.get("family_id") == "OGE13-Q05":
        title_by_number[13] = "Множество решений"
    return [(str(index), title_by_number.get(number, "Чертёж"))
            for index in range(count)]
