"""Use the same DejaVu glyphs when Pillow cannot find the system font."""

from importlib.resources import as_file, files

from PIL import ImageFont


def diagram_font(
    size: int, *, bold: bool = False, bundled: bool = False,
) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    if not bundled:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    resource = files("matplotlib").joinpath("mpl-data", "fonts", "ttf", name)
    # Load the bytes so the font remains valid when a package resource is extracted.
    with as_file(resource) as path, path.open("rb") as source:
        return ImageFont.truetype(source, size)
