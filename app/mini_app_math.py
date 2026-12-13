"""Adapters to the checked catalogue, snapshots and answer policies."""

import json
import re
from functools import lru_cache
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4

from PIL import Image, ImageChops

from app.adaptive.content_types import TYPES_BY_ID, practice_topic_id, types_for_number
from app.adaptive.gap_practice import MONTHS
from app.adaptive.practice import practice_catalog
from app.adaptive.skills import title, written
from app.adaptive.sources import scenario_variant
from app.adaptive.taxonomy import load_taxonomy, skill_for_family
from app.bot.adaptive import catalog, generate
from app.bot.family_display import typeset_family_text
from app.bot.math_notation import math_spans, parse_formula
from app.bot.mixed_training import _render_image, _scenario_question
from app.bot.scenario_materials import prepare_scenario_materials
from app.bot.scenario_training import STORY_NAMES, public_registry
from app.bot.task_view import question_text, system_rows, task13_is_graph_choice
from app.bot.trainings import BY_NUMBER, PART2_TRAININGS, TRAININGS
from app.math.answer_policy import PRESCRIBED_NUMERATOR, REDUCED_NUMERATOR
from app.math.inequalities import render_option_sheet_snapshot_png
from app.math.scenario_engine import (
    PracticeMode,
    PracticeRequest,
    ScenarioSnapshot,
    snapshot_digest,
)
from app.math.scenarios.mobile_photos import _photo_indexes
from app.math.scenarios.recent_questions import rotated_plan
from app.persistence.image_retention import image_payload_keys, restore_graphic_snapshot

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
    def shared_type(family: str) -> dict[str, str]:
        if family not in MONTHS.family_ids:
            return {}
        alias = {"type_id": MONTHS.id} if family != MONTHS.id else {}
        return {"type_title": MONTHS.title, **alias}

    stories: list[dict[str, Any]] = []
    for story, name in STORIES.items():
        items = [
            {"id": f.family_id, "number": f.position,
             "title": TYPES_BY_ID[f.family_id].title if f.family_id in TYPES_BY_ID
             else title(f.family_id),
             "available": f.family_id in families, **shared_type(f.family_id)}
            for f in registry.adapter(story).family_registry
        ]
        stories.append({
            "id": story, "title": name,
            "available": story in registry.available_stories(PracticeMode.FULL),
            "families": items,
        })
    numbers: list[dict[str, Any]] = [
        {"number": entry.number, "title": entry.title, "available": entry.available,
         "families": [{"id": f, "title": title(f), "available": True, **shared_type(f)}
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
                    if practice_topic_id(family, skill.topic_id) == topic.id:
                        skill_groups.setdefault(skill.id, []).append(family)
            if skill_groups:
                topic_entry: dict[str, Any] = {
                    "id": topic.id, "title": topic.title,
                    "skills": [{"id": skill_id, "title": title(skill_id), "family_ids": ids}
                               for skill_id, ids in skill_groups.items()],
                }
                types = [
                    {"id": item.id, "title": item.title, "family_ids": visible}
                    for item in types_for_number(topic.number) if item.topic_id == topic.id
                    if (visible := [family for family in item.family_ids if family in families])
                ]
                if types:
                    topic_entry["types"] = types
                topics.append(topic_entry)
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
    projection_source: str | None = None,
) -> dict[str, Any] | None:
    snapshot = generate(
        family, seen, generator_version=generator_version, projection_source=projection_source,
    )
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
    uses_graph_options = graph_options(number, snapshot)
    if uses_graph_options and not image_payload_keys(snapshot):
        restored = restore_graphic_snapshot(snapshot)
        if restored is None:
            raise ValueError("Cannot restore verified task image")
        snapshot = restored
    image = _render_image(number, snapshot)
    if image and uses_graph_options:
        readable = render_option_sheet_snapshot_png(snapshot, mobile=True, legible_labels=True)
        with Image.open(BytesIO(readable)) as sheet:
            # The verified four-row sheet is kept at index 0 for existing clients.
            panels = [image]
            rows = [sheet.crop((86, top, 1195, top + 250)) for top in range(0, 1000, 250)]
            white = Image.new("RGB", rows[0].size, "white")
            bounds = [box for row in rows if (box := ImageChops.difference(row, white).getbbox())]
            top = max(0, min(box[1] for box in bounds) - 8)
            bottom = min(250, max(box[3] for box in bounds) + 8)
            for row in rows:
                with BytesIO() as panel:
                    row.crop((0, top, row.width, bottom)).save(panel, format="PNG")
                    panels.append(panel.getvalue())
            return "", tuple(panels)
    return "", (image,) if image else ()


def prompt_text(number: int, snapshot: dict[str, Any]) -> str:
    value = question_text(number, snapshot)
    if not value.strip():
        raise ValueError("Invalid saved question text")
    return value


def math_text(text: str, snapshot: dict[str, Any]) -> str:
    """Adapt the saved notation for KaTeX without changing the saved task."""
    if text == "∅":
        return r"\(\varnothing\)"
    if snapshot.get("family_id") == "OGE07-C03" and snapshot.get("generator_version") == "0.4.0":
        # Older saved closed-interval explanations used strict endpoints.
        text = re.sub(r"(\d+) < n < (\d+)", r"\1 ≤ n ≤ \2", text)
    text = typeset_family_text(text, snapshot)
    return "".join(
        rf"\({span.latex}\)"
        if span.latex and not span.explicit else span.source
        for span in math_spans(text)
    )


def graph_options(number: int, snapshot: dict[str, Any]) -> bool:
    return (
        number == 13
        and task13_is_graph_choice(snapshot)
        and snapshot.get("choice_layout") != "reverse_graph"
    )


def solve_presentation(number: int, snapshot: dict[str, Any], material_url: str) -> dict[str, Any]:
    """Build public, ordered controls from the original question and its display order."""
    condition = str(snapshot["condition"])
    presentation: dict[str, Any] = {}
    if training := BY_NUMBER.get(number):
        presentation["number_title"] = training.title
    if number in {7, 13}:
        values = snapshot.get("options" if number == 7 else "option_texts")
        if graph_options(number, snapshot):
            presentation["answer_options"] = [
                {"value": str(index), "image": f"{material_url}/{index}"}
                for index in range(1, 5)
            ]
        elif (
            isinstance(values, list) and len(values) == 4
            and all(isinstance(value, str) for value in values)
        ):
            presentation["answer_options"] = [
                {
                    "value": str(index),
                    "text": rf"\({latex}\)" if (latex := parse_formula(value))
                    else math_text(value, snapshot),
                }
                for index, value in enumerate(values, 1)
            ]
        else:
            condition = question_text(number, snapshot)
    if number == 19:
        statements = snapshot.get("statements")
        public_texts = [
            text for statement in statements
            if isinstance(statement, dict) and isinstance(text := statement.get("statement"), str)
        ] if isinstance(statements, list) else []
        if len(public_texts) == 3:
            suffix = "\n".join(f"{index}. {text}" for index, text in enumerate(public_texts, 1))
            if condition.endswith("\n" + suffix):
                condition = condition.removesuffix(suffix).rstrip()
                presentation["answer_options"] = [
                    {"value": str(index), "text": math_text(text, snapshot)}
                    for index, text in enumerate(public_texts, 1)
                ]
                presentation["multiple"] = input_spec(number, snapshot)["input"] == "code"
    if number == 13:
        rows = system_rows(number, snapshot)
        formulas = [parse_formula(row) for row in rows] if rows else []
        if formulas and all(formulas):
            condition = r"\[\begin{cases}" + r"\\".join(
                formula for formula in formulas if formula is not None
            ) + r"\end{cases}\]"
        elif latex := parse_formula(condition):
            condition = rf"\[{latex}\]"
        if snapshot.get("choice_layout") != "reverse_graph":
            instruction = "Решите систему неравенств." if rows else "Решите неравенство."
            condition = f"{instruction}\n{condition}"
    display_prompt = math_text(condition, snapshot)
    if number in {6, 8}:
        display_prompt = re.sub(
            r"^(Вычислите|Найдите значение выражения):\s*\\\(([^\n]+)\\\)([.!]?)$",
            lambda m: rf"{m[1]}:" + "\n" + rf"\[{m[2]}{m[3]}\]",
            display_prompt,
        )
    presentation["display_prompt"] = display_prompt
    return presentation


def input_spec(number: int, snapshot: dict[str, Any]) -> dict[str, Any]:
    if number == 11:
        return {"input": "matching", "letters": ["А", "Б", "В"], "allowed_digits": "123"}
    if number in {7, 13}:
        return {"input": "choice", "allowed_digits": "1234"}
    policy = snapshot.get("answer_policy_id", "")
    if number == 19:
        if policy == "oge19.answer-single-true":
            return {"input": "choice", "allowed_digits": "123"}
        return {
            "input": "code", "allowed_digits": "123",
            "code_min_length": 1, "code_max_length": 3, "code_unique": True,
        }
    if policy == "paper.mapping_four":
        return {
            "input": "code", "allowed_digits": "1234",
            "code_min_length": 4, "code_max_length": 4, "code_unique": True,
        }
    if policy == "digit_sequence_exact_3":
        return {
            "input": "code", "allowed_digits": "123",
            "code_min_length": 3, "code_max_length": 3,
        }
    if isinstance(policy, str) and policy.endswith(("months-minutes", "months-gb")):
        return {
            "input": "code", "allowed_digits": "0123456789",
            "code_min_length": 4, "code_max_length": 8, "code_ignore_spaces": True,
        }
    if isinstance(policy, str) and policy.endswith("count-one-limit"):
        return {"input": "numeric", "allow_minus": False, "allow_decimal": False}
    integer_only = policy in (PRESCRIBED_NUMERATOR.policy_id, REDUCED_NUMERATOR.policy_id)
    return {"input": "numeric", "allow_minus": True, "allow_decimal": not integer_only}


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
    if graph_options(number, snapshot) and count:
        return [("0", title_by_number[13])]
    if snapshot.get("family_id") == "OGE13-Q05":
        title_by_number[13] = "Множество решений"
    return [(str(index), title_by_number.get(number, "Чертёж"))
            for index in range(count)]
