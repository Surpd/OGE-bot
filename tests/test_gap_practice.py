"""The release register is fixed by the accepted actions, not every available builder."""

import pytest
from test_exam_journey import act, answer, read, start
from test_exam_journey import journey as journey
from test_mini_app_api import api as api

from app.adaptive.content_types import TYPES_BY_FAMILY, types_for_number
from app.adaptive.exam_progress import ACTION, ExamProgress, Observation, type_key
from app.adaptive.gap_practice import DIAGONAL_ACTION, MONTHS
from app.adaptive.practice import practice_catalog
from app.adaptive.skills import audit_student_titles
from app.adaptive.taxonomy import load_taxonomy
from app.bot.adaptive import _mode_plan, catalog, picker_card, story_area_keyboard
from app.bot.scenario_training import _valid_answer_format
from app.math.oge17_candidates import ANGLES, SOURCES, VERSION
from app.math.practice_variants import scoped_snapshot, verified_versions
from app.math.scenarios.stories.TARIFF import COUNT_MINUTES_FAMILY, GB_MONTHS_FAMILY
from app.mini_app_math import input_spec, public_catalog

ACCEPTED = {GB_MONTHS_FAMILY: 1, "OGE09-K1": 9, **dict.fromkeys(SOURCES, 17)}
HELD = {COUNT_MINUTES_FAMILY, "OGE09-L5", "OGE09-L6"}


def test_only_accepted_families_join_the_live_catalogue():
    available = practice_catalog(catalog())
    assert len(ACCEPTED) == 8
    assert ACCEPTED.items() <= available.items()
    assert HELD.isdisjoint(available) and HELD.isdisjoint(ACTION)
    assert HELD.isdisjoint(TYPES_BY_FAMILY) and not verified_versions(HELD)
    assert not audit_student_titles(ACCEPTED)
    assert len(available) == 237
    progress = ExamProgress(available, [], 0)
    assert len(progress.types) == 154
    numbers = progress.public()["numbers"]
    assert [numbers[n]["total"] for n in ("1", "3", "9", "17")] == [7, 10, 5, 14]
    registry = load_taxonomy()
    for family, number in ACCEPTED.items():
        assert _mode_plan("family", 1, [], {}, family=family) == [family] * 5
        if number == 1:
            assert type_key(family) == MONTHS.id
            continue
        entry, = (item for item in types_for_number(number) if family in item.family_ids)
        skill = registry.skill_for_family(family)
        assert skill and registry.topic_for_skill(skill.id).number == number
        assert registry.topic(entry.topic_id).number == number
        assert family in ACTION
    assert types_for_number(17)[-1].family_ids == ("OGE17-T03",)
    tariff = next(s for s in public_catalog(set())["stories"] if s["id"] == "TARIFF")
    gb = next(f for f in tariff["families"] if f["id"] == GB_MONTHS_FAMILY)
    assert gb["available"] and gb["type_id"] == MONTHS.id
    card = picker_card(1, story="TARIFF")
    assert card.title == "Выбери шкалу" and "один зачёт" in card.note
    keys = story_area_keyboard(1, "TARIFF", MONTHS.family_ids)
    assert keys.inline_keyboard[0][0].text == "Обе шкалы"


def test_formerly_confirmed_type_preserves_its_evidence_and_names_new_action():
    rows = [Observation("OGE09-K5", str(i), i, "correct") for i in range(3)]
    before = ExamProgress({"OGE09-K5": 9}, rows, 5)
    key = type_key("OGE09-K5")
    assert before.types[key]["practice"] == 3
    available = practice_catalog(catalog())
    now = ExamProgress(available, rows, 5).types[key]
    assert now["expanded"] and now["practice"] == 3 and now["focus"] == ["OGE09-K1"]
    rows.append(Observation("OGE09-K1", "k", 5, "correct"))
    assert ExamProgress(available, rows, 6).types[key]["stage"] == "confirmed"


@pytest.mark.parametrize("source,other", [("323796", "463031"), ("463031", "323796")])
def test_one_projection_cannot_confirm_the_other_or_redirect_a_retry(source, other):
    family = "OGE17-T03"
    available = {family: 17}
    events = [Observation(family, str(i), i, "correct", source_id=source) for i in range(5)]
    progress = ExamProgress(available, events, 6)
    assert progress.types[type_key(family)]["stage"] != "confirmed"
    assert progress.projection_source() == other
    label = DIAGONAL_ACTION if other == "463031" else ACTION[family]
    assert label in progress.plan(available, 1, "first").reasons[0].reason
    events.append(Observation(family, "error", 7, "wrong", source_id=source))
    assert ExamProgress(available, events, 8).projection_source() == source
    for seed in range(8):
        item = scoped_snapshot(family, seed, VERSION, [], projection_source=source)
        assert item["sources"][0]["task_id"] == source


