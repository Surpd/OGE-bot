"""Versioned text-only geometry №15; separate from practical tasks №1–5."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from fractions import Fraction
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.math.answer_policy import NUMERIC_SHORT_ANSWER
from app.math.oge15_complete import (
    ALL_FAMILIES,
    AREA_REARRANGEMENT_FAMILY,
    AREA_REARRANGEMENT_PRACTICE_VERSION,
    EXAM_BANK_FAMILIES,
    EXAM_BANK_SOURCES,
    EXAM_BANK_VERSION,
    EXAM_VARIANT_FAMILIES,
    EXAM_VARIANTS_VERSION,
    MEDIAN_MIDPOINT_FAMILY,
    area_rearrangement_content,
    audit_area_rearrangement,
    bank_parameters,
)
from app.math.oge15_oracle import answer

POLICY = NUMERIC_SHORT_ANSWER
GENERATOR_VERSION = "oge15-triangles-1"
FAMILIES = tuple(f"OGE15-F{n:02}" for n in (1, 3, 11, 14, 19, 20))

ENABLED_FAMILIES: tuple[str, ...] = ALL_FAMILIES
SOURCES = dict(
    zip(FAMILIES, ("348885", "356190", "349690", "350527", "348554", "169853"), strict=True)
)


def decimal(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator // 2}.5"


def parameters_for_seed(family: str, seed: int) -> tuple[int, ...]:
    rng = random.Random(f"{GENERATOR_VERSION}:{family}:{seed}")
    if family == FAMILIES[0]:
        a = rng.randint(20, 120)
        return a, rng.randint(20, min(120, 160 - a))
    if family == FAMILIES[1]:
        return (rng.randint(20, 160),)
    if family == FAMILIES[2]:
        ac = rng.randint(10, 80)
        ab = rng.randint(max(8, ac // 2), ac + 15)
        bc = rng.randint(abs(ac - ab) + 4, ac + ab - 4)
        return ab, bc, ac
    if family == FAMILIES[3]:
        a, b, _ = rng.choice(((3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25)))
        k = rng.randint(1, 5)
        return tuple(sorted((a * k, b * k)))
    if family in FAMILIES[4:]:
        return rng.randint(3, 30), rng.randint(3, 25)
    raise ValueError("Unknown triangle family")


def content(family: str, p: tuple[int, ...]) -> tuple[str, list[str], list[str], Fraction]:
    a = p[0]
    b = p[1] if len(p) > 1 else 0
    if family == FAMILIES[0]:
        result = Fraction(180 - a - b)
        return (
            f"Два угла треугольника равны {a}° и {b}°. Найдите третий угол. Ответ "
            f"дайте в градусах.",
            ["Сумма внутренних углов треугольника равна 180°."],
            [f"Третий угол равен 180° − {a}° − {b}° = {decimal(result)}°."],
            result,
        )
    if family == FAMILIES[1]:
        result = Fraction(180 - a)
        return (
            f"В треугольнике ABC угол C равен {a}°. Найдите внешний угол при вершине "
            f"C. Ответ дайте в градусах.",
            ["Внешний и внутренний углы при одной вершине смежные."],
            [f"Внешний угол равен 180° − {a}° = {decimal(result)}°."],
            result,
        )
    if family == FAMILIES[2]:
        c = p[2]
        result = Fraction(c, 2)
        return (
            f"Точки M и N — середины сторон AB и BC треугольника ABC. AB = {a}, BC = "
            f"{b}, AC = {c}. Найдите MN.",
            ["Отрезок, соединяющий середины двух сторон треугольника, — средняя линия."],
            [
                "Средняя линия параллельна третьей стороне и равна её половине.",
                f"MN = {c} / 2 = {decimal(result).replace('.', ',')}.",
            ],
            result,
        )
    if family == FAMILIES[3]:
        from math import isqrt

        result = Fraction(isqrt(a * a + b * b))
        return (
            f"Катеты прямоугольного треугольника равны {a} и {b}. Найдите гипотенузу.",
            ["По теореме Пифагора квадрат гипотенузы равен сумме квадратов катетов."],
            [f"c² = {a}² + {b}² = {a * a + b * b}.", f"c = {decimal(result)}."],
            result,
        )
    if family in FAMILIES[4:]:
        result = Fraction(a * b, 2)
        condition = (
            f"Катеты прямоугольного треугольника равны {a} и {b}. Найдите его площадь."
            if family == FAMILIES[4]
            else f"Сторона треугольника равна {a}, а проведённая к ней высота равна {b}. "
            f"Найдите площадь треугольника."
        )
        return (
            condition,
            ["Площадь треугольника равна половине произведения основания на высоту."],
            [f"S = {a} · {b} / 2 = {decimal(result).replace('.', ',')}."],
            result,
        )
    raise ValueError("Unknown triangle family")


@dataclass(frozen=True, slots=True)
class TriangleProblem:
    serialized: str

    def to_snapshot(self) -> dict[str, Any]:
        return dict(json.loads(self.serialized))

    @property
    def png_bytes(self) -> bytes:
        import base64

        return base64.b64decode(self.to_snapshot().get("png_base64", ""), validate=True)

    @property
    def fingerprint(self) -> str:
        return str(self.to_snapshot()["fingerprint"])


def _generate_v1(
    family_id: str, seed: int, generator_version: str = GENERATOR_VERSION
) -> TriangleProblem:
    if generator_version != GENERATOR_VERSION or family_id not in FAMILIES:
        raise ValueError("Unknown generator contract")
    if type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError("Invalid seed")
    p = parameters_for_seed(family_id, seed)
    condition, hints, solution, result = content(family_id, p)
    if result != answer(family_id, p):
        raise ValueError("Independent oracle mismatch")
    normalized = sorted(p) if family_id in {FAMILIES[0], FAMILIES[4]} else p
    fingerprint = hashlib.sha256(json.dumps([family_id, normalized]).encode()).hexdigest()
    snapshot = {
        "problem_id": str(uuid5(NAMESPACE_URL, f"{family_id}:{seed}:{generator_version}")),
        "family_id": family_id,
        "generator_version": generator_version,
        "seed": seed,
        "parameters": list(p),
        "condition": condition,
        "hints": hints,
        "solution": solution,
        "correct_answer": decimal(result),
        "answer_policy_id": POLICY.policy_id,
        "answer_policy_version": POLICY.version,
        "fingerprint": fingerprint,
        "attempt_index": 0,
        "provenance": {
            "task_id": SOURCES[family_id],
            "url": f"https://math-oge.sdamgia.ru/problem?id={SOURCES[family_id]}",
            "kind": "generated_analogue",
        },
    }
    return TriangleProblem(json.dumps(snapshot, sort_keys=True, ensure_ascii=False))


def generate(
    family_id: str, seed: int, generator_version: str = GENERATOR_VERSION,
    *, renderer_version: str | None = None,
) -> TriangleProblem:
    if generator_version == GENERATOR_VERSION:
        if renderer_version is not None:
            raise ValueError("Text-only triangle has no renderer")
        return _generate_v1(family_id, seed, generator_version)
    from app.math.oge15_complete import SOURCE_IDS, VERSION, content_key, number, parameters
    from app.math.oge15_complete import content as complete_content
    from app.math.oge15_coordinate_oracle import (
        audit_bank_condition,
        audit_exam_variant_condition,
        validate,
    )
    from app.math.oge15_geometry import construct
    from app.math.oge15_render import VERSION as RENDERER_VERSION
    from app.math.oge15_render import VERSION_V2, render

    practice = (
        generator_version == AREA_REARRANGEMENT_PRACTICE_VERSION
        and family_id == AREA_REARRANGEMENT_FAMILY
    )
    exam_variants = (
        generator_version == EXAM_VARIANTS_VERSION and family_id in EXAM_VARIANT_FAMILIES
    )
    bank = generator_version == EXAM_BANK_VERSION and family_id in EXAM_BANK_FAMILIES
    if (
        (generator_version != VERSION and not (practice or exam_variants or bank))
        or (family_id == MEDIAN_MIDPOINT_FAMILY and not bank)
        or type(seed) is not int
        or not 0 <= seed < 2**63
    ):
        raise ValueError("Unknown generator contract or invalid seed")
    n = number(family_id)
    if n == 1 and renderer_version is not None:
        raise ValueError("Text-only triangle has no renderer")
    p = bank_parameters(n, seed) if bank else parameters(n, seed)
    new_exam_shape = (
        exam_variants
        and random.Random(f"{generator_version}:{family_id}:{seed}").randrange(2) == 1
    )
    if new_exam_shape:
        p = (*p, 1)
    if practice:
        text, hints, solution, value, target = area_rearrangement_content(seed, p)
        visible_area, visible_target = audit_area_rearrangement(text, p, value)
        if visible_target != target:
            raise ValueError("Visible inverse area target differs from the generation model")
    else:
        text, hints, solution, value = complete_content(n, p)
        if new_exam_shape:
            audit_exam_variant_condition(n, p, text)
        if bank and audit_bank_condition(n, p, text) != value:
            raise ValueError("Visible triangle exam answer differs from the model")
        target = "area"
        visible_area = value
    scene = construct(n, p)
    if n == 5:
        scene["exterior_label"] = f"{p[0]}°"
    validate(n, p, scene, visible_area)
    from app.math.oge15_complete import display

    result = display(value).replace(",", ".")
    if POLICY.parse(result) != value:
        raise ValueError("Answer does not have a finite short numeric representation")
    source = SOURCE_IDS[n - 1]
    if new_exam_shape:
        source = "350250" if n == 6 else "341409"
    if n == 14 and p[2] == 1:
        source = "348419"
    if n == 15:
        source = ("356089", "356079", "356099")[p[2]]
    if n == 16 and len(p) == 3:
        source = "FIPI-2026-DEMO-15" if p[2] == 1 else "FIPI-2027-TRAINER-15-196"
    if n == 17 and p[3:] == (1,):
        source = "A915AF"
    fingerprint_key = [family_id, content_key(n, p)]
    if n == 13 and p[3:] == (1,):
        # Same mathematical condition as the existing F12 task with relabelled vertices.
        source = "341524"
        fingerprint_key = ["OGE15-F12", (p[2] // 4,)]
    snapshot = {
        "problem_id": str(uuid5(NAMESPACE_URL, f"{family_id}:{seed}:{generator_version}")),
        "family_id": family_id,
        "seed": seed,
        "generator_version": generator_version,
        "parameters": list(p),
        "geometry": scene,
        "condition": text,
        "hints": hints,
        "solution": solution,
        "correct_answer": result,
        "answer_policy_id": POLICY.policy_id,
        "answer_policy_version": POLICY.version,
        "attempt_index": 0,
        "fingerprint": hashlib.sha256(
            json.dumps(fingerprint_key).encode()
        ).hexdigest(),
        "provenance": {
            "task_id": source,
            "url": EXAM_BANK_SOURCES.get(source, f"https://math-oge.sdamgia.ru/problem?id={source}"),
            "kind": "generated_analogue",
        },
    }
    if practice:
        snapshot.update(
            content_mode="extended_practice",
            provenance={"kind": "authored_practice"},
            fingerprint=hashlib.sha256(
                json.dumps([family_id, content_key(n, p), target]).encode()
            ).hexdigest(),
        )
    if n != 1:
        import base64

        current = VERSION_V2 if n in (3, 5, 9) else RENDERER_VERSION
        selected = current if renderer_version is None else renderer_version
        if selected not in (RENDERER_VERSION, current):
            raise ValueError("Unsupported triangle renderer")
        png = render(scene, selected)
        if practice or bank:
            from app.math.oge15_render import audit

            audit(png, scene, version=selected, expected_png=png)
        snapshot.update(
            renderer_version=selected,
            png_base64=base64.b64encode(png).decode(),
            image_sha256=hashlib.sha256(png).hexdigest(),
        )
    return TriangleProblem(json.dumps(snapshot, sort_keys=True, ensure_ascii=False))


def from_snapshot(snapshot: dict[str, Any], *, audit_pixels: bool = True) -> TriangleProblem:
    try:
        if len(json.dumps(snapshot)) > 250000:
            raise ValueError("Snapshot too large")
        if snapshot["generator_version"] == GENERATOR_VERSION and any(
            key in snapshot
            for key in ("png_base64", "image_sha256", "renderer_version", "geometry")
        ):
            raise ValueError("Legacy snapshot contains unversioned geometry")
        expected = generate(
            snapshot["family_id"], snapshot["seed"], snapshot["generator_version"],
            renderer_version=snapshot.get("renderer_version"),
        )
        # Queue metadata is transport-only; every mathematical field is immutable.
        if any(snapshot.get(key) != value for key, value in expected.to_snapshot().items()):
            raise ValueError("Corrupted triangle snapshot")
        if snapshot["generator_version"] != GENERATOR_VERSION:
            from app.math.oge15_complete import number
            from app.math.oge15_coordinate_oracle import validate

            n = number(snapshot["family_id"])
            params = tuple(snapshot["parameters"])
            checked_value = Fraction(str(snapshot["correct_answer"]))
            if snapshot["generator_version"] == AREA_REARRANGEMENT_PRACTICE_VERSION:
                checked_value, _ = audit_area_rearrangement(
                    snapshot["condition"], params, checked_value
                )
            validate(n, params, snapshot["geometry"], checked_value)
            if n != 1 and audit_pixels:
                import base64

                from app.math.oge15_render import audit

                audit(
                    base64.b64decode(snapshot["png_base64"], validate=True),
                    snapshot["geometry"],
                    expected_png=expected.png_bytes,
                    version=snapshot["renderer_version"],
                )
        return expected
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Invalid triangle snapshot") from exc
