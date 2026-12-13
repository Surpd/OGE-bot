"""Mathematical practice types for OGE 6–19, independent of mastery skills."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PracticeType:
    id: str
    title: str
    topic_id: str
    family_ids: tuple[str, ...]


def _type(topic: str, suffix: str, title: str, families: str) -> PracticeType:
    number = topic[:5]
    return PracticeType(
        f"{number}_type_{suffix}",
        title,
        topic,
        tuple(f"{number.upper()}-{family}" for family in families.split()),
    )


PRACTICE_TYPES = (
    _type(
        "oge06_topic_fractions",
        "add_subtract",
        "Сумма и разность дробей",
        "F001-ADD F001-SUB",
    ),
    _type(
        "oge06_topic_fractions",
        "multiply_divide",
        "Произведение и частное дробей",
        "F002-MUL F002-DIV",
    ),
    _type(
        "oge06_topic_fractions",
        "reciprocal",
        "Обратная величина суммы или разности дробей",
        "F003-UNIT-SUM",
    ),
    _type(
        "oge06_topic_fractions",
        "parentheses",
        "Действия с дробями и скобками",
        "F011-PARENTHESIZED-FRACTIONS",
    ),
    _type(
        "oge06_topic_fractions",
        "numerator",
        "Числитель дроби с заданным форматом",
        "F008-REDUCED-NUMERATOR F009-PRESCRIBED-NUMERATOR",
    ),
    _type(
        "oge06_topic_decimals",
        "decimal_add",
        "Сумма и разность десятичных дробей",
        "F004-DEC-ADD F004-DEC-SUB",
    ),
    _type(
        "oge06_topic_decimals",
        "decimal_product",
        "Произведение и частное десятичных дробей",
        "F004-DEC-MUL F004-DEC-DIV",
    ),
    _type(
        "oge06_topic_mixed_numbers",
        "mixed_notation",
        "Дроби в разных формах записи",
        "F006-MIXED-MINUS-DECIMAL F010-MIXED-NOTATION",
    ),
    _type(
        "oge07_topic_rationals",
        "interval",
        "Рациональное число и числовой промежуток",
        "C01 C04",
    ),
    _type(
        "oge07_topic_rationals",
        "point_value",
        "Число и точка на координатной прямой",
        "N02 N03 N05",
    ),
    _type("oge07_topic_rationals", "rational_order", "Между какими целыми лежит дробь", "C06"),
    _type(
        "oge07_topic_roots",
        "root_bounds",
        "Квадратные корни в промежутках",
        "C02 C03",
    ),
    _type(
        "oge07_topic_roots", "root_point", "Корень и точка на координатной прямой", "N01 N04"
    ),
    _type("oge08_topic_powers", "same_base", "Произведение и частное степеней", "R01 R03"),
    _type("oge08_topic_powers", "power_of_power", "Степень степени", "R02"),
    _type("oge08_topic_powers", "literal_powers", "Степени со значением переменной", "R10 R11"),
    _type("oge08_topic_radicals", "perfect_square", "Корень из полного квадрата", "R12"),
    _type(
        "oge08_topic_radicals",
        "radical_distribution",
        "Сумма или разность корней, умноженная на корень",
        "R07",
    ),
    _type(
        "oge08_topic_radicals",
        "root_products",
        "Корень из степени, произведения или частного",
        "R04 R05",
    ),
    _type(
        "oge08_topic_radicals",
        "literal_roots",
        "Корень из выражения со степенями переменных",
        "R13",
    ),
    _type(
        "oge08_topic_radicals", "squared_root_term", "Квадрат корневого множителя в дроби", "R09"
    ),
    _type(
        "oge08_topic_radicals", "sum_product", "Сопряжённые множители и квадрат двучлена", "R06 R08"
    ),
    _type(
        "oge09_topic_linear_equations",
        "linear",
        "Линейное уравнение без раскрытия скобок",
        "L1 L2",
    ),
    _type(
        "oge09_topic_linear_equations",
        "linear_brackets",
        "Линейное уравнение со скобками",
        "L3 L4A L4B",
    ),
    _type(
        "oge09_topic_quadratic_equations",
        "quadratic_full",
        "Полное квадратное уравнение",
        "K2 K3",
    ),
    _type(
        "oge09_topic_quadratic_equations",
        "quadratic_product",
        "Нулевое произведение и общий множитель",
        "K5 K1",
    ),
    _type(
        "oge09_topic_quadratic_equations",
        "quadratic_square",
        "Неполное уравнение с квадратом",
        "K6",
    ),
    _type(
        "oge10_topic_classical",
        "classical",
        "Благоприятные и равновозможные исходы",
        "F001-DRAW-CATEGORY",
    ),
    _type(
        "oge10_topic_operations",
        "complement",
        "Дополнение и остаток",
        "F002-COMPLEMENT F008-REMAINDER-CATEGORY",
    ),
    _type(
        "oge10_topic_operations",
        "event_groups",
        "Объединение и пересечение событий",
        "F005-EQUAL-POINTS F005-EULER-COUNTS F007-DISJOINT-UNION-RESIDUAL F009-OVERLAPPING-GROUPS",
    ),
    _type(
        "oge10_topic_frequency", "frequency", "Относительная частота", "F006-EMPIRICAL-FREQUENCY"
    ),
    _type(
        "oge10_topic_models",
        "weighted",
        "Сумма вероятностей исходов",
        "F005-EULER-MASSES F005-WEIGHTED-POINTS",
    ),
    _type(
        "oge10_topic_models",
        "trials",
        "Последовательные испытания",
        "F005-TREE F003-INDEPENDENT-TRIALS",
    ),
    _type(
        "oge11_topic_mixed",
        "mixed_graphs",
        "Сопоставление разных графиков и формул",
        "F01 F02 F07 F10",
    ),
    _type("oge11_topic_linear", "linear_coefficients", "Коэффициенты прямой", "F03 F05 F06"),
    _type("oge11_topic_parabolas", "parabola_coefficients", "Коэффициенты параболы", "F04"),
    _type("oge11_topic_hyperbolas", "hyperbola", "Коэффициент обратной пропорциональности", "F08"),
    _type(
        "oge12_topic_formula_substitution",
        "temperature_forward",
        "Перевод по данной формуле",
        "R003",
    ),
    _type(
        "oge12_topic_formula_substitution",
        "product_formula",
        "Произведение величин по формуле",
        "R012",
    ),
    _type(
        "oge12_topic_formula_substitution",
        "affine_cost",
        "Фиксированная и переменная стоимость",
        "R014",
    ),
    _type(
        "oge12_topic_formula_rearrangement",
        "quadratic_factor",
        "Неизвестный множитель при квадрате",
        "R001 R002",
    ),
    _type(
        "oge12_topic_formula_rearrangement",
        "quadrilateral",
        "Площадь через диагонали и угол",
        "R005",
    ),
    _type(
        "oge12_topic_formula_rearrangement",
        "product_inverse",
        "Выражение множителя из произведения",
        "R011",
    ),
    _type(
        "oge12_topic_formula_substitution",
        "temperature_reverse",
        "Перевод в градусы Цельсия",
        "R004",
    ),
    _type(
        "oge12_topic_formula_rearrangement",
        "square_root",
        "Выражение величины через корень",
        "R010",
    ),
    _type("oge13_topic_linear_inequalities", "linear", "Линейное неравенство", "L01 L02"),
    _type(
        "oge13_topic_quadratic_inequalities",
        "quadratic_incomplete",
        "Неполное квадратное неравенство",
        "Q01 Q02 Q03 Q06",
    ),
    _type("oge13_topic_quadratic_inequalities", "quadratic_factored", "Знак произведения", "Q04"),
    _type(
        "oge13_topic_quadratic_inequalities",
        "quadratic_reverse",
        "Подбор неравенства по числовой прямой",
        "Q05",
    ),
    _type(
        "oge13_topic_quadratic_inequalities",
        "quadratic_full",
        "Полное квадратное неравенство",
        "Q07 Q08 Q09 Q10",
    ),
    _type(
        "oge13_topic_inequality_systems", "system", "Пересечение решений системы", "S01 S02 S03 S04"
    ),
    _type(
        "oge14_topic_arithmetic_progression",
        "arith_term",
        "Член арифметической прогрессии и постоянный прирост",
        "A01 A02 A05 A11",
    ),
    _type(
        "oge14_topic_arithmetic_progression",
        "arith_total",
        "Сумма арифметической прогрессии",
        "A03 A04 A06 A07 A08",
    ),
    _type(
        "oge14_topic_arithmetic_progression",
        "arith_reverse",
        "Восстановление параметра прогрессии",
        "A09 A10",
    ),
    _type(
        "oge14_topic_geometric_progression",
        "geom_term",
        "Член геометрической прогрессии",
        "G01 G02 G03",
    ),
    _type("oge14_topic_geometric_progression", "geom_threshold", "Достижение порога", "G04"),
    _type(
        "oge15_topic_angles_and_lines",
        "angles",
        "Углы треугольника",
        "F01 F02 F03 F04 F05 F09 F10 F18",
    ),
    _type(
        "oge15_topic_angles_and_lines",
        "triangle_centers",
        "Медиана, середина стороны и высота",
        "F06 F07 F08 F23",
    ),
    _type("oge15_topic_similarity", "midline", "Средняя линия треугольника", "F11 F12"),
    _type("oge15_topic_similarity", "similarity", "Пропорции в подобных треугольниках", "F13"),
    _type("oge15_topic_right", "pythagoras", "Теорема Пифагора", "F14"),
    _type("oge15_topic_right", "trigonometry", "Тригонометрические отношения", "F15 F16 F17 F22"),
    _type("oge15_topic_area", "triangle_area", "Площадь треугольника", "F19 F20 F21"),
    _type("oge16_topic_angles", "central", "Центральный и вписанный углы", "A02"),
    _type("oge16_topic_angles", "diameters", "Углы при двух диаметрах", "A01 A03"),
    _type("oge16_topic_angles", "thales", "Вписанный угол и диаметр", "A04 A05"),
    _type("oge16_topic_chords", "legs", "Длины в треугольнике на диаметре", "A06"),
    _type("oge16_topic_chords", "chord", "Перпендикуляр из центра к хорде", "B03"),
    _type("oge16_topic_tangents", "tangent_length", "Длина касательной", "B01"),
    _type("oge16_topic_tangents", "tangent_angle", "Угол между касательными", "B02"),
    _type("oge16_topic_tangents", "power", "Касательная и секущая из одной точки", "B04"),
    _type("oge16_topic_tangents", "arc_angle", "Угол между касательной и хордой", "B05"),
    _type("oge16_topic_incircle", "insquare", "Окружность в квадрате", "C01"),
    _type("oge16_topic_incircle", "height", "Высота описанной трапеции", "C02"),
    _type("oge16_topic_incircle", "inarea", "Площадь по радиусу и полупериметру", "C03"),
    _type(
        "oge16_topic_incircle",
        "inequilateral",
        "Окружность в равностороннем треугольнике",
        "C04",
    ),
    _type("oge16_topic_incircle", "tangent_sums", "Стороны описанного четырёхугольника", "C05"),
    _type("oge16_topic_incircle", "inrhombus", "Окружность в ромбе", "C06"),
    _type("oge16_topic_circumcircle", "cyclic_angles", "Углы вписанного четырёхугольника", "D01"),
    _type(
        "oge16_topic_circumcircle",
        "equilateral",
        "Окружность около равностороннего треугольника",
        "D02",
    ),
    _type("oge16_topic_circumcircle", "square", "Окружность около квадрата", "D03"),
    _type("oge16_topic_circumcircle", "sine", "Радиус по теореме синусов", "D04"),
    _type(
        "oge16_topic_circumcircle",
        "square_center",
        "Центр окружности на стороне квадрата",
        "D05",
    ),
    _type("oge16_topic_circumcircle", "rectangle", "Прямоугольник и диаметр", "D06"),
    _type("oge17_topic_parallelograms", "angles", "Углы параллелограмма", "P06 P02 P04"),
    _type("oge17_topic_parallelograms", "diagonals", "Пересечение диагоналей", "P07"),
    _type("oge17_topic_parallelograms", "base_height", "Основание, высота и площадь", "P01 P05"),
    _type("oge17_topic_parallelograms", "parts", "Площади частей параллелограмма", "P03"),
    _type("oge17_topic_rhombi", "rhombus_angles", "Углы ромба и их биссектрисы", "R02 R03 R05 R06"),
    _type("oge17_topic_rhombi", "rhombus_height", "Высота ромба", "R04"),
    _type("oge17_topic_rectangles", "angle_diagonals", "Углы между диагоналями и сторонами", "E01"),
    _type(
        "oge17_topic_rectangles",
        "half_diagonal",
        "Пересечение диагоналей прямоугольника",
        "E03",
    ),
    _type("oge17_topic_rectangles", "square_diagonal", "Диагональ квадрата", "E02"),
    _type(
        "oge17_topic_trapezoids",
        "trapezoid_angles",
        "Углы при основаниях и боковых сторонах",
        "T02 T07 T08",
    ),
    _type(
        "oge17_topic_trapezoids",
        "trapezoid_diagonal",
        "Угол трапеции по диагонали",
        "T01 T09 T10",
    ),
    _type("oge17_topic_trapezoids", "midline", "Средняя линия и основания", "T04 T05"),
    _type("oge17_topic_trapezoids", "area", "Площадь трапеции", "T06"),
    _type(
        "oge17_topic_trapezoids",
        "trapezoid_45",
        "Основания и высота при угле 45°",
        "T03",
    ),
    _type("oge18_topic_distances", "distance", "Расстояние между точками", "D05"),
    _type("oge18_topic_distances", "point_line", "Расстояние от точки до прямой", "D06"),
    _type("oge18_topic_elements", "leg", "Катеты прямоугольного треугольника", "L02"),
    _type("oge18_topic_elements", "diagonal", "Диагонали ромба", "L01"),
    _type("oge18_topic_elements", "median", "Медиана к гипотенузе", "H01"),
    _type("oge18_topic_elements", "midline", "Средняя линия треугольника и трапеции", "M01 M02"),
    _type("oge18_topic_elements", "altitude", "Высота параллелограмма", "H02"),
    _type("oge18_topic_areas", "triangle", "Площадь треугольника", "A03"),
    _type("oge18_topic_areas", "parallel_area", "Площадь параллелограмма и ромба", "A04 A05"),
    _type("oge18_topic_areas", "trapezoid_area", "Площадь трапеции", "A01"),
    _type("oge18_topic_areas", "composite", "Площадь составной фигуры", "A06 A07"),
    _type("oge18_topic_areas", "ratio", "Отношение площадей кругов", "C01"),
    _type("oge19_geometry_statements", "all", "Все темы", "MIXED"),
    _type("oge19_geometry_statements", "triangles", "Треугольники", "TRIANGLES"),
    _type("oge19_geometry_statements", "quadrilaterals", "Четырёхугольники", "QUADRILATERALS"),
    _type("oge19_geometry_statements", "circles", "Окружности", "CIRCLES"),
    _type("oge19_geometry_statements", "lines", "Прямые и углы", "LINES-ANGLES"),
    _type("oge19_geometry_statements", "areas", "Площади и метрические свойства", "AREAS-METRICS"),
)
TYPES_BY_ID = {entry.id: entry for entry in PRACTICE_TYPES}
TYPES_BY_FAMILY = {family: entry for entry in PRACTICE_TYPES for family in entry.family_ids}


def types_for_number(number: int) -> tuple[PracticeType, ...]:
    return tuple(entry for entry in PRACTICE_TYPES if entry.id.startswith(f"oge{number:02d}_"))

def practice_topic_id(family: str, skill_topic: str) -> str:
    content_type = TYPES_BY_FAMILY.get(family)
    return content_type.topic_id if content_type else skill_topic
