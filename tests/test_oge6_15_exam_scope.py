import json

from app.adaptive.practice import practice_catalog, practice_versions, select_families
from app.adaptive.taxonomy import skills_for_number, topics_for_number, validate_current_catalog
from app.bot.adaptive import _curriculum_scope, catalog, problem_data
from app.math.oge07_graph import N02_EXAM_VERSION, N02_FAMILY
from app.math.practice_variants import scoped_snapshot, verified_versions
from app.mini_app_math import public_catalog, solve_presentation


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
    assert {ordinary[family] for family in versions} == {6, 7, 9, 10, 11, 12, 14, 15}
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
