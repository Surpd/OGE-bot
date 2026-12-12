
import json

from app.adaptive.practice import practice_catalog, practice_versions, select_families
from app.adaptive.skills import adaptive_skill_id
from app.adaptive.taxonomy import topics_for_number, validate_current_catalog
from app.bot.adaptive import _curriculum_scope, catalog
from app.bot.adaptive import generate as generate_adaptive
from app.config import get_settings
from app.math.inequalities import (
    EXAM_BANK_VERSION,
    EXAM_DIFFERENCE_HINT_VERSION,
    GENERATOR_VERSION,
    PRACTICE_GENERATOR_VERSION,
    generate,
)
from app.math.oge8 import BINOMIAL_SQUARE_EXAM_VERSION, BINOMIAL_SQUARE_PRACTICE_VERSION, R08, R13
from app.math.practice_variants import authored_snapshot
from app.mini_app_math import public_catalog, solve_presentation


def test_practice_types_agree_with_public_selectors_and_keep_legacy_versions(monkeypatch):
    monkeypatch.setenv("OGE13_PRACTICE_ENABLED", "true")
    monkeypatch.setenv("OGE_PRACTICE_VARIANTS_ENABLED", "true")
    get_settings.cache_clear()
    try:
        regular = catalog()
        ordinary = practice_catalog(regular)
        validate_current_catalog()
        by_number = {entry["number"]: entry for entry in public_catalog(set())["numbers"]}
        for number in (8, 13):
            all_families = {family for family, n in ordinary.items() if n == number}
            assert _curriculum_scope(number, None)["eligible_families"] == list(
                select_families(ordinary, number=number)
            )
            assert {family["id"] for family in by_number[number]["families"]} == all_families
            topic_index = {topic.id: i for i, topic in enumerate(topics_for_number(number))}
            for topic in by_number[number]["topics"]:
                scope = _curriculum_scope(number, (1 << topic_index[topic["id"]], 0, 5, 0))
                assert set(scope["eligible_families"]) == {
                    family for skill in topic["skills"] for family in skill["family_ids"]
                }
                for skill in topic["skills"]:
                    selected = select_families(ordinary, number=number, skill_ids=[skill["id"]])
                    assert set(selected) == set(skill["family_ids"])
        assert set(_curriculum_scope(8, (1, 0, 5, 0))["eligible_families"]) == {
            family for family, n in ordinary.items() if n == 8
        }
        assert adaptive_skill_id(R13) == "oge08_radical_operations"
        assert adaptive_skill_id("OGE13-Q06") == "oge13_q_factored"
        assert "OGE13-Q06" not in regular and "OGE13-Q05" not in regular
        assert practice_versions(ordinary)["OGE13-Q05"] == EXAM_BANK_VERSION
        assert practice_versions(ordinary)["OGE13-Q06"] == EXAM_DIFFERENCE_HINT_VERSION
        revised_q06 = generate_adaptive(
            "OGE13-Q06", [], generator_version=EXAM_DIFFERENCE_HINT_VERSION
        )
        assert revised_q06 is not None
        assert revised_q06["generator_version"] == EXAM_DIFFERENCE_HINT_VERSION
        assert revised_q06["family_id"] == "OGE13-Q06"
        assert practice_versions(ordinary)[R08] == BINOMIAL_SQUARE_EXAM_VERSION
        old = authored_snapshot(R08, 12, BINOMIAL_SQUARE_PRACTICE_VERSION, [])
        assert old is not None
        assert old["generator_version"] == BINOMIAL_SQUARE_PRACTICE_VERSION
        assert generate("OGE13-Q05", 4, PRACTICE_GENERATOR_VERSION).accepts(
            generate("OGE13-Q05", 4, PRACTICE_GENERATOR_VERSION).correct_answer
        )
        saved = generate("OGE13-S02", 0, GENERATOR_VERSION).to_snapshot()
        before = json.dumps(saved, ensure_ascii=False)
        presentation = solve_presentation(13, saved, "/materials")
        assert [x["value"] for x in presentation["answer_options"]] == ["1", "2", "3", "4"]
        assert json.dumps(saved, ensure_ascii=False) == before
    finally:
        get_settings.cache_clear()
