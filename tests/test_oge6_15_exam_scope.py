import json

from app.adaptive.content_types import TYPES_BY_ID, types_for_number
from app.adaptive.practice import (
    confirmed_versions,
    practice_catalog,
    practice_versions,
    select_families,
    session_catalog,
)
from app.adaptive.taxonomy import skills_for_number, topics_for_number, validate_current_catalog
from app.bot.adaptive import _curriculum_scope, catalog, generate, problem_data
from app.math.oge07_graph import N02_EXAM_VERSION, N02_FAMILY
from app.math.practice_variants import scoped_snapshot, verified_versions
from app.mini_app_math import public_catalog, solve_presentation


def test_oge07_types_follow_the_visible_mathematical_action() -> None:
    # Keep public type IDs stable: open Mini App selections refer to them.
    assert TYPES_BY_ID["oge07_type_interval"].family_ids == ("OGE07-C01", "OGE07-C04")
    assert TYPES_BY_ID["oge07_type_point_value"].family_ids == (
        "OGE07-N02", "OGE07-N03", "OGE07-N05",
    )
    assert TYPES_BY_ID["oge07_type_rational_order"].family_ids == ("OGE07-C06",)
    assert TYPES_BY_ID["oge07_type_root_bounds"].family_ids == ("OGE07-C02", "OGE07-C03")
    assert TYPES_BY_ID["oge07_type_root_point"].family_ids == ("OGE07-N01", "OGE07-N04")
    assert TYPES_BY_ID["oge07_type_interval"].title == "Рациональное число и числовой промежуток"
    assert TYPES_BY_ID["oge07_type_rational_order"].title == "Между какими целыми лежит дробь"
    assert TYPES_BY_ID["oge07_type_root_bounds"].title == "Квадратные корни в промежутках"


def test_common_picker_covers_all_numbers_and_stable_skill_bits() -> None:
    stock = catalog()
    ordinary = practice_catalog(stock)
    validate_current_catalog()
    nodes = {item["number"]: item for item in public_catalog(set())["numbers"]}
    for number in range(6, 16):
        node = nodes[number]
        assert len(node["topics"]) >= 2
        all_families = {item["id"] for item in node["families"]}
        assert set(_curriculum_scope(number, None)["eligible_families"]) == all_families
        presented_types = [item for topic in node["topics"] for item in topic["types"]]
        presented = [family for item in presented_types for family in item["family_ids"]]
        assert len(presented) == len(set(presented))
        assert set(presented) == all_families
        positions = {topic.id: idx for idx, topic in enumerate(topics_for_number(number))}
        skills = {
            skill.id: index for index, skill in enumerate(
                skills_for_number(number, include_practice=True)
            )
        }
        for topic in node["topics"]:
            mask = 1 << positions[topic["id"]]
            expected = {family for skill in topic["skills"] for family in skill["family_ids"]}
            selected = select_families(ordinary, number=number, topic_ids=[topic["id"]])
            assert set(selected) == expected
            assert set(_curriculum_scope(number, (mask, 0, 5, 0))["eligible_families"]) == expected
            indices = {item.id: index for index, item in enumerate(types_for_number(number))}
            for item in topic["types"]:
                choice = (mask, -(1 << indices[item["id"]]), 5, 0)
                picked = _curriculum_scope(number, choice)
                assert picked["type_ids"] == [item["id"]]
                assert set(picked["eligible_families"]) == set(item["family_ids"])
                assert set(select_families(ordinary, number=number, type_ids=[item["id"]])) == set(
                    item["family_ids"]
                )
            for skill in topic["skills"]:
                choice = (mask, 1 << skills[skill["id"]], 5, 0)
                assert set(_curriculum_scope(number, choice)["eligible_families"]) == set(
                    skill["family_ids"]
                )
    assert N02_FAMILY in ordinary and N02_FAMILY not in stock
    assert "OGE13-Q06" in ordinary and "OGE13-Q06" not in stock
    assert _curriculum_scope(10, (0, 2, 5, 0))["skill_ids"] == ["oge10_relative_frequency"]


def test_pinned_confirmed_variants_issue_fresh_without_expanding_mock_catalog() -> None:
    ordinary = practice_catalog(catalog())
    versions = verified_versions(ordinary)
    assert {ordinary[family] for family in versions} == set(range(6, 20)) - {13}
    for family, version in versions.items():
        assert practice_versions(ordinary)[family] == version
        before = scoped_snapshot(family, 360, version, [])
        assert before is not None and before["generator_version"] == version
        after = scoped_snapshot(family, 360, version, [str(before["fingerprint"])])
        assert after is not None and after["generator_version"] == version
        assert before["fingerprint"] != after["fingerprint"]
    graph = scoped_snapshot(N02_FAMILY, 360, N02_EXAM_VERSION, [])
    assert graph is not None
    assert solve_presentation(7, graph, "/materials")["display_prompt"]
    row = {
        "snapshot": json.dumps(graph), "plan": json.dumps([N02_FAMILY]),
        "position": 0, "outcome": "issued", "hints_used": 0, "prompt": None,
    }
    assert problem_data(row)["number"] == 7


def test_personal_and_mixed_scope_pins_current_versions_without_rewriting_old_blocks() -> None:
    base = catalog()
    ordinary = practice_catalog(base)
    confirmed = confirmed_versions(ordinary)
    assert {ordinary[family] for family in confirmed} == set(range(6, 20))
    assert session_catalog(base, None) == base
    assert session_catalog(base, {"OGE07-N02": N02_EXAM_VERSION}) == {**base, "OGE07-N02": 7}
    assert session_catalog(base, confirmed) == ordinary
    assert "OGE13-Q07" not in confirmed and confirmed["OGE08-R08"] == "0.9.0"
    sample = generate("OGE13-Q05", [], generator_version=confirmed["OGE13-Q05"])
    assert sample is not None and sample["generator_version"] == confirmed["OGE13-Q05"]


def test_independent_trials_reuse_only_the_oldest_condition_after_the_complete_deck() -> None:
    from app.math.practice_variants import finite_trial_reuse_history
    from app.math.probability import (
        INDEPENDENT_TRIAL_VARIANT_COUNT,
        INDEPENDENT_TRIALS,
    )
    from app.math.probability import (
        generate as probability,
    )

    variants = [
        probability(INDEPENDENT_TRIALS, seed).fingerprint
        for seed in range(INDEPENDENT_TRIAL_VARIANT_COUNT)
    ]
    assert finite_trial_reuse_history(INDEPENDENT_TRIALS, variants[1:]) is None
    recent = finite_trial_reuse_history(INDEPENDENT_TRIALS, ["another-family", *variants])
    assert recent == variants[1:]
    pinned = confirmed_versions({INDEPENDENT_TRIALS: 10})[INDEPENDENT_TRIALS]
    assert scoped_snapshot(INDEPENDENT_TRIALS, 7, pinned, variants) is None
    repeated = scoped_snapshot(INDEPENDENT_TRIALS, 7, pinned, recent)
    assert repeated is not None and repeated["fingerprint"] == variants[0]
