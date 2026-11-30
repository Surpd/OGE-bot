"""Render review-only Pillow studies for the student navigation and error replay."""

from pathlib import Path

from matplotlib import get_data_path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
ART = ROOT / "art/prepared"
OUT = ROOT / "png"
PAPER = "#F8F6EE"
INK = "#18232B"
TEAL = "#174C45"
MUTED = "#435D53"
RULE = "#C8D1C5"
FONT_ROOT = Path(get_data_path()) / "fonts/ttf"

MENU_STATES = {
    "menu": ("Главное меню", "Математика для ОГЭ", "Ну что, погнали?"),
    "resume": ("Главное меню", "Математика для ОГЭ", "Продолжаем?"),
    "trainings": ("Тренировки", "Выбери направление", ""),
}


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONT_ROOT / name), size)


def intersects(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


class Plate:
    def __init__(self, height):
        self.image = Image.new("RGB", (1200, height), PAPER)
        self.draw = ImageDraw.Draw(self.image)
        self.copy = []
        self.illustrations = []

    def text(self, x, y, value, size, *, bold=False, color=INK):
        face = font(size, bold)
        for line in value.splitlines():
            at = (x, y)
            self.copy.append(self.draw.textbbox(at, line, font=face, anchor="lt"))
            self.draw.text(at, line, fill=color, font=face, anchor="lt")
            y += size

    def art(self, key, slot, *, pin="right"):
        left, top, right, bottom = slot
        with Image.open(ART / f"{key}.png") as source:
            source.thumbnail((right - left, bottom - top), Image.Resampling.LANCZOS)
            x = right - source.width if pin == "right" else left
            y = bottom - source.height
            self.image.paste(source, (x, y), source)
            self.illustrations.append((x, y, x + source.width, y + source.height))
        return self.illustrations[-1]

    def save(self, name):
        regions = self.copy + self.illustrations
        assert all(0 <= left < right <= self.image.width and 0 <= top < bottom <= self.image.height
                   for left, top, right, bottom in regions), (name, regions)
        assert all(not intersects(a, b) for i, a in enumerate(regions)
                   for b in regions[i + 1:]), (name, regions)
        self.image.save(OUT / f"{name}.png", optimize=True)


def invitation(state):
    title, lead, line = MENU_STATES[state]
    base = 516 if line else 414
    p = Plate(base + 34)
    p.draw.rectangle((0, 0, 1200, 11), fill="#EBAC56")
    p.text(64, 54, "bop Math", 41, bold=True)
    p.text(61, 135, title.replace("Главное меню", "Главное\nменю"), 94, bold=True)
    p.text(65, 346 if state != "trainings" else 264, lead, 39, color=MUTED)
    p.art("A1", (624 if line else 728, 26, 1150, base))
    p.draw.line((64, base, 1150, base), fill=RULE, width=3)
    if line:
        p.draw.rounded_rectangle((64, 414, 479, 488), radius=24, fill="#E9ECE2")
        p.text(87, 431, line, 37, bold=True, color=TEAL)
    return p


def editorial(state):
    title, lead, line = MENU_STATES[state]
    p = Plate(396)
    p.text(62, 44, "bop Math", 38, bold=True)
    p.draw.line((62, 108, 1138, 108), fill=TEAL, width=3)
    p.text(61, 142, title, 78, bold=True)
    p.text(64, 237, lead, 36, color=MUTED)
    slot = (865, 114, 1123, 363)
    p.art("A2", slot)
    p.draw.line((62, 363, 1138, 363), fill=RULE, width=3)
    if line:
        p.draw.line((65, 305, 111, 305), fill="#C77929", width=4)
        p.text(130, 288, line, 37, bold=True, color=TEAL)
    return p


def game_edge(state):
    title, lead, line = MENU_STATES[state]
    height = 474 if line else 402
    p = Plate(height)
    p.draw.rectangle((0, 0, 1128, height), fill="#E7EEE3")
    p.draw.rectangle((1128, 0, 1200, height), fill="#D5E1D1")
    p.text(63, 45, "bop Math", 41, bold=True, color=TEAL)
    p.text(61, 134, title, 84, bold=True)
    p.text(64, 246, lead, 38, color=MUTED)
    p.draw.line((64, 320, 766, 320), fill="#A6B8A7", width=3)
    p.draw.line((1128, 0, 1128, height), fill=TEAL, width=3)
    p.art("B2", (822, 17, 1158, height))
    if line:
        p.draw.rounded_rectangle((64, 353, 525, 427), radius=23, fill=PAPER)
        p.draw.polygon([(525, 371), (550, 386), (525, 400)], fill=PAPER)
        p.text(87, 370, line, 37, bold=True, color=TEAL)
    return p


STORIES = (
    ("Шины", "Размеры колёс"), ("Бумага", "Форматы листов"),
    ("Печи", "Размеры и цены"), ("Тарифы", "Минуты и оплата"),
    ("Участки", "План участка"), ("Квартиры", "План квартиры"),
)


def motif(d, x, y, n):
    def line(points):
        d.line([(x + a, y + b) for a, b in points], fill=TEAL, width=4, joint="curve")

    def box(rect):
        a, b, c, e = rect
        d.rectangle((x + a, y + b, x + c, y + e), outline=TEAL, width=4)

    if n == 0:
        for i in (0, 12):
            d.ellipse((x + 6 + i, y + 6 + i, x + 66 - i, y + 66 - i), outline=TEAL, width=4)
        line(((36, 23), (36, 48)))
        line(((24, 36), (48, 36)))
    elif n == 1:
        box((8, 8, 47, 55))
        d.rectangle((x + 24, y + 22, x + 63, y + 67), fill="#E4EBDD")
        box((24, 22, 63, 67))
        line(((33, 36), (54, 36)))
        line(((33, 47), (54, 47)))
    elif n == 2:
        box((11, 20, 62, 63))
        box((22, 29, 51, 49))
        line(((47, 20), (47, 9), (59, 9), (59, 20)))
        line(((17, 64), (17, 68)))
        line(((55, 64), (55, 68)))
    elif n == 3:
        line(((11, 12), (11, 61), (65, 61)))
        line(((19, 52), (30, 52), (30, 42), (46, 42), (46, 30), (61, 20)))
        d.ellipse((x + 58, y + 17, x + 65, y + 24), fill=TEAL)
    elif n == 4:
        line(((11, 61), (11, 10), (63, 10), (63, 47), (52, 61), (11, 61)))
        box((24, 23, 47, 40))
        line(((34, 40), (34, 55)))
    else:
        box((10, 11, 63, 62))
        line(((37, 12), (37, 34), (63, 34)))
        line(((10, 42), (25, 42), (25, 62)))
        line(((49, 49), (49, 62)))


def story():
    p = Plate(737)
    p.text(61, 41, "bop Math", 38, bold=True)
    p.text(61, 108, "Выбери сюжет", 74, bold=True)
    p.text(63, 192, "Практические задания · №1–5", 36, color=MUTED)
    p.art("B1", (946, 43, 1138, 231))
    for n, (title, detail) in enumerate(STORIES):
        x = 62 + n % 2 * 548
        y = 252 + n // 2 * 144
        p.draw.line((x, y, x + 515, y), fill=RULE, width=3)
        p.draw.rounded_rectangle((x, y + 25, x + 99, y + 124), radius=14, fill="#E4EBDD")
        motif(p.draw, x + 13, y + 38, n)
        p.text(x + 124, y + 30, title, 44, bold=True)
        p.text(x + 124, y + 88, detail, 34, color=MUTED)
    p.save("S-A")


def error_review():
    p = Plate(468)
    p.text(62, 40, "bop Math", 37, bold=True)
    p.text(61, 106, "Работа над ошибками", 67, bold=True)
    p.text(64, 181, "Учебный повтор · №18", 37, color=MUTED)
    p.draw.line((63, 242, 1137, 242), fill=RULE, width=3)
    p.art("D1", (65, 255, 292, 450), pin="left")
    p.text(310, 285, "Ошибка исправлена\nв учебном повторе", 50, bold=True, color=TEAL)
    p.save("E-A")


def main():
    OUT.mkdir(exist_ok=True)
    for key, builder in (("A", invitation), ("B", editorial), ("C", game_edge)):
        for state in MENU_STATES:
            builder(state).save(f"M-{key}-{state}")
    story()
    error_review()


if __name__ == "__main__":
    main()
