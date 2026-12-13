"""Production isolation and semantic links for the closed #146 batch."""

from app.adaptive import gap_practice as trial
from app.adaptive.content_types import PRACTICE_TYPES, TYPES_BY_FAMILY
from app.adaptive.practice import practice_catalog
from app.adaptive.skills import audit_student_titles
from app.adaptive.taxonomy import load_taxonomy
from app.bot.adaptive import catalog
from app.bot.scenario_training import _valid_answer_format
from app.math.practice_variants import verified_versions
from app.mini_app_math import input_spec


def test_trial_registration_is_inert_and_covers_each_new_family_once():
    assert not trial.NUMBERS.keys() & practice_catalog(catalog()).keys()
    assert not verified_versions(trial.NUMBERS)
    assert not trial.NUMBERS.keys() & TYPES_BY_FAMILY.keys()
    assert not audit_student_titles(trial.NUMBERS)
    expanded = trial.expanded_types(PRACTICE_TYPES)
    assert len(expanded) == len(PRACTICE_TYPES) + 1
    assert len(trial.NUMBERS) == 11
    registry = load_taxonomy()
    for family, number in trial.NUMBERS.items():
        if number <= 5:
            continue
        entry, = (item for item in expanded if family in item.family_ids)
        skill = registry.skill_for_family(family)
        assert skill and registry.topic_for_skill(skill.id).number == number
        assert registry.topic(entry.topic_id).number == number
        assert family in trial.ACTIONS
    assert trial.MONTHS.id == "TARIFF-F01-MONTHS-MINUTES"
    assert trial.MONTHS.family_ids == (trial.MONTHS.id, trial.GB_MONTHS_FAMILY)


def test_tariff_answer_entry_uses_month_sequence_or_integer_count():
    gb = "tariff." + trial.GB_MONTHS_FAMILY.lower()
    count = "tariff." + trial.COUNT_MINUTES_FAMILY.lower()
    assert input_spec(1, {"answer_policy_id": gb})["input"] == "code"
    assert _valid_answer_format("TARIFF", gb, "2 1 3 10")
    assert not _valid_answer_format("TARIFF", gb, "2,13")
    assert input_spec(3, {"answer_policy_id": count})["allow_decimal"] is False
    assert _valid_answer_format("TARIFF", count, "9")
    assert not _valid_answer_format("TARIFF", count, "9,0")
