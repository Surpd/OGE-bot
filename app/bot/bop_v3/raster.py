"""Paint V3 components onto one RGB canvas using packaged transparent layers."""

from collections import OrderedDict
from collections.abc import Callable
from functools import cache, lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from app.bot.bop_v3.tokens import ASSETS, MAX_HEIGHT, PALETTE, SCALE, WIDTH, ScoreArc

DECODED_LIMIT = 8 * 1024 * 1024


class ImageLayers:
    """Used only by the single render worker. Account for decoded pixels."""

    def __init__(self) -> None:
        self.items: OrderedDict[tuple[object, ...], Image.Image] = OrderedDict()
        self.bytes = 0

    def get(self, key: tuple[object, ...], load: Callable[[], Image.Image]) -> Image.Image:
        if key in self.items:
            self.items.move_to_end(key)
            return self.items[key]
        image = load()
        size = image.width * image.height * len(image.getbands())
        if size <= DECODED_LIMIT:
            while self.bytes + size > DECODED_LIMIT:
                _, removed = self.items.popitem(last=False)
                self.bytes -= removed.width * removed.height * len(removed.getbands())
            self.items[key] = image
            self.bytes += size
        return image


layers = ImageLayers()


def px(size: float) -> int:
    return round(size * SCALE)


@lru_cache(maxsize=48)
def font(display: bool, size: int, weight: int) -> ImageFont.FreeTypeFont:
    name = "Oswald" if display else "Onest"
    face = ImageFont.truetype(
        str(ASSETS / "fonts" / f"{name}.ttf"), size, layout_engine=ImageFont.Layout.BASIC,
    )
    face.set_variation_by_axes([weight])
    return face


@cache
def artwork() -> dict[str, tuple[int, int, int, int]]:
    result = {}
    for path in sorted(ASSETS.with_name("bop").glob("*.png")):
        with Image.open(path) as image:
            if box := image.getchannel("A").getbbox():
                result[path.stem] = box
    return result


def portrait(pose: str, width: int, height: int) -> Image.Image:
    def load() -> Image.Image:
        with Image.open(ASSETS.with_name("bop") / f"{pose}.png") as source:
            return source.crop(artwork()[pose]).convert("RGBA").resize(
                (width, height), Image.Resampling.LANCZOS,
            )

    return layers.get(("pose", pose, width, height), load)


def layer(name: str) -> Image.Image:
    def load() -> Image.Image:
        with Image.open(ASSETS / "layers" / f"{name}.png") as source:
            return source.convert("RGBA")

    return layers.get(("layer", name), load)


def box(name: str, target: Image.Image, x: int, y: int, w: int, h: int, border: int) -> None:
    """Place fixed corners and stretch edges of an offline-generated layer."""
    tile = layer(name)
    border = min(border, w // 2, h // 2)
    tx, ty = (0, border, w - border, w), (0, border, h - border, h)
    sx = (0, border, tile.width - border, tile.width)
    sy = (0, border, tile.height - border, tile.height)
    for i in range(3):
        for j in range(3):
            size = tx[i + 1] - tx[i], ty[j + 1] - ty[j]
            if min(size) == 0:
                continue
            piece = tile.crop((sx[i], sy[j], sx[i + 1], sy[j + 1]))
            if piece.size != size:
                piece = piece.resize(size, Image.Resampling.NEAREST)
            target.paste(piece, (x + tx[i], y + ty[j]), piece)


# Canvas primitives form an internal display list. The Scene remains independent of pixels.
type Position = tuple[float, float]


class Canvas:
    def __init__(self, height: float) -> None:
        if not 0 < height <= MAX_HEIGHT:
            raise ValueError(f"V3 card height is out of range: {height:.0f}")
        self.image = Image.new("RGB", (WIDTH, px(height)), PALETTE["matte"])
        self.draw = ImageDraw.Draw(self.image)
        box("frame", self.image, 0, 0, *self.image.size, px(18))

    def text(
        self, x: float, y: float, value: str, size: float, weight: int,
        tone: str, display: bool,
    ) -> None:
        face = font(display, px(size), weight)
        self.draw.text((px(x), px(y)), value, font=face, anchor="ls", fill=PALETTE[tone])

    def rect(
        self, x: float, y: float, width: float, height: float, radius: float, tone: str,
    ) -> None:
        right, bottom = px(x + width) - 1, px(y + height) - 1
        if right >= px(x) and bottom >= px(y):
            self.draw.rounded_rectangle(
                (px(x), px(y), right, bottom), px(radius), fill=PALETTE[tone],
            )

    def place(self, image: Image.Image, x: float, y: float) -> None:
        self.image.paste(image, (px(x), px(y)), image)

    def stamp(self, name: str, x: float, y: float, size: float = 0) -> None:
        image = layer(name)
        if size:
            image = layers.get(("stamp", name, size), lambda: image.resize(
                (px(size), px(size)), Image.Resampling.LANCZOS,
            ))
        self.place(image, x, y)

    def portrait(self, pose: str, x: float, y: float, width: float, height: float) -> None:
        self.place(portrait(pose, px(width), px(height)), x, y)

    def bubble(self, x: float, y: float, width: float, height: float, horizontal: bool) -> None:
        box("bubble", self.image, px(x), px(y), px(width), px(height), px(12))
        if horizontal:
            self.stamp("tail-left", x - 5, y + height * .44)
        else:
            self.stamp("tail-bottom", x + width * .55, y + height - 2)

    def arc(self, x: float, y: float, geometry: ScoreArc, portion: float) -> None:
        right, bottom = px(x + geometry.diameter) - 1, px(y + geometry.diameter) - 1
        bounds = (px(x), px(y), right, bottom)
        stroke = px(geometry.stroke)
        self.draw.arc(bounds, 180, 360, PALETTE["line"], width=stroke)
        if portion:
            self.draw.arc(bounds, 180, 180 + 180 * portion, PALETTE["accent"], width=stroke)

    def hatch(self, x: float, y: float, width: float, height: float) -> None:
        w, h = max(1, px(width)), max(1, px(height))
        tile = layer("hatch")
        strip = Image.new("RGBA", (w, h))
        for pos in range(0, w, tile.width):
            strip.paste(tile, (pos, 0))
        self.place(strip, x, y)

    def png(self) -> bytes:
        stream = BytesIO()
        self.image.save(stream, format="PNG", compress_level=3)
        return stream.getvalue()
