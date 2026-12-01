"""Pack the V3 catalogue using the same projected scenes as the Telegram bot."""

import argparse
import json
import sys
from collections.abc import Iterator
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageChops  # noqa: E402

from app.bot.bop_v3.layout import render  # noqa: E402
from app.bot.bop_v3.scene import project  # noqa: E402
from app.bot.bop_v3.service import STATIC, static_path, static_variants  # noqa: E402
from app.bot.bop_voice import restore_voice  # noqa: E402
from app.bot.menu import main_menu_card, welcome_card  # noqa: E402
from app.bot.part2_progress import written_result_card  # noqa: E402
from app.bot.progress import _numbers_card  # noqa: E402
from app.bot.visual_models import VisualCard  # noqa: E402
from app.config import Settings, test_settings  # noqa: E402
from scripts.build_static_visual_cards import static_cards  # noqa: E402


def cards() -> Iterator[VisualCard]:
    yield from static_cards()
    for score in (None, 0, 1, 2):
        yield written_result_card(score)
    for written in (False, True):
        token = test_settings.set(Settings(_env_file=None, oge_part2_enabled=written))
        try:
            yield _numbers_card(journal_origin="history:0")
            yield _numbers_card(journal_origin="errors:0")
            yield welcome_card()
        finally:
            test_settings.reset(token)
    # A session changes the keyboard and eligible speech, never the displayed session data.
    for card in (main_menu_card(has_session=True),):
        for phrase, pose in (("BOP-114", "peek-right-horizontal"), ("BOP-116", "coffee-left")):
            yield replace(card, voice=restore_voice(phrase, pose), personalized=False)
        yield replace(card, personalized=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    STATIC.mkdir(parents=True, exist_ok=True)
    records = {}
    scenes = {}
    for card in cards():
        for variant in static_variants(card):
            scene = project(variant)
            scenes[static_path(variant, scene)] = scene
    for path, scene in scenes.items():
        data = render(scene)
        if args.check:
            if not path.is_file():
                raise SystemExit(f"Missing V3 static PNG: {path.name}")
            with Image.open(path) as old, Image.open(BytesIO(data)) as fresh:
                if (old.size != fresh.size or old.mode != fresh.mode
                        or ImageChops.difference(old, fresh).getbbox() is not None):
                    raise SystemExit(f"Out of date V3 static PNG: {path.name}")
        else:
            path.write_bytes(data)
            path.chmod(0o644)
        records[path.name] = sha256(path.read_bytes()).hexdigest()
    manifest = STATIC / "manifest.json"
    payload = json.dumps(records, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    old = set(STATIC.glob("*.png")) - scenes.keys()
    if args.check:
        if manifest.read_text() != payload or old:
            raise SystemExit("V3 static manifest differs from the catalogue")
    else:
        manifest.write_text(payload)
        manifest.chmod(0o644)
        for path in old:
            path.unlink()
    print(f"{len(records)} V3 static PNGs")


if __name__ == "__main__":
    main()
