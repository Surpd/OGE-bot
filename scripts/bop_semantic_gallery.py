"""Render controlled examples with the production V3 builders and their text fallback."""

import asyncio
import json
from collections import Counter
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import NAMESPACE_URL, uuid5

from PIL import Image, ImageDraw, ImageFont

from app.adaptive.engine import CURRENT, Evidence, Stage, State, apply
from app.adaptive.planner import plan_with_trace
from app.bot import adaptive, progress
from app.bot.bop_v3.layout import render
from app.bot.bop_v3.scene import project
from app.bot.bop_voice import select_voice
from app.bot.progress_image import overview_card
from app.bot.result_cards import practice_fallback, practice_page, result_card, result_fallback
from app.math.probability import (
    COMPLEMENT,
    DRAW_CATEGORY,
    EMPIRICAL,
    EQUAL_POINTS,
    EULER_COUNTS,
    EULER_MASSES,
    PROBABILITY_TREE,
    WEIGHTED_POINTS,
)
from app.persistence.training_insights import summarize

DEST = Path("reports/bop-semantic-review")
TODAY = datetime(2026, 12, 4, tzinfo=UTC)
FIRST = TODAY.timestamp()
PROBABILITY = (
    EULER_COUNTS,
    EULER_MASSES,
    DRAW_CATEGORY,
    WEIGHTED_POINTS,
    PROBABILITY_TREE,
    EQUAL_POINTS,
)
PROGRESS_EXAMPLES = (
    "reported", "continue-practice", "new-multiple", "advanced", "reset-restored", "many-eight",
    "confirmed-again", "perfect",
)


def trace(sequence, states):
    """Apply the production engine to fresh evidence and record its actual reasons and states."""
    states = states.copy()
    changes = []
    for pos, (family, outcome) in enumerate(sequence):
        before = states.get(family, State())
        outcomes = ("wrong", "correct") if outcome == "retry" else ("correct",)
        for ordinal, observed in enumerate(outcomes, 1):
            evidence = Evidence(
                f"task-{pos}",
                f"variant-{pos}",
                FIRST + pos,
                observed,
                ordinal,
                False,
                True,
            )
            after, reason = apply(before, evidence)
            if reason:
                changes.append(
                    dict(
                        skill=family,
                        position=pos,
                        ordinal=ordinal,
                        before_state=json.dumps(asdict(before)),
                        after_state=json.dumps(asdict(after)),
                        reason=reason,
                    )
                )
            before = after
        states[family] = before
    return changes, states


def result_totals(outcomes):
    counts = Counter(outcomes)
    return dict(
        issued=len(outcomes),
        completed=len(outcomes) - counts["active"],
        solved=len(outcomes) - sum(counts[key] for key in ("skip", "active", "failed", "review")),
        independent=counts["independent"],
        wrong_tasks=counts["retry"] + counts["both"] + counts["failed"],
        hinted=counts["hint"] + counts["both"],
        reviewed=counts["review"],
        skipped=counts["skip"],
        review_only=counts["review"],
        retry_only=counts["retry"],
        hint_only=counts["hint"],
        retry_and_hint=counts["both"],
        known_repeat=counts["repeat"],
    )


def recommend(states, difficulty=None):
    if not states:
        return None
    catalog = {key: 10 for key in states}
    history = [(10, key, state, TODAY - timedelta(days=1)) for key, state in states.items()]
    reasons = plan_with_trace(
        history,
        catalog,
        size=1,
        recommendations_only=True,
        difficulties={key: total for key, (total, _) in (difficulty or {}).items()},
    ).reasons
    if not reasons:
        return None
    item = reasons[0]
    return replace(item, observations=(difficulty or {}).get(item.family, (0, ()))[1])


