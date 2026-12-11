from types import SimpleNamespace

from app.adaptive.practice import confirmed_versions, practice_versions
from app.bot.adaptive import catalog, generate
from app.bot.mixed_training import _is_correct
from app.math.oge19 import (
    GENERATOR_VERSION,
    PRACTICE_GENERATOR_VERSION,
    check_answer,
)
from app.math.oge19 import (
    generate as build_triple,
)
from app.math.oge19_scheduler import build_task19_candidate_batch
from app.math.practice_variants import authored_snapshot, authored_versions


def test_practice_versions_preserve_default_exam_and_avoid_exact_repetition():
    available = catalog()
    versions = authored_versions(available)
    for family, version in versions.items():
        first = authored_snapshot(family, 360, version, [])
        assert first and first["generator_version"] == version
        alternative = authored_snapshot(family, 360, version, [str(first["fingerprint"])])
        assert alternative and alternative["fingerprint"] != first["fingerprint"]
        assert _is_correct(available[family], first, str(first["correct_answer"]))
        default = generate(family, [])
        assert default and default["generator_version"] != version


def test_oge19_more_reviewed_triples_without_changing_truth_or_exam_default():
    versions = (GENERATOR_VERSION, PRACTICE_GENERATOR_VERSION)
    distinct = {version: set() for version in versions}
    for seed in range(120):
        for version in versions:
            task = build_triple(seed, generator_version=version, theme="mixed")
            distinct[version].add(frozenset(item.proposition_id for item in task.statements))
            assert check_answer(task.snapshot(), task.answer_mask)
    assert len(distinct[PRACTICE_GENERATOR_VERSION]) > len(distinct[GENERATOR_VERSION])

    family = ("OGE19-MIXED",)
    keys = set()
    for seed in range(4):
        (snapshot,) = build_task19_candidate_batch(
            {}, seed, enabled_families=family, generator_version=PRACTICE_GENERATOR_VERSION,
        )
        expected_false = seed >= 2
        expected_count = 1 + seed % 2
        keys.add((snapshot["question_kind"], len(snapshot["correct_answer"])))
        assert len(snapshot["correct_answer"]) == expected_count
        assert snapshot["question_kind"] == ("find_false" if expected_false else "find_true")
        assert check_answer(snapshot, snapshot["correct_answer"])
    assert len(keys) == 4



def test_new_verified_defaults_preserve_existing_opt_in_versions(monkeypatch):
    families = {"OGE06-F001-ADD": 6, "OGE07-C04": 7, "OGE09-K3": 9}
    verified = confirmed_versions(families)
    authored = authored_versions(families)
    assert verified.keys() == authored.keys() == families.keys()
    assert all(verified[family] != authored[family] for family in families)
    settings = SimpleNamespace(oge_practice_variants_enabled=False)
    monkeypatch.setattr("app.adaptive.practice.get_settings", lambda: settings)
    assert practice_versions(families) == verified
    settings.oge_practice_variants_enabled = True
    assert practice_versions(families) == authored
