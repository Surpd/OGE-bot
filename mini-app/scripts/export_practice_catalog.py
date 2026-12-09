"""Export the bot's catalog without exposing task conditions or learner data.

Run from the repository root with PYTHONUTF8=1:
python -m mini-app.scripts.export_practice_catalog
"""
import json
from pathlib import Path

from app.adaptive.skills import title, written
from app.bot.scenario_training import public_registry
from app.bot.trainings import PART2_TRAININGS, TRAININGS
from app.persistence.rotation_history import enabled

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / "atlas"
DESTINATION = ROOT / "mini-app/src/next/practice-catalog.json"

STORIES = {
    "TYRES": "Шины",
    "FLAT": "Квартиры",
    "TARIFF": "Тарифы",
    "PAPER": "Бумага",
    "GARDEN": "Участки",
    "STOVE": "Печи",
    "ROUTE": "Маршруты",
}

UNPUBLISHED_TITLES = {
    "FLAT-04-COMPOSITE-PERCENT": "Доля площади составной фигуры",
    "FLAT-ALT-TOPOLOGY": "Расположение комнат на другом плане",
    "FLAT-02-CUTTING-WASTE": "Расход материала с учётом обрезков",
    "GARDEN-03-AREA-BUILDING": "Площадь постройки",
    "GARDEN-05-DISTANCE-ORTHOGONAL": "Расстояние по дорожкам",
    "GARDEN-06-DISTANCE-DIAGONAL": "Расстояние по диагонали",
    "GARDEN-08-PERCENT-GREENHOUSE": "Доля площади теплицы",
    "GARDEN-10-PAINT-CHEAPEST": "Выбор выгодной покупки краски",
    "GARDEN-11-OPEN-SOIL": "Площадь открытого грунта",
    "GARDEN-12-PERCENT-AREA-DIFF": "Процентная разница площадей",
    "PAPER-F05": "Отношение площадей листов",
    "PAPER-F08": "Площадь листа",
    "PAPER-F09": "Масса листа",
    "ROUTE-F01-GRID-MATCH": "Населённые пункты на схеме",
    "ROUTE-F03-ROAD-SUM": "Длина пути по дорогам",
    "ROUTE-F05-PYTHAGORAS": "Прямое расстояние между пунктами",
    "ROUTE-F06-HIGHWAY-TIME": "Время движения по шоссе",
    "ROUTE-F09-SHOPPING-MIN": "Выбор выгодной покупки по маршруту",
    "TARIFF-F02-MONTHS-GB": "Месяцы и расход интернета",
    "TARIFF-F03-TRENDS": "Чтение изменений на графике",
    "TARIFF-F06-COUNT-ONE-LIMIT": "Число месяцев с превышением одного лимита",
    "TARIFF-F07-COUNT-BOTH-LIMITS": "Число месяцев с превышением двух лимитов",
    "TARIFF-F08-COUNT-BASE-PRICE": "Число месяцев с базовой платой",
    "TARIFF-F10-PERCENT-TRAFFIC": "Изменение интернет-трафика в процентах",
    "TARIFF-F11-ANNUAL-SWITCH": "Годовые расходы при смене тарифа",
    "TARIFF-F13-SMARTPHONE-CREDIT": "Покупка смартфона в кредит",
    "TARIFF-F14-LEGACY-STANDALONE": "Отдельная задача на тариф",
    "TARIFF-F15-SMS-MONTHLY-OVERAGE": "Доплата за SMS",
    "TYRES-DIAMETER-DELTA": "Изменение диаметра колеса",
    "OGE07-C05": "Другой формат выбора на числовой прямой",
    "OGE07-N02": "Координата точки по рисунку",
    "OGE07-N03": "Сопоставление чисел и точек",
    "OGE07-N05": "Сравнение координат",
    "OGE07-N06": "Числа на координатной прямой",
    "OGE07-I01": "Сравнение чисел",
    "OGE07-I02": "Упорядочивание чисел",
    "OGE07-I03": "Верные числовые утверждения",
    "OGE07-I04": "Сравнение числовых выражений",
    "OGE07-HISTORICAL": "Архивный формат числовой прямой",
    "OGE08-R07": "Умножение суммы корней на корень",
    "OGE08-R10": "Степени с буквенным основанием",
    "OGE08-R11": "Степени с двумя переменными",
    "OGE08-R12": "Квадратный корень из квадрата двучлена",
    "OGE08-R13": "Подстановка под квадратным корнем",
    "OGE08-R14": "Корни с буквенными выражениями",
    "OGE08-R15": "Выбор верного преобразования",
    "OGE08-R16": "Освобождение от иррациональности в знаменателе",
    "OGE08-R17": "Преобразование рациональных выражений",
}


def entry(key, available, **fields):
    return dict(id=key, title=UNPUBLISHED_TITLES.get(key) or title(key),
                available=available, **fields)


def make_catalog():
    registry = public_registry()
    stories = [
        dict(id=code, title=name, families=[
            entry(row.family_id, row.enabled, number=row.position)
            for row in registry.adapter(code).family_registry
        ])
        for code, name in STORIES.items()
    ]
    numbers = []
    for training in TRAININGS:
        n = training.number
        public = enabled(n)
        path = next(ATLAS.glob(f"oge{n:02d}_reference_structures.json"), None)
        source = json.loads((path or ATLAS / f"oge{n}_reference_structures.json")
                            .read_text(encoding="utf-8"))
        rows = [*source.get("families", []), *source.get("structures", []),
                *source.get("enabled", []), *source.get("backlog", [])]
        researched = [
            row.get("family_id", row.get("generator_id", row.get("id"))) for row in rows
        ]
        candidates = [i for i in researched if i and i.startswith(f"OGE{n:02d}-")]
        ids = dict.fromkeys(public if n == 6 else [*public, *candidates])
        numbers.append(dict(number=n, title=training.title, families=[
            entry(key, key in public) for key in ids
        ]))
    approved = json.loads((ATLAS / "part2/reviewed_versions.json").read_text(encoding="utf-8"))
    demo_cards = {
        row["atlasId"]: row["id"] for row in json.loads(
            (ROOT / "mini-app/src/written-bank.json").read_text(encoding="utf-8"))
    }
    for training in PART2_TRAININGS:
        numbers.append(dict(number=training.number, title=training.title, families=[
            entry(subtype_id, any(i in approved for i in row["card_ids"]),
                  group=row["family_title"], ids=[demo_cards[i] for i in row["card_ids"]
                                                 if i in demo_cards])
            for subtype_id, row in written().items() if row["number"] == training.number
        ]))
    return dict(numbers=numbers, stories=stories)


if __name__ == "__main__":
    DESTINATION.write_text(
        json.dumps(make_catalog(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