async def result_case(
    rows,
    key,
    label,
    outcomes,
    *,
    deltas=(),
    recommendation=None,
    planned=None,
    early=False,
    active_stop=False,
    checkpoint=False,
    notes="",
):
    totals = result_totals(outcomes)
    session_id = uuid5(NAMESPACE_URL, f"bop-semantic:{key}")
    row = {
        "id": session_id,
        "scope": {"number": 10},
        "strategy": "number",
        "outcome": "issued" if active_stop else "solved",
        "plan": json.dumps([EULER_COUNTS] * (planned or len(outcomes))),
        "position": len(outcomes) - 1,
        "problem": uuid5(session_id, "last"),
    }
    store = SimpleNamespace(
        learner=42,
        totals=AsyncMock(return_value=totals),
        summary_deltas=AsyncMock(return_value=list(deltas)),
        set_prompt=AsyncMock(),
    )
    repository = SimpleNamespace(
        personal_enabled=AsyncMock(return_value=bool(recommendation)),
        save_user_state=AsyncMock(),
    )
    telegram = AsyncMock(return_value=SimpleNamespace(message_id=5))
    with (
        patch.object(adaptive, "visual_enabled", return_value=True),
        patch.object(adaptive, "_result_recommendation", AsyncMock(return_value=recommendation)),
        patch.object(adaptive, "send_text", telegram),
    ):
        if checkpoint:
            await adaptive.checkpoint(None, repository, store, row)
        else:
            await adaptive.completion(None, repository, store, row, early=early)
    call = telegram.await_args
    kwargs = call.kwargs
    record(
        rows,
        key,
        label,
        kwargs["visual"],
        str(call.args[2]),
        facts={
            "totals": totals,
            "outcomes": outcomes,
            "planned": len(json.loads(row["plan"])),
            "active_stop": active_stop,
            "changes": [d["reason"] for d in deltas],
            "notes": notes,
        },
        controls=kwargs["reply_markup"],
        recommendation=recommendation,
    )
    if key in PROGRESS_EXAMPLES:
        practice = kwargs["visual"].practice
        end = len(outcomes)
        scope = f"{session_id.hex}:0:{end}"
        topic = adaptive._result_training_name(row)
        current = practice_page(practice, 0, 0, end, whole=not checkpoint, topic=topic)
        assert current is not None
        _, pages = current
        for page in range(pages):
            current = practice_page(practice, page, 0, end, whole=not checkpoint, topic=topic)
            assert current is not None
            detail, _ = current
            record(
                rows, f"detail-{key}-{page + 1}", f"Прогресс · {label} · {page + 1} из {pages}",
                detail, str(practice_fallback(detail)),
                facts={"scope": [0, end], "changes": [asdict(item) for item in detail.practice]},
                controls=adaptive.result_progress_keyboard(
                    scope, page, pages, "a" if checkpoint else "t",
                ),
            )


def record(rows, key, label, card, fallback, *, facts, controls=None, recommendation=None):
    card = replace(card, v3=True)
    choice = select_voice(card, allow_rare=False)
    card = replace(card, voice=choice)
    scene = project(card)
    path = DEST / f"{key}.png"
    path.write_bytes(render(scene))
    (DEST / f"{key}.txt").write_text(fallback + "\n", encoding="utf-8")
    rows.append(
        {
            "key": key,
            "label": label,
            "facts": facts,
            "voice": asdict(choice) if choice and choice.id else None,
            "pose": scene.portrait.pose if scene.portrait else None,
            "next_step": [
                entry.label for section in card.sections if section.title == "Следующий шаг"
                for entry in section.entries
            ],
            "voice_facts": card.voice_facts,
            "recommendation": asdict(recommendation) if recommendation else None,
            "shown_reason": card.sections[0].entries[0].detail if recommendation else "",
            "buttons": [[b.text for b in line] for line in controls.inline_keyboard]
            if controls
            else [],
        }
    )
    return scene


