"""Prebuild the supported V3 catalogue variants using the shared lab renderer."""

import asyncio
import json
import sys
from dataclasses import replace
from hashlib import sha256
from itertools import product
from pathlib import Path

from components import LINKED_ASSETS, catalogue
from runtime import Renderer, html_document

from app.bot.bop_voice import voice_candidates
from app.bot.menu import number_card
from app.config import Settings, test_settings


async def build(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    settings = test_settings.set(Settings(_env_file=None, oge_part2_enabled=True))
    linked = LINKED_ASSETS.set(True)
    manifests = {}
    try:
        for flags in product((False, True), repeat=3):
            seven, eleven, thirteen = flags
            card, _ = number_card(
                include_task7=seven, include_task11=eleven, include_task13=thirteen, v3=True,
            )
            for voice in voice_candidates(card):
                html = html_document(catalogue(replace(card, voice=voice)))
                key = sha256(html.encode()).hexdigest()
                png = await renderer.render(html)
                (directory / f"{key}.png").write_bytes(png)
                manifests[key] = {"flags": flags, "pose": voice.asset, "bytes": len(png)}
        if not manifests:
            raise RuntimeError("No prebuilt catalogues")
        (directory / "manifest.json").write_text(json.dumps(manifests, indent=2) + "\n")
    finally:
        test_settings.reset(settings)
        LINKED_ASSETS.reset(linked)
        await renderer.close()


if __name__ == "__main__":
    asyncio.run(build(Path(sys.argv[1])))
