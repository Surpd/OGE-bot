"""Prepare the exact cropped art and local fonts used by V3 components."""

import shutil
import sys
from pathlib import Path

from components import FONTS, HERE, POSES, stylesheet
from PIL import Image


def main(destination: Path) -> None:
    (destination / "art").mkdir(parents=True, exist_ok=True)
    (destination / "fonts").mkdir(exist_ok=True)
    for source in sorted(POSES.glob("*.png")):
        with Image.open(source) as image:
            visible = image.getchannel("A").getbbox()
            if visible is None:
                raise ValueError(f"Empty Bop asset {source.name}")
            image.crop(visible).save(destination / "art" / source.name)
    (destination / "cards.css").write_text(stylesheet(linked=True), encoding="utf-8")
    for family in FONTS:
        shutil.copyfile(HERE / "fonts" / f"{family}.ttf", destination / "fonts" / f"{family}.ttf")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
