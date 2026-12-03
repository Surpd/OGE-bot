"""Reproduce the №10 QA and gallery without sending Telegram messages."""

import asyncio
import json
from collections import Counter
from datetime import UTC, datetime
from fractions import Fraction
from html import escape
from io import BytesIO
from pathlib import Path
from random import Random
from unittest.mock import AsyncMock

from aiogram import Bot
from aiogram.types import BufferedInputFile, Chat, Message
from PIL import Image, ImageDraw, ImageFont

from app.bot.adaptive import _practice_feedback
from app.bot.math_layout import question_message, solution_message
from app.bot.presentation import format_math_message, hint_message, send_photo, send_text
from app.math.oge10_scheduler import build_task10_candidate_batch
from app.math.probability import (
    ENABLED_FAMILIES,
    EULER_MASSES,
    GRAPH_FAMILIES,
    PROBABILITY_TREE,
    event_questions,
    generate,
    snapshot_event_mask,
    solve_rendered_condition,
)
from app.math.probability_diagram import render_snapshot
from scripts.oge10_quality_report import analyze_family

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "oge10-presentation-and-diversity"
SEED = 10126
TOURS = 600


def _json(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def quality():
    entries = json.loads((ROOT / "atlas/oge10_reference_structures.json").read_text())["enabled"]
    sources = {entry["family_id"]: entry for entry in entries}
    rng = Random(SEED)
    math = {}
    for family in GRAPH_FAMILIES:
        for index in range(40):
            problem = generate(family, index)
            visible_answer = Fraction(problem.correct_answer.replace(",", "."))
            assert solve_rendered_condition(problem) == visible_answer
        report = analyze_family(family, rng, sources[family])
        assert report["acceptance"] == "passed"
        math[family] = {
            "quick": 40,
            "main": report["sample_count"],
            "acceptance_attempts": report["acceptance_attempts"],
            "unique_fingerprints": report["unique_fingerprints"],
            "oracle_failures": 0,
            "number_sets_in_1200_draws": len(
                {generate(family, rng.randrange(2**63)).diagram for _ in range(1200)}
            ),
        }

    def issued(queue, count, history_limit):
        history = []
        last_family = None
        queue_after = queue
        counts = {family: Counter() for family in queue or ENABLED_FAMILIES}
        repeats = Counter()
        previous = {}
        for i in range(count):
            candidate = build_task10_candidate_batch(
                {
                    "family_queue": queue or queue_after,
                    "last_family_id": last_family,
                    "recent_fingerprints": history,
                },
                SEED + i,
            )[0]
            key = candidate["family_id"]
            mask = snapshot_event_mask(candidate)
            counts[key][str(mask) if mask is not None else "text"] += 1
            if mask is not None and previous.get(key) == mask:
                repeats[key] += 1
            previous[key] = mask
            queue_after, last_family = candidate["_family_queue_after"], key
            history.append(candidate["fingerprint"])
            if history_limit:
                history = history[-history_limit:]
        return {"counts": counts, "same_event_on_next_visit_to_family": repeats}

    fixed = {family: issued([family], TOURS, 30) for family in GRAPH_FAMILIES}
    # Adaptive Session.seen supplies all seen fingerprints for the selected family.
    adaptive = {family: issued([family], TOURS, None) for family in GRAPH_FAMILIES}
    full = issued([], TOURS * len(ENABLED_FAMILIES), 30)
    total = sum(full["counts"].values(), Counter())
    _json(
        "quality.json",
        {
            "seed": SEED,
            "math": math,
            "mixed_family_scheduler": full,
            "all_oge10_counts": total,
            "fixed_family": fixed,
            "adaptive_family": adaptive,
        },
    )


class CaptureBot(Bot):
    """Run aiogram serialization up to the point of remote I/O."""

    async def __call__(self, method, request_timeout=None):
        data = method.model_dump(exclude_none=True)
        self.capture = {"method": method.__api_method__}
        if method.__api_method__ == "sendRichMessage":
            self.capture["html"] = data["rich_message"]["html"]
            self.capture["media_ids"] = [
                part["id"] for part in data["rich_message"].get("media", [])
            ]
        elif method.__api_method__ == "sendPhoto":
            self.capture["png"] = method.photo.data
        else:
            self.capture["text"] = data["text"]
            self.capture["parse_mode"] = data.get("parse_mode")
        return Message(message_id=100, date=datetime.now(UTC), chat=Chat(id=42, type="private"))


async def gallery():
    bot = CaptureBot("123456:offline")
    repo = AsyncMock()
    message = Message(message_id=10, date=datetime.now(UTC), chat=Chat(id=42, type="private")).as_(
        bot
    )
    fixtures = json.loads((ROOT / "tests/fixtures/oge10-legacy-snapshots.json").read_text())
    payloads = {}
    entries = []

    async def save_text(key, text, snapshot=None):
        repo.math_display.return_value = "auto"
        await send_text(message, repo, text, math_family=snapshot)
        payloads[key] = bot.capture
        repo.math_display.return_value = "png"
        await send_text(message, repo, text, math_family=snapshot)
        _save_capture(bot, key, payloads)

    try:
        streak = "Верно! Ответ засчитан. " + _practice_feedback(2, confirmed=False)
        await send_text(message, repo, streak)
        payloads["counter"] = bot.capture
        await save_text("fraction", "Вычислите: (−3/4 + 1/2) : 0,5.")
        await save_text("mixed-stat-fraction", streak + "\n\nВычислите: 2/3.")

        tree_seeds = [
            next(
                seed
                for seed in range(index, 10000, 2)
                if generate(PROBABILITY_TREE, seed).diagram == (8, 7, 4)
            )
            for index in range(2)
        ]
        for family in GRAPH_FAMILIES:
            seeds = (
                tree_seeds if family == PROBABILITY_TREE else range(len(event_questions(family)))
            )
            variants = [generate(family, seed).to_snapshot() for seed in seeds]
            if family == EULER_MASSES:
                variants += [generate(family, seed).to_snapshot() for seed in (574916, 27608)]
            if family == PROBABILITY_TREE:
                extremes = next(
                    seed for seed in range(10000) if generate(family, seed).diagram == (1, 9, 1)
                )
                variants.append(generate(family, extremes).to_snapshot())
            variants += [snap for snap in fixtures if snap["family_id"] == family]
            for snapshot in variants:
                suffix = family.removeprefix("OGE10-F005-").lower()
                key = f"{suffix}-{snapshot['generator_version']}-{snapshot['seed']}"
                diagram = render_snapshot(snapshot)
                body = question_message("Задание №10", snapshot["condition"])
                file = BufferedInputFile(diagram, filename="oge10.png")
                repo.math_display.return_value = "auto"
                await send_photo(message, repo, file, caption=body, math_family=snapshot)
                payloads[key] = bot.capture
                repo.math_display.return_value = "png"
                await send_photo(message, repo, file, caption=body, math_family=snapshot)
                _save_capture(bot, key, payloads)
                raw = f"{key}-diagram.png"
                # Save the original media for the old/new tree and the paired regression.
                if family == PROBABILITY_TREE or snapshot["seed"] in (574916, 27608):
                    (OUT / raw).write_bytes(diagram)
                else:
                    raw = None
                if family == PROBABILITY_TREE:
                    await save_text(
                        key + "-solution",
                        solution_message(
                            snapshot["solution"],
                            snapshot["correct_answer"],
                        ),
                        snapshot,
                    )
                    for index, hint in enumerate(snapshot["hints"], start=1):
                        repo.math_display.return_value = "auto"
                        await send_text(
                            message, repo, hint_message(hint, snapshot), math_family=snapshot
                        )
                        payloads[key + f"-hint-{index}"] = bot.capture
                entries.append((suffix, key, snapshot, raw))
        _json("telegram-payloads.json", payloads)
        (OUT / "gallery.html").write_text(_gallery_html(entries, payloads), encoding="utf-8")
        _phone_sheets(entries)
    finally:
        await bot.session.close()


def _save_capture(bot, key, payloads):
    path = f"{key}.png"
    (OUT / path).write_bytes(bot.capture["png"])
    data = payloads[key]
    data.pop("png", None)
    data["png_file"] = path


def _gallery_html(entries, payloads):
    sections = [
        """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport"
        content="width=device-width, initial-scale=1"><title>Галерея ОГЭ №10</title>
        <style>body{font:16px/1.5 system-ui;color:#17212b;background:#eef2f5;margin:1rem}
        main{max-width:1180px;margin:auto} h2{margin-top:2rem} .grid{display:grid;gap:12px;
        grid-template-columns:repeat(auto-fit,minmax(min(100%,316px),1fr))}
        article{background:white;border-radius:8px;padding:12px} p{margin:0 0 .6em}
        img{display:block;width:100%;height:auto} pre{white-space:pre-wrap;overflow-wrap:anywhere}
        small{display:block;margin-bottom:.6em}</style><main><h1>Галерея ОГЭ №10</h1>
        <p>PNG получены от транспорта бота. Разметка Bot API приведена отдельно.
        Проверка в живом клиенте Telegram не выполнялась.</p>
        <p><a href="telegram-payloads.json">Payload всех условий, подсказок и разборов</a> ·
        <a href="before-rich.json">Payload до исправления</a></p>""",
        "<h2>Счётчик и математическая дробь</h2><article><pre>"
        + escape(payloads["counter"]["text"])
        + "</pre>"
        + '<a href="fraction.png"><img alt="Дроби" src="fraction.png"></a></article>',
        """<h2>Дерево до исправления</h2><div class="grid">
        <article><a href="before-tree.png"><img alt="Старое дерево" src="before-tree.png"></a>
        </article>
        <article><a href="before-tree-solution.png"><img alt="Старый разбор"
        src="before-tree-solution.png"></a></article></div>""",
    ]
    titles = dict(
        zip(
            ("euler-counts", "euler-masses", "tree", "weighted-points", "equal-points"),
            (
                "Диаграмма с количествами",
                "Диаграмма с вероятностями областей",
                "Дерево вероятностей",
                "Диаграмма с вероятностями точек",
                "Диаграмма с равновозможными точками",
            ),
            strict=True,
        )
    )
    for family, title in titles.items():
        sections.append(f'<h2>{title}</h2><div class="grid">')
        for suffix, key, snapshot, raw in entries:
            if suffix != family:
                continue
            body = format_math_message(snapshot["condition"])
            metadata = f"{snapshot['generator_version']} · seed {snapshot['seed']} · "
            metadata += payloads[key]["method"] + " · ответ " + snapshot["correct_answer"]
            sections.append(f"<article><p>{body}</p><small>{metadata}</small>")
            sections.append(
                f'<a href="{key}.png"><img alt="Условие и рисунок" src="{key}.png"></a>'
            )
            if raw:
                sections.append(f'<a href="{raw}">Исходный рисунок PNG</a>')
            if suffix == "tree":
                path = key + "-solution.png"
                sections.append(f'<a href="{path}"><img alt="Разбор" src="{path}"></a>')
            sections.append("</article>")
        sections.append("</div>")
    sections.append("</main></html>")
    return "\n".join(sections)


def _phone_sheets(entries):
    samples = list(
        dict.fromkeys(
            [
                next(key for suffix, key, _, _ in entries if suffix == family)
                for family in dict.fromkeys(entry[0] for entry in entries)
            ]
            + ["before-tree", "before-tree-solution"]
            + [
                key + "-solution"
                for suffix, key, snapshot, _ in entries
                if suffix == "tree" and snapshot["diagram"] == [8, 7, 4]
            ]
        )
    )
    # Save aligned sheets of the actual raster data, at the three requested widths.
    for width in (316, 346, 386):
        gap = 14
        tiles = []
        for key in samples:
            with Image.open(BytesIO((OUT / (key + ".png")).read_bytes())) as image:
                tiles.append(
                    image.resize(
                        (width, round(image.height * width / image.width)),
                        Image.Resampling.LANCZOS,
                    ).convert("RGB")
                )
        rows = [tiles[i : i + 2] for i in range(0, len(tiles), 2)]
        font = ImageFont.truetype("DejaVuSans.ttf", 12)
        sheet = Image.new(
            "RGB",
            (
                width * 2 + gap * 3,
                sum(max(tile.height for tile in row) + gap * 2 for row in rows) + gap,
            ),
            "#e8eef3",
        )
        draw = ImageDraw.Draw(sheet)
        y = gap
        for index, row in enumerate(rows):
            for column, tile in enumerate(row):
                x = gap + column * (width + gap)
                draw.text((x, y), samples[index * 2 + column], font=font, fill="#152637")
                sheet.paste(tile, (x, y + gap))
            y += max(tile.height for tile in row) + 2 * gap
        sheet.save(OUT / f"mobile-{width}.png")


if __name__ == "__main__":
    quality()
    asyncio.run(gallery())