def overview_cases(rows):
    for key, label, with_answers, written in (
        ("progress-empty", "Пустой общий прогресс", False, False),
        ("progress-full", "Общий прогресс с результатами", True, False),
        ("progress-written", "Прогресс с письменной частью", True, True),
    ):
        insights = summarize([])
        if with_answers:
            for number, counters in insights["numbers"].items():
                counters.update(correct=number, answered_tasks=number + 2, skipped=1)
            for name in ("correct", "answered_tasks", "skipped"):
                insights["total"][name] = sum(v[name] for v in insights["numbers"].values())
        if written:
            insights["written"] = {
                n: dict(first_full=n % 6, first_graded=6, first_points=n % 6 + 6)
                for n in range(20, 26)
            }
        record(
            rows,
            key,
            label,
            overview_card(insights),
            progress.render_progress(insights),
            facts={"total": insights["total"], "written": insights.get("written")},
            controls=progress.progress_keyboard(insights=insights),
        )
        if written:
            number = 10
            insights["numbers"][number].update(
                issued=14,
                first_correct=8,
                second_correct=2,
                assisted_correct=3,
                unassisted_correct=7,
                unanswered_skipped=1,
                unanswered_reviewed=1,
            )
            insights["independent_count"] = 6
            record(
                rows,
                "progress-number",
                "Подробно по №10",
                progress._number_card(insights, number),
                progress.render_progress(insights, "number:10:0"),
                facts={"stats": insights["numbers"][number]},
                controls=progress.progress_keyboard("number:10:0", number=10, insights=insights),
            )


