"""Reproduce the statistics and results studies without changing production rendering."""

from __future__ import annotations

import argparse
import json
from functools import lru_cache
from pathlib import Path

from matplotlib import get_data_path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
CURRENT = OUT.parent / "bop-student-gallery"
ART = ROOT / "app" / "bot" / "visual_assets" / "bop"
FONTS = Path(get_data_path()) / "fonts" / "ttf"
WIDTH, PAD, RIGHT = 1200, 54, 1146
PAPER, INK, MUTED = "#F8F6EE", "#18232B", "#4E6058"
TEAL, LINE, SAGE = "#174C45", "#CAD1C6", "#E6EBDE"
WARN = "#80472D"
RESULT_COLORS = (TEAL, "#82A48A", "#AD5741", "#89948D")


@lru_cache(maxsize=48)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    suffix = "-Bold" if bold else ""
    return ImageFont.truetype(str(FONTS / f"DejaVuSans{suffix}.ttf"), size)


class Study:
    def __init__(self, label: str) -> None:
        self.image = Image.new("RGB", (WIDTH, 2300), PAPER)
        self.draw = ImageDraw.Draw(self.image)
        self.text(PAD, 31, "bop Math", 44, bold=True)
        self.text(RIGHT, 43, label, 29, fill=MUTED, align="right")
        self.line(99, color=INK, thickness=3)

    def text(self, x, y, value, size, *, bold=False, fill=INK, align="left", limit=None):
        chosen = font(size, bold)
        box = self.draw.textbbox((0, 0), value, font=chosen)
        extent = box[2] - box[0]
        left = x - extent if align == "right" else x - extent / 2 if align == "center" else x
        assert left >= 0 and left + extent <= WIDTH, (value, x, extent)
        assert limit is None or extent <= limit, (value, extent, limit)
        self.draw.text((left - box[0], y - box[1]), value, font=chosen, fill=fill)
        return y + size

    def wrap(self, x, y, value, size, width, *, bold=False, fill=INK, gap=10):
        chosen = font(size, bold)
        words = value.split()
        line = ""
        for word in words:
            trial = f"{line} {word}".strip()
            if line and self.draw.textlength(trial, font=chosen) > width:
                self.text(x, y, line, size, bold=bold, fill=fill, limit=width)
                y += size + gap
                line = word
            else:
                line = trial
        if line:
            self.text(x, y, line, size, bold=bold, fill=fill, limit=width)
            y += size + gap
        return y

    def line(self, y, start=PAD, end=RIGHT, *, color=LINE, thickness=2):
        self.draw.line((start, y, end, y), fill=color, width=thickness)

    def box(self, x, y, w, h, fill, radius=13):
        self.draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill)

    def pose(self, asset, x, y, width, height):
        path = asset if isinstance(asset, Path) else ART / f"{asset}.png"
        with Image.open(path) as source:
            art = source.convert("RGBA")
        art = art.crop(art.getbbox())
        art.thumbnail((width, height), Image.Resampling.LANCZOS)
        self.image.paste(art, (round(x + (width - art.width) / 2), y + height - art.height), art)

    def save(self, key, height):
        assert 0 < height <= self.image.height
        self.image.crop((0, 0, WIDTH, height)).save(OUT / "png" / f"{key}.png", optimize=True)


def heading(card, title, subtitle, y=127):
    card.text(PAD, y, title, 63, bold=True, limit=1092)
    return card.wrap(PAD, y + 78, subtitle, 40, 1092, fill=MUTED) + 9


def type_rows(card, y, entries, *, with_values=False):
    for entry in entries:
        card.line(y)
        if with_values:
            name_left = PAD
            card.text(RIGHT, y + 18, entry["value"].split()[0], 52,
                      bold=True, fill=TEAL, align="right")
            card.text(RIGHT, y + 80, "на 2 балла", 32, fill=MUTED, align="right")
            available = 835
        else:
            name_left = PAD + 70
            card.text(PAD, y + 20, entry["key"], 38, bold=True, fill=TEAL)
            available = RIGHT - name_left
        bottom = card.wrap(name_left, y + 17, entry["label"], 40, available, bold=True, gap=6)
        if with_values:
            y = max(y + 127, bottom + 16)
        else:
            color = {"warn": WARN, "good": TEAL}.get(entry["tone"], MUTED)
            bottom = card.wrap(name_left, bottom + 3, entry["detail"], 36, available,
                               fill=color, gap=5)
            y = bottom + 14
    return y


