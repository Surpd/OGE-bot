"""Prebuild the supported V3 catalogue variants using the shared lab renderer."""

import asyncio
import json
import sys
from dataclasses import replace
from hashlib import sha256
from itertools import product
from pathlib import Path

from components import LINKED_ASSETS, catalogue, catalogue_v3, document
from runtime import create_renderer, html_document

from app.bot.adaptive import area_card
from app.bot.bop_voice import voice_candidates
from app.bot.menu import number_card
from app.config import Settings, test_settings


async def build(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    renderer = create_renderer(render_timeout=50)
    settings = test_settings.set(Settings(_env_file=None, oge_part2_enabled=True))
    linked = LINKED_ASSETS.set(True)
    manifests = {}
    try:
        cards = {"adaptive": catalogue_v3(area_card()[0])}
        for seven, eleven, thirteen in product((False, True), repeat=3):
            values = (seven, eleven, thirteen)
            name = "legacy-" + "".join(str(int(flag)) for flag in values)
            cards[name] = number_card(
                include_task7=seven, include_task11=eleven, include_task13=thirteen, v3=True,
            )[0]
        for name, card in cards.items():
            for voice in voice_candidates(card):
                variant = replace(card, voice=voice)
                html = html_document(catalogue(variant))
                key = sha256(html.encode()).hexdigest()
                if key in manifests:
                    manifests[key]["routes"].append(name)
                    continue
                inline = LINKED_ASSETS.set(False)
                try:
                    inline_bytes = len(document(card.title, catalogue(variant)).encode())
                finally:
                    LINKED_ASSETS.reset(inline)
                png = await renderer.render(html)
                (directory / f"{key}.png").write_bytes(png)
                entry = manifests.setdefault(key, {
                    "routes": [], "pose": voice.asset, "bytes": len(png),
                    "html_bytes": len(html.encode()), "inline_bytes": inline_bytes,
                })
                entry["routes"].append(name)
        if not manifests:
            raise RuntimeError("No prebuilt catalogues")
        (directory / "manifest.json").write_text(json.dumps(manifests, indent=2) + "\n")
    finally:
        test_settings.reset(settings)
        LINKED_ASSETS.reset(linked)
        await renderer.close()


if __name__ == "__main__":
    asyncio.run(build(Path(sys.argv[1])))