@pytest.mark.asyncio
async def test_personal_retry_issues_the_failed_projection_even_when_rotation_disagrees(journey):  # noqa: F811
    family = "OGE17-T03"
    s = await start(journey, number=17, family_ids=[family])
    pool = journey[1]

    async def direction(item):
        return await pool.fetchval(
            "SELECT snapshot#>>'{sources,0,task_id}' FROM issued_problems WHERE id=$1", item["id"],
        )

    wanted = await direction(s["item"])
    failed = await answer(journey, s, wrong=True)
    await act(journey, await answer(journey, failed), "next")
    retry = await start(journey, mode="personal", number=None, family_ids=[])
    assert retry["item"]["family_id"] == family
    assert await direction(retry["item"]) == wanted
    await act(journey, await answer(journey, retry), "next")
    other = await start(journey, mode="personal", number=None, family_ids=[])
    assert other["item"]["family_id"] == family
    assert await direction(other["item"]) != wanted
    assert "Осталось проверить" in other["item"]["exam_reason"]


@pytest.mark.asyncio
@pytest.mark.parametrize("family", ANGLES)
async def test_short_cycle_uses_oldest_and_credits_delayed_recheck_without_xp(journey, family):  # noqa: F811
    pool = journey[1]
    remaining = len(ANGLES[family])
    ids = []
    while remaining:
        count = min(10, remaining)
        s = await start(journey, number=17, family_ids=[family], count=count)
        for _ in range(count):
            ids.append(s["item"]["id"])
            s = await act(journey, await act(journey, s, "skip"), "next")
        remaining -= count
    rows = await pool.fetch(
        "SELECT user_id,fingerprint FROM issued_problems "
        "WHERE id=ANY($1::uuid[]) ORDER BY issued_at",
        ids,
    )
    assert len({r["fingerprint"] for r in rows}) == len(ANGLES[family])
    repeated = await start(journey, number=17, family_ids=[family])
    assert "без зачёта" in repeated["item"]["exam_reason"]
    assert await pool.fetchval("SELECT fingerprint FROM issued_problems WHERE id=$1",
                               repeated["item"]["id"]) == rows[0]["fingerprint"]
    result = (await act(journey, await answer(journey, repeated), "next"))["result"]
    assert result["xp"] == result["independent"] == 0
    assert result["exam_outcomes"][0]["reason"] == "repeat"
    # Advance only this disposable learner's previous presentations, including projection history.
    owner = rows[0]["user_id"]
    await pool.execute("UPDATE issued_problems SET issued_at=issued_at-interval '25 hours' "
                       "WHERE user_id=$1", owner)
    await pool.execute("UPDATE adaptive_evidence SET occurred=occurred-interval '25 hours' "
                       "WHERE owner=$1", owner)
    recheck = await start(journey, number=17, family_ids=[family])
    assert "Повторная проверка" in recheck["item"]["exam_reason"]
    assert await pool.fetchval("SELECT fingerprint FROM issued_problems WHERE id=$1",
                               recheck["item"]["id"]) == rows[1]["fingerprint"]
    complete = await act(journey, await answer(journey, recheck), "next")
    assert complete["result"]["xp"] == 0
    assert complete["result"]["independent"] == 1
    assert complete["result"]["exam_outcomes"][0]["reason"] == "recheck"
    boot = await read(journey, "bootstrap")
    assert boot["progress"]["exam"]["types"][type_key(family)]["practice"] == 1


def test_tariff_answer_entry_uses_month_sequence_or_integer_count():
    gb = "tariff." + GB_MONTHS_FAMILY.lower()
    count = "tariff." + COUNT_MINUTES_FAMILY.lower()
    assert input_spec(1, {"answer_policy_id": gb})["input"] == "code"
    assert _valid_answer_format("TARIFF", gb, "2 1 3 10")
    assert not _valid_answer_format("TARIFF", gb, "2,13")
    assert input_spec(3, {"answer_policy_id": count})["allow_decimal"] is False
    assert _valid_answer_format("TARIFF", count, "9")
    assert not _valid_answer_format("TARIFF", count, "9,0")