def visual_results(rows):
    (DEST / "manifest.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    cards = []
    for row in rows:
        key = row["key"]
        voice = row["voice"]
        quote = (
            f"{voice['id']} · {voice['text']} · {voice['asset']}" if voice
            else f"Без реплики · {row['pose'] or 'без позы'}"
        )
        facts = json.dumps(row["facts"], ensure_ascii=False, indent=2)
        rec = row["recommendation"]
        next_step = " ".join(row["next_step"]) or "Без отдельной рекомендации"
        reason = (row["shown_reason"] or rec["reason"]) if rec else next_step
        caption = " / ".join(" · ".join(line) for line in row["buttons"])
        fallback = (DEST / f"{key}.txt").read_text(encoding="utf-8")
        cards.append(f"""<article><h2>{escape(row["label"])}</h2>
<a href="{key}.png"><img src="{key}.png" alt="{escape(row["label"])}"></a>
<p>{escape(quote)}</p>
<p>{escape(reason)}</p>
<p>{escape(caption)}</p><details><summary>Исходные факты и текстовое сообщение</summary>
<pre>{escape(facts)}</pre><pre>{escape(fallback)}</pre></details></article>""")
    (DEST / "gallery.html").write_text(
        """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport"
content="width=device-width, initial-scale=1"><title>bop Math · Смысловая приёмка</title>
<style>body{background:#e8e9ed;color:#1b1b20;font:16px/1.45 system-ui;margin:16px}
main{max-width:1180px;margin:auto}.grid{display:grid;gap:12px;
grid-template-columns:repeat(auto-fit,minmax(min(100%,346px),1fr))}
article{background:white;padding:12px;border-radius:8px}img{display:block;width:min(346px,100%)}
pre{white-space:pre-wrap;overflow-wrap:anywhere}h2{font-size:18px}</style>
<main><h1>bop Math · Смысловая приёмка</h1>
<p>Штатные PNG V3 на контрольных данных. Ширина медиа до 346 px.
Кнопки перечислены отдельно. Живой клиент Telegram в этом просмотре не используется.</p>
<p><a href="arc/index.html">Подробный прогресс: композиции и числовые состояния</a>.</p>
<p>Итог 10 из 10: <a href="reported.png">карточка</a>,
<a href="detail-reported-1.png">прогресс за занятие</a>,
<a href="reported-compositions-346.png">предыдущие варианты композиции</a>.</p>
<div class="grid"><article><h2>До · контрольное воспроизведение</h2>
<a href="before.png"><img src="before.png" alt="Исходный проблемный итог"></a>
<p><a href="before.txt">Текст до изменения</a></p></article>
"""
        + "\n".join(cards)
        + "</div></main></html>\n",
        encoding="utf-8",
    )

    selected = [
        "before",
        "reported",
        "difficult",
        "finished-active",
        "progress-empty",
        "progress-full",
        "progress-written",
        "progress-number",
    ]
    selected.extend(row["key"] for row in rows
                    if row["key"] not in selected and not row["key"].startswith("detail-"))
    write_mobile_panels(selected, "mobile-346")
    comparisons = [key for case in PROGRESS_EXAMPLES for key in (case, f"detail-{case}-1")]
    comparisons.extend(row["key"] for row in rows if row["key"].startswith("detail-")
                       and row["key"] not in comparisons)
    write_mobile_panels(comparisons, "training-progress-346")


def write_mobile_panels(selected, prefix, *, width=346, directory=DEST):
    font = ImageFont.truetype("DejaVuSans.ttf", 12)
    for start in range(0, len(selected), 4):
        keys = selected[start : start + 4]
        images = []
        for key in keys:
            with Image.open(directory / f"{key}.png") as file:
                images.append(
                    file.resize(
                        (width, round(file.height * width / file.width)),
                        Image.Resampling.LANCZOS,
                    ).convert("RGB")
                )
        chunks = [images[i : i + 2] for i in range(0, len(images), 2)]
        panel = Image.new(
            "RGB", (2 * width + 30, sum(max(im.height for im in c) + 32 for c in chunks)), "#e8e9ed"
        )
        draw, y = ImageDraw.Draw(panel), 0
        for line, chunk in enumerate(chunks):
            for col, image in enumerate(chunk):
                x = 10 + col * (width + 10)
                draw.text((x, y + 3), keys[line * 2 + col], font=font, fill="#24232a")
                panel.paste(image, (x, y + 20))
            y += max(im.height for im in chunk) + 32
        panel.save(directory / f"{prefix}-{start // 4 + 1}.png")


def benchmark():
    basic = summarize([])
    samples = {
        "result": project(
            adaptive._result_card(
                "Итоги тренировки",
                result_totals(["independent"] * 9 + ["retry"]),
                [],
                subtitle="№10 · Вероятность",
                is_final=True,
            )
        ),
        "overview": project(overview_card(basic)),
        "number": project(progress._number_card(basic, 10)),
    }
    results = {}
    for key, scene in samples.items():
        render(scene)
        times = []
        for _ in range(16):
            start = perf_counter()
            data = render(scene)
            times.append((perf_counter() - start) * 1000)
        results[key] = {
            "samples": len(times),
            "bytes": len(data),
            "p50_ms": round(median(times), 1),
            "p95_ms": round(quantiles(times, n=20, method="inclusive")[-1], 1),
        }
    (DEST / "render-timing.json").write_text(json.dumps(results, indent=2) + "\n")


async def main():
    rows = []

    async def cases(*args, **kwargs):
        await result_case(rows, *args, **kwargs)

    counts, masses, draw, weights, tree, equal = PROBABILITY
    good = ["independent"] * 5
    started = {
        f: State(stage=Stage.PRACTICE, practice=n)
        for f, n in zip((counts, weights, tree, equal), (1, 0, 0, 2), strict=True)
    }
    sequence = [(counts, "retry")] + [
        (f, "correct") for f in (masses, draw, weights, weights, weights, tree, tree, tree, equal)
    ]
    deltas, states = trace(sequence, started)
    await cases(
        "reported",
        "10 из 10 · девять самостоятельно",
        ["retry"] + ["independent"] * 9,
        deltas=deltas,
        recommendation=recommend(states, {counts: (1, ("mistake", "retry"))}),
        early=True,
        planned=10,
        notes="Смена направления после полного блока. Три серии дошли до трёх.",
    )
    already, _ = trace([(tree, "correct")] * 5, {
        tree: State(stage=Stage.CONFIRMED, practice=3, last_independent=FIRST - 1),
    })
    await cases("perfect", "Идеальный результат · без изменений", good, deltas=already)
    advancing, advanced = trace(
        [(draw, "correct")], {draw: State(stage=Stage.PRACTICE, practice=1)},
    )
    await cases(
        "continue-practice",
        "Хороший результат · продолжить закрепление",
        ["independent"] * 4 + ["retry"],
        deltas=advancing,
        recommendation=recommend(advanced),
    )
    await cases("retry", "Верно после ошибки", ["retry"] * 3 + ["independent"] * 2)
    await cases(
        "hints", "Верно с подсказкой", ["hint"] * 2 + ["independent"] * 3,
        recommendation=recommend({tree: State()}, {tree: (2, ("hint",))}),
    )
    await cases(
        "difficult", "Трудная тренировка", ["failed", "review", "both", "hint", "independent"]
    )
    await cases("skips", "Тренировка с пропусками", ["skip"] * 2 + good[:3])
    await cases("checkpoint", "Промежуточный итог первого блока", good, checkpoint=True)
    await cases("finished-block", "Завершение по желанию после блока", good, planned=5, early=True)
    await cases("finished-partial", "Остановка до конца блока", good[:2], planned=5, early=True)
    await cases(
        "finished-active",
        "Завершение с открытой задачей",
        ["independent", "skip"],
        planned=5,
        early=True,
        active_stop=True,
    )
    await cases(
        "new-multiple",
        "Впервые закреплены три типа",
        good,
        deltas=[delta for delta in deltas if delta["skill"] in (weights, tree, equal)],
    )
    old = {
        tree: State(
            stage=Stage.CONFIRMED,
            practice=3,
            confirmed_at=FIRST - 20 * 86400,
            last_independent=FIRST - (CURRENT.review_days + 1) * 86400,
        )
    }
    confirmed, _ = trace([(tree, "correct")], old)
    await cases("confirmed-again", "Подтверждён прежний тип", good, deltas=confirmed)
    advancing_two, _ = trace([(draw, "correct"), (equal, "correct")], {
        draw: State(stage=Stage.PRACTICE, practice=1),
    })
    await cases("advanced", "Продвижение без новых закреплений", good, deltas=advancing_two)
    reset, _ = trace(
        [(masses, "retry"), (masses, "correct"), (masses, "correct"),
         (counts, "correct"), (counts, "correct"), (tree, "retry")],
        {masses: State(stage=Stage.PRACTICE, practice=2),
         counts: State(stage=Stage.GAP, practice=1, opened=1),
         tree: State(stage=Stage.PRACTICE, practice=1)},
    )
    await cases(
        "reset-restored",
        "Прерванная и восстановленная серии",
        ["retry", "independent", "independent", "independent", "independent", "retry"],
        deltas=reset,
    )
    await cases(
        "many-types",
        "Больше трёх типов с изменениями",
        ["retry"] + ["independent"] * 9,
        deltas=deltas,
    )
    eight, _ = trace(
        [(family, "correct") for family in (*PROBABILITY, COMPLEMENT)] + [(EMPIRICAL, "retry")],
        {
            counts: State(stage=Stage.PRACTICE, practice=2),
            weights: State(stage=Stage.GAP, opened=1, practice=2),
            EMPIRICAL: State(stage=Stage.CHECK, errors=(("old", "other-variant", FIRST - 20),)),
            **old,
        },
    )
    await cases(
        "many-eight", "Восемь изменившихся типов",
        ["independent"] * 7 + ["retry"], deltas=eight,
    )
    await cases(
        "no-recommendation",
        "Итог без рекомендации",
        ["repeat", "unknown", "independent", "skip", "failed"],
    )
    await cases(
        "previous-recommendation",
        "Рекомендация из прошлых занятий",
        good,
        recommendation=recommend({weights: State(stage=Stage.GAP, opened=1)}),
    )
    scenario = result_card("Итоги сюжета", 4, 3, 3, 0, subtitle="Бумага",
                           note="В сюжете остались невыданные вопросы.",
                           unfinished=1, first_pass_only=True)
    record(rows, "unfinished-scenario", "Сюжет с незавершённой задачей", scenario,
           str(result_fallback(scenario)), facts={"correct": 3, "active": 1, "unissued": 1})
    overview_cases(rows)
    visual_results(rows)
    benchmark()


if __name__ == "__main__":
    asyncio.run(main())
