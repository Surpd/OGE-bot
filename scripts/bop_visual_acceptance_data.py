"""Export generated task snapshots through the Mini App's own public serializers."""

import argparse
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from app.bot.adaptive import catalog
from app.bot.part2 import image_bytes
from app.config import Settings, test_settings
from app.math.probability import GRAPH_FAMILIES
from app.mini_app_math import (
    make_scene,
    ordinary_question,
    public_catalog,
    saved_materials,
    story_question,
)
from app.mini_app_sessions import present_item
from app.mini_app_written import present_written
from app.persistence.part2_bank import load_bank

PREFIX = "/api/mini-app/v1"
ROOT = Path(__file__).resolve().parents[1]


def uid(key):
    return str(uuid5(NAMESPACE_URL, "bop-math-visual-acceptance/" + key))


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    token = test_settings.set(
        Settings(_env_file=None, oge_part2_enabled=True, oge13_practice_enabled=True)
    )
    try:
        build_cases(output)
    finally:
        test_settings.reset(token)


def build_cases(output):
    source = ROOT / "atlas/part2"
    _, cards = load_bank(source)
    reviewed = json.loads((source / "reviewed_versions.json").read_text(encoding="utf-8"))
    written = [
        json.loads(payload)
        for task, _, payload, digest in cards
        if reviewed.get(task) == digest
    ]
    written_ids = {card["subtype_id"] for card in written}
    public = public_catalog(written_ids)
    families = catalog()
    cases = {}
    assets = {}

    def write_asset(url, binary):
        name = f"material-{len(assets) + 1}.png"
        (output / name).write_bytes(binary)
        assets[url] = name

    def ordinary(key, number, snapshot, story=None):
        row = {"id": uid(key), "user_id": uid("reviewer")}
        item = {
            "id": uid(key + "/item"),
            "family_id": snapshot["family_id"],
            "snapshot": json.dumps(snapshot),
            "outcome": "issued",
            "attempts": 0,
            "hints_used": 0,
        }
        context, images = saved_materials(
            number, item["snapshot"], uuid5(NAMESPACE_URL, row["user_id"])
        )
        state = {
            "number": number,
            "mode": "story" if story else "number",
            "context": context,
            "material_count": min(1, len(images)) if number == 13 else len(images),
        }

        def serialize(**updates):
            value = present_item(row, state, {**item, **updates}, prefix=PREFIX)
            return {
                "id": row["id"],
                "mode": state["mode"],
                "status": "active",
                "position": 1,
                "count": 5 if story else 1,
                "story": story,
                "item": value,
                "result": None,
            }

        session = serialize()
        for index, binary in enumerate(images):
            write_asset(
                f"{PREFIX}/sessions/{row['id']}/items/{item['id']}/materials/{index}", binary
            )
        cases[key] = {
            "initial": session,
            "family": item["family_id"],
            "fingerprint": snapshot["fingerprint"],
        }
        if key == "06-fractions":
            cases[key].update(
                answer=str(snapshot["correct_answer"]),
                wrong=serialize(attempts=1),
                correct=serialize(outcome="solved", attempts=2),
                hint=serialize(hints_used=1),
                solution=serialize(outcome="solution_viewed"),
                result={
                    **session,
                    "item": None,
                    "status": "completed",
                    "result": {"correct": 1, "total": 1, "independent": 0, "xp": 0},
                },
            )

    selection = {
        "06-fractions": (6, "OGE06-F003-UNIT-SUM"),
        "07-number-line": (7, "OGE07-N01"),
        "08-powers": (8, "OGE08-R01"),
        "08-roots": (8, "OGE08-R05"),
        "09-equation": (9, "OGE09-L2"),
        "10-probability": (10, next(f for f in GRAPH_FAMILIES if f in families)),
        "11-matching": (11, "OGE11-F01"),
        "13-text-options": (13, "OGE13-Q01"),
        "13-graph-options": (13, "OGE13-Q04"),
        "15-geometry": (15, "OGE15-F11"),
        "16-geometry": (16, "OGE16-A01"),
        "17-geometry": (17, "OGE17-R03"),
        "18-geometry": (18, "OGE18-M01"),
        "19-statements": (19, "OGE19-MIXED"),
    }
    for key, (number, family) in selection.items():
        snapshot = ordinary_question(family, [])
        if snapshot is None:
            raise RuntimeError(f"No generated snapshot for {family}")
        ordinary(key, number, snapshot)
    scene = make_scene("TYRES", 71083, [])
    ordinary(
        "01-05-story",
        1,
        story_question(scene, 1),
        {"id": "TYRES", "title": "Автомобильные шины"},
    )

    for number in range(20, 26):
        card = next(card for card in written if card["number"] == number)
        key = f"{number}-written"
        row = {"id": uid(key)}
        work = {
            "payload": json.dumps(card),
            "grade": None,
            "solution_viewed_at": None,
            "skipped_at": None,
            "number": number,
            "subtype_id": card["subtype_id"],
            "title": next(
                entry["title"] for entry in public["numbers"] if entry["number"] == number
            ),
            "hints": 0,
            "score": None,
            "grade_status": None,
            "revision": 0,
            "failure_reason": None,
        }
        item = present_written(
            row, {"item_id": uid(key + "/item"), "allow_photo": True}, work, prefix=PREFIX
        )
        for meta in item["materials"]:
            write_asset(meta["url"], image_bytes(card["visuals"][int(meta["id"])]))
        cases[key] = {
            "initial": {
                "id": row["id"],
                "mode": "written",
                "status": "active",
                "position": 1,
                "count": 1,
                "item": item,
            },
            "family": card["subtype_id"],
            "task": card["task_id"],
        }
    (output / "cases.json").write_text(
        json.dumps({"catalog": public, "cases": cases, "assets": assets}, ensure_ascii=False),
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
