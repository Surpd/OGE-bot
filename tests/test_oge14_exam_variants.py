from fractions import Fraction

import pytest

from app.math import progressions
from app.math.oge14_scheduler import build_task14_candidate_batch
from app.math.progressions import (
    EXAM_VARIANTS_VERSION,
    G01,
    G02,
    G04,
    GENERATOR_VERSION,
    generate,
    solve_condition,
)


def test_halving_covers_fipi_fractional_mass_with_independent_visible_check():
    # FIPI 2027 demo №14, also catalogued as 480730.
    condition = (
        "Масса радиоактивного вещества в начальный момент была 200 мг. "
        "Каждые 8 минут распадается половина вещества. Какова масса вещества через 32 минут?"
    )
    assert solve_condition(G01, condition) == Fraction(25, 2)

    generated = [generate(G01, seed, EXAM_VARIANTS_VERSION) for seed in range(32)]
    assert {problem.exact_value.denominator for problem in generated} == {1, 2, 4}
    for problem in generated:
        assert solve_condition(G01, problem.condition) == problem.exact_value
        assert problem.exact_value > 0
        assert problem.parameters["cycles"] <= 5
        assert problem.parameters["m0"] <= 800
        assert "480730" in problem.reference_ids


def test_rebound_requires_exact_conversion_and_strict_threshold():
    statement = (
        "Мяч после удара отскакивает на высоту, в 3 раза меньшую, чем высота "
        "предыдущего отскока. Высота первого отскока равна {height}. "
        "После какого по счёту отскока высота впервые станет меньше 10 см?"
    )
    assert solve_condition(G04, statement.format(height="5,4 м")) == 5
    assert solve_condition(G04, statement.format(height="0,9 м")) == 4
    assert solve_condition(G04, statement.format(height="90 см")) == 4
    assert solve_condition(G04, statement.format(height="0,9 см")) is None

    generated = [generate(G04, seed, EXAM_VARIANTS_VERSION) for seed in range(30)]
    assert {p.parameters["first_height_metres"] for p in generated} == {0, 1}
    for problem in generated:
        p = problem.parameters
        n = int(problem.exact_value)
        prior = Fraction(p["h1"], p["factor"] ** (n - 2))
        assert Fraction(prior, p["factor"]) < p["threshold"] <= prior
        assert solve_condition(G04, problem.condition) == problem.exact_value
        if p["first_height_metres"]:
            assert problem.reference_ids == ("459975",)
            assert f"м = {p['h1']} см." in problem.solution[0]
        else:
            assert problem.reference_ids == ("412224",)


def test_equivalent_height_units_share_fingerprint(monkeypatch):
    def samples(*_args, **kwargs):
        return {
            "factor": 3, "h1": 90, "threshold": 10,
            "first_height_metres": int(kwargs["exam_variants"]),
        }

    monkeypatch.setattr(progressions, "_sample", samples)
    legacy = generate(G04, 42, GENERATOR_VERSION)
    modern = generate(G04, 42, EXAM_VARIANTS_VERSION)
    assert legacy.condition != modern.condition
    assert legacy.exact_value == modern.exact_value == 4
    assert legacy.fingerprint == modern.fingerprint


def test_progression_legacy_and_scoped_queue_contracts():
    assert generate(G01, 42).fingerprint == (
        "72789af3163ac0645f870e034ebaa751561f2fefee90b1e660ba7ec88a4ed638"
    )
    assert generate(G04, 42).fingerprint == (
        "77f8f8b49f79297c78aa194c4809fd73f88a613fd5e79146146433ee23f65eef"
    )
    assert all(
        item["generator_version"] == GENERATOR_VERSION
        for item in build_task14_candidate_batch({"family_queue": [G04]}, 8)
    )
    modern = build_task14_candidate_batch(
        {"family_queue": [G04]}, 8, generator_version=EXAM_VARIANTS_VERSION,
    )
    assert modern
    assert {item["family_id"] for item in modern} == {G04}
    assert {item["generator_version"] for item in modern} == {EXAM_VARIANTS_VERSION}
    with pytest.raises(ValueError):
        generate(G02, 0, EXAM_VARIANTS_VERSION)
