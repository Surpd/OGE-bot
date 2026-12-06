"""Use the same DejaVu glyphs when Pillow cannot find the system font."""

from importlib.resources import as_file, files

from PIL import ImageFont


def diagram_font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        bundled = files("matplotlib").joinpath("mpl-data", "fonts", "ttf", "DejaVuSans.ttf")
        # Load the bytes so the font remains valid when a package resource is extracted.
        with as_file(bundled) as path, path.open("rb") as source:
            return ImageFont.truetype(source, size)
