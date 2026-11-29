"""Prepare the approved bop poses used by the bot, preserving source files."""

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "docs/design/bop-character"
DESTINATION = ROOT / "app/bot/visual_assets/bop"
POSES = ("phone-happy", "tablet-focused", "thinking", "point-left")
MAX_SIDE = 640
PROOF = ROOT / "reports/bop-assets/edge-proof.png"


def main() -> None:
    manifest = json.loads((LIBRARY / "approved-assets-2026-11-26.json").read_text(encoding="utf-8"))
    imported = [item for item in manifest["assets"] + manifest["design_references"]
                if item.get("github_binary_status") == "imported"]
    if len(imported) != 21:
        raise ValueError(f"Expected 21 imported originals, found {len(imported)}")
    for item in imported:
        source = ROOT / item["repository_path"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Original checksum mismatch: {source}")
        if source.stat().st_size != item["bytes"]:
            raise ValueError(f"Original size mismatch: {source}")
        with Image.open(source) as image:
            if image.size != (item["width"], item["height"]) or image.mode != item["mode"]:
                raise ValueError(f"Original image properties mismatch: {source}")
    print("Verified 21 imported originals against the manifest")
    sources = {item["filename"]: item for item in manifest["assets"]}
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for pose in POSES:
        item = sources[f"{pose}.png"]
        if item["status"] != "approved" or item.get("runtime_ready") is False:
            raise ValueError(f"Pose is not approved and technically usable: {pose}")
        source = ROOT / item["repository_path"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Source checksum mismatch: {source}")
        with Image.open(source) as image:
            if image.mode != "RGBA" or image.getchannel("A").getextrema() != (0, 255):
                raise ValueError(f"Pose lacks full transparency: {source}")
            width, height = image.size
            size = (round(width * MAX_SIDE / max(width, height)),
                    round(height * MAX_SIDE / max(width, height)))
            prepared = image.resize(size, Image.Resampling.LANCZOS)
            prepared.save(DESTINATION / f"{pose}.png", format="PNG", optimize=True)
        output = DESTINATION / f"{pose}.png"
        print(f"{pose}: {size[0]}x{size[1]}, {output.stat().st_size} bytes, "
              f"sha256 {hashlib.sha256(output.read_bytes()).hexdigest()}")

    proof = Image.new("RGB", (4 * 280, 2 * 340), "white")
    draw = ImageDraw.Draw(proof)
    for column, pose in enumerate(POSES):
        with Image.open(DESTINATION / f"{pose}.png") as image:
            thumbnail = image.copy()
            thumbnail.thumbnail((258, 290), Image.Resampling.LANCZOS)
            for row, background in enumerate(("#f8f4e9", "#16191d")):
                x, y = column * 280, row * 340
                draw.rectangle((x, y, x + 279, y + 339), fill=background)
                proof.paste(thumbnail, (x + (280 - thumbnail.width) // 2,
                                        y + 36 + (290 - thumbnail.height) // 2), thumbnail)
                draw.text((x + 8, y + 9), pose, fill="#171717" if row == 0 else "white")
    PROOF.parent.mkdir(parents=True, exist_ok=True)
    proof.save(PROOF, format="PNG", optimize=True)
    print(f"Edge proof: {PROOF.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
