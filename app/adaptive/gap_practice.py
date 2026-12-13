"""Released additions to exam practice. Keep the existing key for both tariff scales."""

from app.adaptive.content_types import PracticeType

MONTHS = PracticeType(
    "TARIFF-F01-MONTHS-MINUTES", "Месяцы по расходу минут или интернета", "TARIFF",
    ("TARIFF-F01-MONTHS-MINUTES", "TARIFF-F02-MONTHS-GB"),
)
ACTIONS = {
    "OGE09-K5": "Приравнять готовые множители к нулю",
    "OGE09-K1": "Вынести x за скобки",
    "OGE17-R05": "Найти острый угол по перпендикуляру",
    "OGE17-R06": "Выбрать большую диагональ и найти угол с высотой",
    "OGE17-P04": "Биссектриса и параллельные стороны",
    "OGE17-T01": "Сложить части угла",
    "OGE17-T09": "Биссектриса и сумма углов треугольника",
    "OGE17-T10": "Восстановить угол по разности",
    "OGE17-T03": "Найти основание по высоте",
}
DIAGONAL_ACTION = "Найти высоту по диагонали под углом 45°"
