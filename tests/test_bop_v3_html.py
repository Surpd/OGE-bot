from dataclasses import replace
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def experiment(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    return import_module("bop_v3_html")


async def test_experiment_preserves_catalogue_and_keyboard_contract(experiment):
    content, keyboards = await experiment.inputs()
    assert content["catalogue"].count("<li>") == 14
    assert "№1–5" in content["catalogue"]
    assert "Геометрические утверждения" in content["catalogue"]
    assert "Числа и координатная прямая" in content["catalogue"]
    assert "Фигуры на клетчатой сетке" in content["catalogue"]
    assert "№19" in [label for row in keyboards["catalogue"] for label in row]
    assert all("<button" not in html for html in content.values())
    assert "<blockquote" not in content["catalogue"] and "<img" in content["catalogue"]
    assert 'stroke-dasharray="60 100"' in content["progress"]
    assert "Пока нет ответов" in content["progress-empty"]
    assert 'class="arc"' not in content["progress-empty"]
    assert "Без подсказок и разборов" in content["result-perfect"]


async def test_data_and_reaction_are_escaped_before_rasterization(experiment):
    scenes = await experiment.pilot.scenes()
    hard, _ = scenes["H"]
    selected, _ = experiment.pilot.variants("H", hard)
    markup = '<img src="https://example.invalid">'
    hostile = replace(selected, title=markup, note=markup,
                      voice=replace(selected.voice, text=markup))
    html = experiment.ui.document(markup, experiment.ui.result_card(hostile))
    assert markup not in html
    assert html.count("&lt;img src=&quot;https://example.invalid&quot;&gt;") == 4
    assert "default-src 'none'" in html
    with pytest.raises(ValueError, match="Invalid pose"):
        experiment.ui.figure(replace(selected, pose="../outside"))