def number_study(key, case, analyst, direction="A", mark=None):
    data = case["projection"]
    card = Study("ПРОГРЕСС ПО НОМЕРУ")
    y = heading(card, "№18 · Прогресс", data["subtitle"])
    correct, rate = (item["value"] for item in data["metrics"][:2])
    family_rows = next((s["entries"] for s in data["sections"] if s["title"] == "Типы задач"), [])
    details = next((s["entries"] for s in data["sections"] if s["title"] == "Верные ответы"), [])

    if not details:
        card.line(y)
        card.pose(analyst, 825, y + 24, 302, 220)
        card.text(PAD, y + 38, "Пока нет ответов", 58, bold=True)
        card.wrap(PAD, y + 122, data["hint"], 40, 690, fill=MUTED)
        card.text(PAD, y + 244, data["note"], 36, fill=MUTED)
        return card.save(key, y + 320)

    first, second = data["note"].splitlines()
    if direction == "A":
        card.line(y)
        card.pose(analyst, 853, y + 7, 279, 187)
        card.text(PAD, y + 15, correct, 105, bold=True, fill=TEAL)
        card.text(PAD, y + 129, "верных ответов", 38)
        card.text(530, y + 32, rate, 72, bold=True, fill=TEAL)
        card.text(530, y + 117, "успешность", 36, fill=MUTED)
        y += 194
        card.line(y)
    else:
        card.box(PAD, y, 1092, 204, SAGE, radius=17)
        card.pose(analyst, 911, y + 22, 214, 178)
        card.text(83, y + 22, rate, 103, bold=True, fill=TEAL)
        card.text(85, y + 133, "успешность", 37, fill=TEAL)
        card.text(513, y + 30, correct, 66, bold=True)
        card.text(513, y + 116, "верных ответов", 37)
        bar = card.draw.rounded_rectangle
        part = round(int(rate.removesuffix("%")) * 285 / 100)
        bar((514, y + 162, 799, y + 177), radius=8, fill="#C0CEC2")
        bar((514, y + 162, 514 + part, y + 177), radius=8, fill=TEAL)
        y += 204

    if mark:
        family_rows = [*family_rows, mark]
    card.text(PAD, y + 33, "Типы задач", 48, bold=True)
    y += 91
    y = type_rows(card, y, family_rows)
    card.line(y)
    card.text(PAD, y + 27, "Детали ответов", 44, bold=True)
    y += 84
    if direction == "B":
        card.text(PAD, y, "Попытка", 35, bold=True)
        card.text(563, y, "Подсказка", 35, bold=True)
        card.text(PAD, y + 45, details[0]["label"].split(": ", 1)[1], 35, fill=MUTED)
        card.text(563, y + 45, details[1]["label"].split(": ", 1)[1], 35, fill=MUTED)
        y += 101
    else:
        for row in details:
            y = card.wrap(PAD, y, row["label"], 37, 1092, fill=MUTED)
        y += 13
    y = card.wrap(PAD, y, first, 36, 1092, fill=MUTED)
    y = card.wrap(PAD, y, second, 36, 1092, fill=MUTED)
    card.save(key, y + 33)


def types_study(key, case, analyst):
    data = case["projection"]
    card = Study("ПРОГРЕСС ПО НОМЕРУ")
    y = heading(card, "№18 · Типы задач", data["subtitle"])
    card.pose(analyst, 955, 116, 174, 149)
    card.text(PAD, y + 4, data["note"], 37, fill=MUTED)
    end = type_rows(card, y + 68, data["sections"][0]["entries"])
    card.line(end)
    card.save(key, end + 45)


def key_values(card, y, entries, x=PAD, right=RIGHT, font_size=36):
    for entry in entries:
        card.line(y, x, right)
        card.text(x, y + 15, entry["label"], font_size, fill=MUTED)
        card.text(right, y + 15, entry["value"], font_size, bold=True, fill=INK, align="right")
        y += font_size + 30
    return y


