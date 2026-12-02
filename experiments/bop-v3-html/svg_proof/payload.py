import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import bop_v3_pilot  # noqa: E402

from app.bot.visual_models import pose_for_card  # noqa: E402


async def main():
    card, _ = (await bop_v3_pilot.scenes())["H"]
    h1 = bop_v3_pilot.variants("H", card)[0]
    print(json.dumps({"card": asdict(h1), "pose": pose_for_card(h1)}, ensure_ascii=False))

if __name__ == "__main__":
    asyncio.run(main())
