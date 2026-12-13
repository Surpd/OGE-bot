"""Run once, before serving a disposable acceptance database. Never imported by the app."""

from importlib import import_module
from importlib.util import find_spec

from app.adaptive import content_types as types
from app.adaptive import gap_practice as trial
from app.adaptive.taxonomy import load_taxonomy
from app.math import practice_variants
from app.math.scenarios.stories.TARIFF import SINGLE_FAMILY_POSITIONS


def install() -> None:
    from app.bot.adaptive import catalog
    from app.bot.scenario_training import PUBLIC_FAMILIES, public_registry

    progress = None
    if find_spec("app.adaptive.exam_progress"):
        progress = import_module("app.adaptive.exam_progress")
        if "source_id" not in progress.Observation.__dataclass_fields__:
            raise RuntimeError("Apply reports/gap-practice/compat145.patch to the trial merge")
    if trial.PROJECTIONS.id in types.TYPES_BY_ID:
        raise RuntimeError("The closed catalogue is already installed")
    types.PRACTICE_TYPES = trial.expanded_types(types.PRACTICE_TYPES)
    for entry in (*types.PRACTICE_TYPES, trial.MONTHS):
        types.TYPES_BY_ID[entry.id] = entry
        for family in entry.family_ids:
            types.TYPES_BY_FAMILY[family] = entry
    for family, number in trial.NUMBERS.items():
        if number in (9, 17):
            item = load_taxonomy().practice_family(family)
            assert item is not None
            practice_variants._VERIFIED_VARIANTS[family] = (
                item.generator_version, trial.candidates,
            )
    PUBLIC_FAMILIES["TARIFF"] |= frozenset(SINGLE_FAMILY_POSITIONS)
    public_registry.cache_clear()
    catalog.cache_clear()
    if progress is not None:
        progress.ACTION.update(trial.ACTIONS)
