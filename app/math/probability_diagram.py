"""Version 1 diagrams for the saved №10 probability model."""

from collections.abc import Mapping
from fractions import Fraction
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from app.math.probability import (
    DIAGRAM_GENERATOR_VERSION,
    EQUAL_POINTS,
    EULER_COUNTS,
    GRAPH_FAMILIES,
    PROBABILITY_TREE,
    WEIGHTED_POINTS,
    generate,
)


def render_snapshot(snapshot: Mapping[str, object]) -> bytes:
    family, seed = snapshot.get("family_id"), snapshot.get("seed")
    if family not in GRAPH_FAMILIES or not isinstance(family, str) or type(seed) is not int:
        raise ValueError("Missing diagram identity")
    problem = generate(family, seed, str(snapshot.get("generator_version")))
    expected = problem.to_snapshot()
    fields: tuple[str, ...] = (
        "diagram_version", "diagram", "condition", "correct_answer", "fingerprint",
    )
    if problem.generator_version == DIAGRAM_GENERATOR_VERSION:
        fields += ("event",)
    for key in fields:
        if snapshot.get(key) != expected[key]:
            raise ValueError("Inconsistent saved probability diagram")
    image = Image.new("RGB", (720, 420 if family == PROBABILITY_TREE else 320), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("DejaVuSans.ttf", 35)

    def label(x: int, y: int, text: str) -> None:
        draw.text(
            (x, y),
            text,
            anchor="mm",
            font=font,
            fill="#152637",
            stroke_width=2,
            stroke_fill="white",
        )

    if family == PROBABILITY_TREE:
        _draw_tree(draw, problem.diagram)
    else:
        draw.rectangle((8, 8, 712, 312), outline="#44586b", width=3)
        for x in (72, 271):
            draw.ellipse((x, 78, x + 376, 273), outline="#254968", width=4)
        label(95, 61, "A")
        label(625, 61, "B")
        if family == EQUAL_POINTS:
            regions = (
                (
                    (150, 145),
                    (220, 198),
                    (135, 189),
                    (200, 126),
                    (242, 160),
                    (180, 170),
                    (188, 221),
                ),
                (
                    (360, 153),
                    (335, 190),
                    (390, 174),
                    (367, 212),
                    (328, 159),
                    (380, 134),
                    (355, 183),
                ),
                (
                    (516, 158),
                    (558, 196),
                    (485, 130),
                    (488, 197),
                    (570, 149),
                    (535, 221),
                    (540, 173),
                ),
                ((360, 42), (148, 286), (550, 55), (655, 278), (230, 48), (56, 135), (433, 289)),
            )
            for points, count in zip(regions, problem.diagram, strict=True):
                for x, y in points[:count]:
                    draw.ellipse((x - 7, y - 7, x + 7, y + 7), fill="#182b36")
        else:
            positions: tuple[tuple[int, int], ...] = ((186, 178), (360, 178), (537, 178), (180, 45))
            if family == WEIGHTED_POINTS:
                positions = (
                    (178, 136),
                    (178, 213),
                    (360, 145),
                    (360, 213),
                    (539, 136),
                    (539, 213),
                    (360, 40),
                    (505, 290),
                )
            for (x, y), value in zip(positions, problem.diagram, strict=True):
                text = str(value) if family == EULER_COUNTS else problem_decimal(value)
                if family == WEIGHTED_POINTS:
                    draw.ellipse((x - 43, y - 5, x - 33, y + 5), fill="#152637")
                    x += 10
                label(x, y, text)
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def _draw_tree(draw: ImageDraw.ImageDraw, values: tuple[int, ...]) -> None:
    a, left, right = values
    ink = "#152637"
    event_font = ImageFont.truetype("DejaVuSans-Bold.ttf", 50)
    branch_font = ImageFont.truetype("DejaVuSans.ttf", 42)
    nodes = ((360, 43), (182, 183), (538, 183), (86, 365), (270, 365), (450, 365), (634, 365))
    edges = (
        (0, 1, a),
        (0, 2, 10 - a),
        (1, 3, left),
        (1, 4, 10 - left),
        (2, 5, right),
        (2, 6, 10 - right),
    )
    for parent, child, chance in edges:
        x0, y0 = nodes[parent]
        x1, y1 = nodes[child]
        # The line stops at the event labels. A white gap frames the number
        # on its own branch and leaves both adjacent branches unobstructed.
        draw.line((x0, y0, x1, y1), fill="#314758", width=4)
        x, y = (x0 + x1) // 2, (y0 + y1) // 2
        text = f"0,{chance}"
        bounds = draw.textbbox((x, y), text, font=branch_font, anchor="mm")
        left_edge, top, right_edge, bottom = bounds
        draw.rectangle((left_edge - 9, top - 7, right_edge + 9, bottom + 7), fill="white")
        draw.text((x, y), text, fill=ink, font=branch_font, anchor="mm")

    for (x, y), (name, complement) in zip(
        nodes,
        (
            ("S", False),
            ("A", False),
            ("A", True),
            ("B", False),
            ("B", True),
            ("B", False),
            ("B", True),
        ),
        strict=True,
    ):
        left_edge, top, right_edge, bottom = draw.textbbox(
            (x, y), name, font=event_font, anchor="mm"
        )
        draw.rectangle((left_edge - 12, top - 15, right_edge + 12, bottom + 10), fill="white")
        draw.text((x, y), name, fill=ink, font=event_font, anchor="mm")
        if complement:
            draw.rectangle((left_edge, top - 10, right_edge, top - 5), fill=ink)


def problem_decimal(hundredths: int) -> str:
    from app.math.probability import ANSWER_POLICY

    return ANSWER_POLICY.format(Fraction(hundredths, 100)).replace(".", ",")
