"""Prepare the approved bop poses used by the bot, preserving source files."""

import hashlib
import json
from pathlib import Path
from typing import cast

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "docs/design/bop-character"
DESTINATION = ROOT / "app/bot/visual_assets/bop"
TRANSPARENT_ORIGINALS = ("phone-happy", "tablet-focused", "thinking", "point-left")
CLEANED_ORIGINALS = (
    "arms-crossed-confident", "coffee-right", "victory-fist", "coffee-left",
    "peek-right-down", "peek-right-horizontal", "peek-bottom-up",
    "hands-on-head-confused", "shrug-skeptical",
)
POSES = TRANSPARENT_ORIGINALS + CLEANED_ORIGINALS
MAX_SIDE = 640
PROOF = ROOT / "reports/bop-assets/edge-proof.png"


def remove_white_background(image: Image.Image) -> Image.Image:
    """Isolate a silhouette and remove white matte from its JPEG contours."""
    red, green, blue = image.split()
    darkest_channel = ImageChops.darker(ImageChops.darker(red, green), blue)
    white_pixels = darkest_channel.point(lambda value: 255 if value >= 235 else 0)
    connected = ImageOps.expand(white_pixels, border=1, fill=255)
    ImageDraw.floodfill(connected, (0, 0), 128)
    foreground = connected.crop((1, 1, image.width + 1, image.height + 1)).point(
        lambda value: 0 if value == 128 else 255
    )

    # Keep the matte estimation local so pale hair and light fabric stay opaque inside.
    interior = foreground.filter(ImageFilter.MinFilter(5))
    extent = foreground.filter(ImageFilter.MaxFilter(5))
    fringe = ImageChops.subtract(extent, interior)
    local_darkest = darkest_channel.filter(ImageFilter.MinFilter(5))
    result = image.convert("RGBA")
    result.putalpha(interior)
    original_pixels = image.load()
    fringe_pixels = fringe.load()
    darkest_pixels = darkest_channel.load()
    local_pixels = local_darkest.load()
    output_pixels = result.load()
    assert original_pixels and fringe_pixels and darkest_pixels and local_pixels and output_pixels
    for y in range(image.height):
        for x in range(image.width):
            if not fringe_pixels[x, y]:
                continue
            value = cast(int, darkest_pixels[x, y])
            neighbor = cast(int, local_pixels[x, y])
            opacity = (255 - value) / max(30, 255 - neighbor)
            alpha = min(255, round(opacity * 255))
            if alpha < 8:
                continue
            rgb = tuple(
                max(0, round(255 - (255 - channel) * 255 / alpha))
                for channel in cast(tuple[int, int, int], original_pixels[x, y])
            )
            output_pixels[x, y] = (*rgb, alpha)
    return result


def clean_pose(pose: str, source: Image.Image) -> Image.Image:
    if pose in {"arms-crossed-confident", "shrug-skeptical"}:
        if pose == "shrug-skeptical":
            # Keep both palms and the chest print in the waist-up crop.
            source = source.crop((0, 0, source.width, 1245))
        image = remove_white_background(source)
    else:
        image = source.copy()
        # Clear the diffuse near-transparent background and normalize solid source alpha.
        solid = 250 if pose == "peek-bottom-up" else 254
        alpha = image.getchannel("A").point(
            lambda value: 0 if value < 8 else 255 if value >= solid else value
        )
        if pose == "peek-bottom-up":
            # Keep the existing antialiased finger tips under the source ledge.
            # The lower band is otherwise residue from the drawn ledge and its shadow.
            keep = Image.new("L", image.size)
            draw = ImageDraw.Draw(keep)
            draw.rectangle((0, 0, image.width - 1, 986), fill=255)
            draw.rectangle((238, 987, 476, image.height - 1), fill=255)
            draw.rectangle((1059, 987, 1292, image.height - 1), fill=255)
            alpha = ImageChops.multiply(alpha, keep)
        image.putalpha(alpha)
        if pose == "victory-fist":
            # Crop at the waist. The raised fist, hair and visor belong in the same frame.
            image = image.crop((0, 0, image.width, 750))

    bounds = image.getchannel("A").getbbox()
    if bounds is None:
        raise ValueError(f"Empty silhouette: {pose}")
    return image.crop(bounds)


def write_edge_proof() -> None:
    cell_width, cell_height = 179, 140
    columns = 4
    rows = (len(POSES) + columns - 1) // columns
    proof = Image.new("RGB", (columns * cell_width, 2 * rows * cell_height), "white")
    draw = ImageDraw.Draw(proof)
    for index, pose in enumerate(POSES):
        with Image.open(DESTINATION / f"{pose}.png") as image:
            image.thumbnail((115, 116), Image.Resampling.LANCZOS)
            for row, background in enumerate(("#f8f4e9", "#16191d")):
                x, y = index % columns * cell_width, (index // columns * 2 + row) * cell_height
                draw.rectangle((x, y, x + cell_width - 1, y + cell_height - 1), fill=background)
                proof.paste(image, (x + (cell_width - image.width) // 2,
                                    y + cell_height - image.height), image)
                draw.text((x + 8, y + 6), pose, fill="#171717" if row == 0 else "white")
    PROOF.parent.mkdir(parents=True, exist_ok=True)
    proof.save(PROOF, format="PNG", optimize=True)
    print(f"Edge proof: {PROOF.relative_to(ROOT)}")


def main() -> None:
    manifest = json.loads((LIBRARY / "approved-assets-2026-11-26.json").read_text(encoding="utf-8"))
    imported = [
        item for item in manifest["assets"] + manifest["design_references"]
        if item.get("github_binary_status") == "imported"
    ]
    if len(imported) != 21:
        raise ValueError(f"Expected 21 imported originals, found {len(imported)}")
    for item in imported:
        source = ROOT / item["repository_path"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Original checksum mismatch: {source}")
        if source.stat().st_size != item["bytes"]:
            raise ValueError(f"Original size mismatch: {source}")
        with Image.open(source) as original:
            if original.size != (item["width"], item["height"]) or original.mode != item["mode"]:
                raise ValueError(f"Original image properties mismatch: {source}")
    print("Verified 21 imported originals against the manifest")
    sources = {Path(item["filename"]).stem: item for item in manifest["assets"]}
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for pose in POSES:
        item = sources[pose]
        if item["status"] != "approved":
            raise ValueError(f"Pose is not approved: {pose}")
        if pose in TRANSPARENT_ORIGINALS and item.get("runtime_ready") is False:
            raise ValueError(f"Pose requires cleanup: {pose}")
        source = ROOT / item["repository_path"]
        with Image.open(source) as original:
            image = clean_pose(pose, original) if pose in CLEANED_ORIGINALS else original
            if image.mode != "RGBA" or image.getchannel("A").getextrema() != (0, 255):
                raise ValueError(f"Pose lacks full transparency: {source}")
            width, height = image.size
            size = (round(width * MAX_SIDE / max(width, height)),
                    round(height * MAX_SIDE / max(width, height)))
            prepared = image.resize(size, Image.Resampling.LANCZOS)
            output = DESTINATION / f"{pose}.png"
            prepared.save(output, format="PNG", optimize=True)
        print(f"{pose}: {size[0]}x{size[1]}, {output.stat().st_size} bytes, "
              f"sha256 {hashlib.sha256(output.read_bytes()).hexdigest()}")

    write_edge_proof()


if __name__ == "__main__":
    main()