def written_study(key, case, analyst, direction):
    data = case["projection"]
    card = Study("ПИСЬМЕННЫЕ ЗАДАНИЯ")
    card.text(PAD, 127, "№20 · Уравнения и неравенства", 57, bold=True)
    y = 222
    _, training, checks, types, _ = data["sections"]
    outcomes, tech = checks["entries"][:3], checks["entries"][3:]
    full, first_points, points = (metric["value"] for metric in data["metrics"])
    revisions = training["entries"][-1]["value"]
    other_points = int(points) - int(first_points)

    if direction == "A":
        card.line(y)
        card.pose(analyst, 893, y + 26, 232, 193)
        card.text(PAD, y + 26, "Первые работы", 47, bold=True)
        card.text(PAD, y + 87, full, 100, bold=True, fill=TEAL)
        card.text(PAD, y + 185, "на 2 балла", 39, fill=TEAL)
        card.text(470, y + 108, first_points, 74, bold=True)
        card.text(470, y + 185, "баллов в сумме", 36, fill=MUTED)
        y += 254
        card.line(y)
        card.text(PAD, y + 25, checks["title"], 45, bold=True)
        card.text(RIGHT, y + 32, f"{points} баллов всего", 37, bold=True, align="right")
        start = y + 94
        for i, entry in enumerate(outcomes):
            x = PAD + i * 367
            card.text(x, start, entry["value"], 66, bold=True, fill=(WARN, MUTED, TEAL)[i])
            card.text(x, start + 72, entry["label"], 38)
        y = start + 136
    else:
        card.box(PAD, y, 1092, 223, SAGE, radius=16)
        card.pose(analyst, 905, y + 23, 225, 200)
        card.text(84, y + 20, "Первые работы", 44, bold=True, fill=TEAL)
        card.text(84, y + 80, full, 94, bold=True, fill=TEAL)
        card.text(84, y + 176, "на 2 балла", 36, fill=TEAL)
        card.text(484, y + 98, first_points, 66, bold=True, fill=TEAL)
        card.text(484, y + 176, "баллов в сумме", 36, fill=TEAL)
        y += 254
        card.text(PAD, y, checks["title"], 45, bold=True)
        card.text(RIGHT, y + 7, f"{points} баллов всего", 37, bold=True, align="right")
        y += 59
        high = max(int(entry["value"]) for entry in outcomes)
        for i, entry in enumerate(outcomes):
            card.text(PAD, y + 13, entry["label"], 37)
            card.draw.rounded_rectangle((345, y + 21, 1041, y + 39), radius=9, fill="#E2E5DA")
            length = round(int(entry["value"]) * 696 / high) if high else 0
            if length:
                card.draw.rounded_rectangle((345, y + 21, 345 + length, y + 39), radius=9,
                                            fill=("#AC6953", "#8DA48D", TEAL)[i])
            card.text(RIGHT, y + 7, entry["value"], 44, bold=True, align="right")
            y += 57

    card.text(PAD, y, f"Баллы остальных проверок: {other_points}", 36, fill=MUTED)
    card.text(RIGHT, y, f"Повторных отправок: {revisions}", 36, fill=MUTED, align="right")
    y += 70

    card.text(PAD, y + 18, "Первые работы по типам", 44, bold=True)
    y = type_rows(card, y + 78, types["entries"], with_values=True)
    card.line(y)
    y += 30
    if direction == "A":
        card.text(PAD, y, "Технические статусы проверки", 41, bold=True)
        y = key_values(card, y + 58, tech)
        y += 20
        card.text(PAD, y, "Тренировка", 41, bold=True)
        group = training["entries"][:4]
        y = key_values(card, y + 56, group[::2], right=541)
        key_values(card, y - 132, group[1::2], x=625)
    else:
        card.text(PAD, y, "Технические статусы проверки", 41, bold=True)
        y = key_values(card, y + 58, tech)
        y += 24
        card.text(PAD, y, "Тренировка", 41, bold=True)
        y += 57
        for x, entry in zip((54, 315, 580, 892), training["entries"][:4], strict=True):
            card.text(x, y, entry["value"], 55, bold=True, fill=TEAL)
            card.wrap(x, y + 64, entry["label"], 34, 244, fill=MUTED, gap=6)
        y += 142
    card.line(y + 10)
    card.text(PAD, y + 33, data["subtitle"], 36, fill=MUTED)
    card.save(key, y + 108)


