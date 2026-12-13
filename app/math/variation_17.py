"""Learner-visible variation for quadrilaterals; lengths alone do not define a form."""

from collections.abc import Mapping
from typing import Any


def axes(family: str, snapshot: Mapping[str, Any]) -> dict[str, str]:
    p = snapshot.get("exact_model", {}).get("parameters", {})
    condition = str(snapshot.get("condition", ""))
    if family in {"OGE17-P06", "OGE17-R02", "OGE17-T07", "OGE17-T08"}:
        return {"Искомый угол": "меньший" if "меньший" in condition else "больший"}
    if family == "OGE17-R03":
        return {
            "Как задан искомый угол": "сторона и меньшая диагональ"
            if "меньшей диагональю" in condition
            else "по названиям вершин"
        }
    if family == "OGE17-P02":
        return {
            "Искомый угол": "меньший" if "меньший" in condition else "больший",
            "Диагональ делит угол": "тупой" if p.get("mode") == 2 else "острый",
        }
    if family == "OGE17-T01":
        return {
            "Искомый угол": "тупой при меньшем основании"
            if p.get("mode") == 1
            else "угол при большем основании"
        }
    if family == "OGE17-T03":
        return {"Угол 45°": "при основании" if "height" in p else "с диагональю"}
    if family == "OGE17-T05":
        known = p.get("known")
        if known is None:
            return {"Искомая величина": "средняя линия"}
        return {
            "Искомая величина": "большее основание"
            if known == p.get("upper")
            else "меньшее основание"
        }
    if family == "OGE17-E01":
        return {
            "Данный угол с диагональю": "меньше 45°" if p.get("angle", 45) < 45 else "больше 45°"
        }
    lengths = {
        "OGE17-E03": ("twice_bo", "Дана половина диагонали", "целая", "дробная"),
        "OGE17-P07": ("bd", "Искомая половина диагонали", "целая", "дробная"),
        "OGE17-T04": ("lower", "Искомая половина основания", "целая", "дробная"),
    }
    if family in lengths:
        key, axis, even, odd = lengths[family]
        value = p.get(key)
        if isinstance(value, int):
            return {axis: odd if value % 2 else even}
    if family == "OGE17-T06":
        return {
            "Полусумма оснований": "целая"
            if (p.get("upper", 0) + p.get("lower", 0)) % 2 == 0
            else "дробная"
        }
    return {}