def overview_study(key, analyst, *, dense, identity=""):
    card = Study("ОБЩАЯ СВОДКА")
    card.text(PAD, 127, "Твой прогресс", 66, bold=True)
    y = 211
    if identity:
        y = card.wrap(PAD, y, identity, 36, 756, fill=MUTED) + 12
    card.pose(analyst, 909, 117, 224, 185)
    if not dense:
        card.text(PAD, y, "Начните со смешанной тренировки.", 37, fill=MUTED)
    y = max(y + 78, 321)
    card.line(y)
    card.text(PAD, y + 22, "Первая часть · №1–19", 48, bold=True)
    count = {n: n % 6 for n in range(1, 20)} if dense else {}
    attempts = 5 if dense else 0
    hits = sum(count.values())
    summary = (
        f"{hits}/{attempts * 19} верно · {round(hits * 100 / (attempts * 19))}% · Пропущено 7"
        if dense else "Пока нет ответов"
    )
    card.text(PAD, y + 83, summary, 41, fill=TEAL)
    y += 144
    for n in range(1, 20):
        row, col = divmod(n - 1, 5)
        x = PAD + col * 220
        top = y + row * 101
        card.line(top, x, x + 196)
        card.text(x, top + 14, f"№{n}", 37, bold=True)
        score = f"{count[n]}/{attempts}" if dense else "—"
        card.text(x, top + 58, score, 36, fill=TEAL if dense else MUTED)
        if dense:
            percent = round(count[n] * 100 / attempts)
            card.text(x + 190, top + 59, f"{percent}%", 33, fill=MUTED, align="right")
    y += 426
    card.line(y)
    card.text(PAD, y + 24, "Письменная часть · №20–25", 48, bold=True)
    y = card.wrap(PAD, y + 85, "Первые работы на 2 балла из оценённых GPT", 39, 1092,
                  fill=MUTED) + 14
    for n in range(20, 26):
        x = PAD + (n - 20) * 185
        card.line(y, x, x + 167)
        card.text(x, y + 16, f"№{n}", 37, bold=True)
        card.text(x, y + 58, f"{n % 3}/2" if dense else "—", 36, fill=TEAL if dense else MUTED)
    card.text(PAD, y + 128, "В первой части до 5 ответов процент предварительный.", 35, fill=MUTED)
    card.save(key, y + 203)


def result_study(key, case, pose, *, checkpoint=False, target=False):
    data = case["projection"]
    screen = "ПЯТЁРКА" if checkpoint else "ВСЯ ТРЕНИРОВКА"
    card = Study(screen)
    title = "Результат 5 заданий" if checkpoint else data["title"]
    subtitle = data["subtitle"].replace("\n", " · ")
    y = heading(card, title, subtitle)
    signed = data["breakdown"]
    counts = [signed[k] for k in ("independent", "assisted", "unsolved", "skipped")]
    count = sum(counts)
    total_correct = counts[0] + counts[1]
    card.text(PAD, y + 20, str(total_correct), 150, bold=True)
    width = card.draw.textlength(str(total_correct), font=font(150, True))
    card.text(PAD + int(width) + 21, y + 83, f"/ {count}", 70, bold=True, fill=MUTED)
    card.text(PAD, y + 180, "Решено верно", 43, bold=True)
    if target:
        card.text(604, y + 59, str(counts[0]), 91, bold=True, fill=TEAL)
        card.text(604, y + 177, "Самостоятельно", 43, bold=True, fill=TEAL)
    else:
        card.pose(pose, 821, y + 7, 325, 232)
    voice = data.get("voice")
    if voice and not target:
        card.box(421, y + 33, 375, 152, SAGE, radius=19)
        card.draw.polygon(((789, y + 96), (815, y + 113), (789, y + 129)), fill=SAGE)
        end = card.wrap(443, y + 50, voice["text"], 37, 337, gap=5)
        assert end <= y + 184
    y += 244

    start = PAD
    for number, color in zip(counts, RESULT_COLORS, strict=True):
        if number:
            width = round(number * (RIGHT - PAD) / count)
            card.box(start, y, width - 5, 20, color, radius=4)
            start += width
    y += 44
    outcome_labels = ("Самостоятельно", "Другие верные", "Не решено", "Пропущено")
    outcome_rows = zip(counts, outcome_labels, RESULT_COLORS, strict=True)
    for i, (number, label, color) in enumerate(outcome_rows):
        x = PAD + (i % 2) * 552
        row = y + (i // 2) * 57
        card.draw.ellipse((x, row + 13, x + 20, row + 33), fill=color)
        card.text(x + 35, row, str(number), 44, bold=True)
        card.text(x + 88, row + 4, label, 41)
    y += 140
    if data["note"]:
        y = card.wrap(PAD, y, data["note"], 38, 1092, fill=MUTED) + 19
    if target:
        entry = data["sections"][0]["entries"][0]
        recommendation_title = subtitle.split(" · ", 1)[1]
        card.line(y)
        card.text(PAD, y + 25, "Что повторить", 37, bold=True, fill=TEAL)
        card.text(PAD, y + 82, entry["label"], 62, bold=True, fill=TEAL)
        end = card.wrap(PAD + 225, y + 90, recommendation_title, 46, 605, bold=True)
        card.pose(pose, 935, y + 29, 208, 204)
        y = max(y + 168, end + 13)
        if voice:
            card.box(PAD + 225, y, 606, 99, SAGE, radius=16)
            end = card.wrap(PAD + 245, y + 17, voice["text"], 32, 570, fill=TEAL)
            assert end <= y + 102
            y += 101
    card.save(key, y + 32)


def study_art(candidate, approved):
    asset = OUT / "art" / "prepared" / f"{candidate}.png"
    return asset if asset.is_file() else approved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analyst", type=Path, default=None)
    parser.add_argument("--written-analyst", type=Path, default=None)
    parser.add_argument("--support", type=Path, default=None)
    parser.add_argument("--support-mixed", type=Path, default=None)
    args = parser.parse_args()
    analyst = args.analyst or study_art("C1", "tablet-focused")
    written_analyst = args.written_analyst or study_art("C2", "tablet-focused")
    study_path = OUT / "png"
    study_path.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((CURRENT / "manifest.json").read_text(encoding="utf-8"))
    cases = {case["name"]: case for case in manifest["cases"]}
    number_study("P-A", cases["progress-rich"], analyst)
    number_study("P-B", cases["progress-rich"], written_analyst, direction="B")
    number_study("P-empty", cases["progress-empty"], analyst)
    confirmed = {"key": "3", "label": "Медиана к гипотенузе по клеткам",
                 "detail": "5/6 верно · Тип закреплён", "tone": "good"}
    number_study("P-confirmed", cases["progress-confirmed"], analyst, mark=confirmed)
    repeat = json.loads(json.dumps(cases["progress-rich"]))
    row = repeat["projection"]["sections"][1]["entries"][0]
    row["detail"] = "5/6 верно · Нужно потренировать"
    number_study("P-repeat", repeat, analyst)
    for n in (1, 2):
        types_study(f"P-types-{n}", cases[f"progress-types-page-{n}"], analyst)
    written_study("PW-A", cases["written-progress-dense"], written_analyst, "A")
    written_study("PW-B", cases["written-progress-dense"], written_analyst, "B")
    overview_study("O-A", analyst, dense=True)
    overview_study("O-empty", analyst, dense=False)
    overview_study("O-long-name", analyst, dense=True,
                   identity="Александра Константинопольская-Воскресенская")
    result_study("R-strong", cases["final-strong"], "coffee-left")
    result_study("R-mixed", cases["final-mixed"], args.support_mixed or analyst)
    result_study("R-weak", cases["final-weak"], args.support or study_art("D2", "thinking"))
    result_study("R-block", cases["checkpoint-second-five"], analyst, checkpoint=True)
    result_study("R-target", cases["recommend-same-number"], "point-left", target=True)


if __name__ == "__main__":
    main()
