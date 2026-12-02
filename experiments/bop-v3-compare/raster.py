"""Render one positioned component tree as SVG or as composited transparent layers."""

from base64 import b64encode
from functools import cached_property, lru_cache
from html import escape
from io import BytesIO
from math import cos, pi, sin
from pathlib import Path
from time import perf_counter, thread_time

from components import HERE, ICONS, POSES
from geometry import Layout, W, color, font
from PIL import Image, ImageDraw

ASSETS = Path("/opt/bop/assets")
LAYERS = Path("/opt/bop/layers")
ART = ASSETS / "art" if (ASSETS / "art").is_dir() else POSES


@lru_cache(maxsize=4)
def source_art(pose):
    with Image.open(ART / f"{pose}.png") as file:
        image = file.convert("RGBA")
    return image.crop(image.getbbox())


def rounded(x, y, w, h, radius, fill, extra=""):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{color(fill)}" {extra}/>')


def icon(name):
    strokes = ICONS[name].replace('class="ink"', f'stroke="{color("accent-ink")}" stroke-width="3"')
    return (f'<g fill="none" stroke="{color("ink")}" stroke-width="2" '
            f'stroke-linejoin="round" stroke-linecap="round">{strokes}</g>')


def arc(width, x=0, y=0, fill="skip", portion=1):
    if not portion:
        return ""
    unit = width/192
    radius = 84*unit
    cx, cy = x+96*unit, y+96*unit
    angle = pi*(1-portion)
    end_x, end_y = cx+radius*cos(angle), cy-radius*sin(angle)
    return (f'<path d="M{x+12*unit} {cy} A{radius} {radius} 0 0 1 {end_x} {end_y}" '
            f'fill="none" stroke="{color(fill)}" stroke-width="{13*unit}"/>')


def bubble_tail(horizontal):
    if horizontal:
        path = "M 6 1 L 1 5 L 6 10"
    else:
        path = "M 1 2 L 5.5 9 L 10 2"
    return f'<path d="{path}" fill="{color("paper")}" stroke="{color("bubble")}"/>'


def svg_document(width, height, body, defs=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">{defs}{body}</svg>'
    )


def frame(y):
    return rounded(.5, .5, W-1, y-1, 16.5, "paper", f'stroke="{color("edge")}"')


def bubble_box(x, y, w, h):
    return rounded(x+.5, y+.5, w-1, h-1, 11, "paper", f'stroke="{color("bubble")}"')


def indicator(x, y, mark):
    palette = {"gap": "accent-ink", "working": "other", "mastered": "ink"}
    fill = "paper" if mark == "gap" else palette[mark]
    stroke = f'stroke="{color(palette[mark])}" stroke-width="2"' if mark == "gap" else ""
    return f'<circle cx="{x+5}" cy="{y+5}" r="4.3" fill="{color(fill)}" {stroke}/>'


PATTERN = (f'<defs><pattern id="skip" width="8" height="8" patternTransform="rotate(40)" '
           f'patternUnits="userSpaceOnUse">{rounded(0, 0, 8, 8, 0, "hatch_base")}'
           f'{rounded(0, 0, 4, 8, 0, "hatch")}</pattern></defs>')


def encode(image):
    file = BytesIO()
    image.save(file, format="PNG", compress_level=3)
    return file.getvalue()


@lru_cache(maxsize=12)
def portrait(pose, width, height):
    return source_art(pose).resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=12)
def portrait_svg(pose, width, height):
    return b64encode(encode(portrait(pose, width, height))).decode()


@lru_cache(maxsize=36)
def load_layer(directory, width, name):
    with Image.open(directory / str(width) / f"{name}.png") as image:
        return image.convert("RGBA")


class Engine:
    def __init__(self, mode, width=1000, layers=LAYERS):
        self.mode = mode
        self.width = width
        self.scale = width/W
        self.layers = layers

    @cached_property
    def art_sizes(self):
        result = {}
        for file in sorted(ART.glob("*.png")):
            if ART == POSES:
                result[file.stem] = source_art(file.stem).size
            else:
                with Image.open(file) as asset:
                    result[file.stem] = asset.size
        return result

    def svg(self, height, commands):
        parts = [rounded(0, 0, W, height, 0, "matte"), frame(height)]
        for kind, a in commands:
            if kind == "text":
                x, y, value, family, size, weight, tone = a
                italic = 'font-style="italic"' if value == "bop Math" else ""
                parts.append(f'<text x="{x}" y="{y}" fill="{color(tone)}" font-family="{family}" '
                             f'font-size="{size}" font-weight="{weight}" {italic}>'
                             f'{escape(value)}</text>')
            elif kind == "rect":
                parts.append(rounded(*a))
            elif kind == "art":
                pose, x, y, w, h = a
                payload = portrait_svg(pose, round(w*self.scale), round(h*self.scale))
                parts.append(f'<image x="{x}" y="{y}" width="{w}" height="{h}" '
                             f'xlink:href="data:image/png;base64,{payload}"/>')
            elif kind == "bubble":
                x, y, w, h, horizontal = a
                tx, ty = (x-5, y+h*.45) if horizontal else (x+w*.55, y+h-2)
                parts.append(bubble_box(x, y, w, h))
                parts.append(f'<g transform="translate({tx} {ty})">{bubble_tail(horizontal)}</g>')
            elif kind == "arc":
                x, y, width, portion = a
                parts.extend((arc(width, x, y), arc(width, x, y, "accent", portion)))
            elif kind == "icon":
                name, x, y, size = a
                parts.append(f'<g transform="translate({x} {y}) scale({size/58})">{icon(name)}</g>')
            elif kind == "indicator":
                parts.append(indicator(*a))
            elif kind == "segment":
                x, y, w, h, tone, skew = a
                extra = f'transform="translate({y*.19} 0) skewX(-11)"' if skew else ""
                fill = "url(#skip)" if tone == "hatch" else tone
                parts.append(rounded(x, y, w, h, 3 if skew else 2, fill, extra))
        return svg_document(W, height, "".join(parts), PATTERN)

    def layer(self, name):
        return load_layer(self.layers, self.width, name)

    def fit_layer(self, name, size, border):
        """Nine-slice a ready component, keeping corners and edges at native scale."""
        tile = self.layer(name)
        tw, th = tile.size
        w, h = size
        border = min(border, w//2, h//2)
        source_x, source_y = (0, border, tw-border, tw), (0, border, th-border, th)
        target_x, target_y = (0, border, w-border, w), (0, border, h-border, h)
        out = Image.new("RGBA", size)
        for i in range(3):
            for j in range(3):
                left, top = target_x[i], target_y[j]
                new_size = target_x[i+1]-left, target_y[j+1]-top
                if min(new_size) == 0:
                    continue
                piece = tile.crop((source_x[i], source_y[j], source_x[i+1], source_y[j+1]))
                if piece.size != new_size:
                    piece = piece.resize(new_size, Image.Resampling.NEAREST)
                out.paste(piece, (left, top))
        return out

    def composite(self, height, commands):
        def px(n):
            return round(n*self.scale)

        image = Image.new("RGB", (self.width, px(height)), color("matte"))
        frame_image = self.fit_layer("frame", image.size, px(18))
        image.paste(frame_image, (0, 0), frame_image)
        draw = ImageDraw.Draw(image)

        def place(layer, x, y):
            image.paste(layer, (px(x), px(y)), layer)

        for kind, a in commands:
            if kind == "text":
                x, y, text, family, size, weight, tone = a
                if text == "bop Math":
                    place(self.layer("wordmark"), x, y-19)
                else:
                    draw.text((px(x), px(y)), text, font=font(family, px(size), weight),
                              anchor="ls", fill=color(tone))
            elif kind == "rect":
                x, y, w, h, r, tone = a
                if px(w) and px(h):
                    draw.rounded_rectangle((px(x), px(y), px(x+w)-1, px(y+h)-1),
                                           px(r), fill=color(tone))
            elif kind == "art":
                pose, x, y, w, h = a
                place(portrait(pose, px(w), px(h)), x, y)
            elif kind == "bubble":
                x, y, w, h, horizontal = a
                place(self.fit_layer("bubble", (px(w), px(h)), px(12)), x, y)
                if horizontal:
                    place(self.layer("tail-left"), x-5, y+h*.45)
                else:
                    place(self.layer("tail-bottom"), x+w*.55, y+h-2)
            elif kind == "icon":
                name, x, y, size = a
                resized = self.layer(name).resize((px(size), px(size)), Image.Resampling.LANCZOS)
                place(resized, x, y)
            elif kind == "indicator":
                x, y, mark = a
                place(self.layer(f"indicator-{mark}"), x, y)
            elif kind == "segment":
                self.segment(image, *a)
            elif kind == "arc":
                x, y, width, portion = a
                place(self.layer(f"arc-{int(width)}"), x, y)
                unit = width/192
                if portion:
                    draw.arc((px(x+5.5*unit), px(y+5.5*unit),
                              px(x+186.5*unit), px(y+186.5*unit)),
                             180, 180+180*portion, color("accent"), width=px(13*unit))
        return image

    def segment(self, image, x, y, width, height, tone, skew):
        w, h = max(1, round(width*self.scale)), max(1, round(height*self.scale))
        if tone == "hatch" or skew:
            shift = round(h*.19) if skew else 0
            mask = Image.new("L", (w+shift, h))
            ImageDraw.Draw(mask).polygon(((shift, 0), (w+shift-1, 0), (w-1, h-1), (0, h-1)),
                                         fill=255)
            if tone == "hatch":
                strip = self.layer("hatch")
                region = Image.new("RGB", mask.size)
                for pos in range(0, mask.width, strip.width):
                    region.paste(strip, (pos, 0), strip)
                fill = region
            else:
                fill = color(tone)
            a, b = round(x*self.scale)-shift//2, round(y*self.scale)
            image.paste(fill, (a, b, a+mask.width, b+mask.height), mask)
        else:
            a, b = round(x*self.scale), round(y*self.scale)
            ImageDraw.Draw(image).rounded_rectangle((a, b, a+w-1, b+h-1),
                                                     radius=3, fill=color(tone))

    def render(self, markup):
        start, cpu = perf_counter(), thread_time()
        layout = Layout(markup, self.art_sizes)
        parsed = perf_counter()
        height, commands = layout.build()
        positioned = perf_counter()
        if self.mode == "svg":
            from rsvg import rasterizer

            svg = self.svg(height, commands)
            prepared = perf_counter()
            image = rasterizer(HERE / "fonts").rasterize(
                svg, self.width, round(height*self.scale)
            )
        elif self.mode == "layers":
            prepared = perf_counter()
            image = self.composite(height, commands)
        else:
            raise ValueError(f"Unknown renderer {self.mode}")
        rasterized = perf_counter()
        png = encode(image)
        end = perf_counter()
        return png, {
            "prepare_ms": 1000*(parsed-start + prepared-positioned),
            "layout_ms": 1000*(positioned-parsed),
            "raster_ms": 1000*(rasterized-prepared),
            "encode_ms": 1000*(end-rasterized),
            "render_ms": 1000*(end-start),
            "cpu_ms": 1000*(thread_time()-cpu),
            "png_bytes": len(png),
        }


def bake_layers(directory, width):
    """Produce the transparent assets once. Runtime just stretches or composites them."""
    from rsvg import rasterizer

    target = directory / str(width)
    target.mkdir(parents=True, exist_ok=True)
    raster = rasterizer(HERE / "fonts")
    definitions = {
        "frame": (W, 42, frame(42)),
        "wordmark": (105, 27, '<text x="0" y="19" font-family="Onest" font-size="19" '
                     'font-weight="720" font-style="italic" fill="#9f3600">bop Math</text>'),
        **{f"indicator-{name}": (11, 11, indicator(0, 0, name))
           for name in ("gap", "working", "mastered")},
        "bubble": (32, 32, bubble_box(0, 0, 32, 32)),
        "tail-left": (7, 11, bubble_tail(True)),
        "tail-bottom": (11, 10, bubble_tail(False)),
        "hatch": (64, 32, rounded(0, 0, 64, 32, 0, "url(#skip)")),
        **{name: (58, 58, icon(name)) for name in ICONS},
        **{f"arc-{n}": (n, n*103/192, arc(n)) for n in (164, 185)},
    }
    for name, (w, h, markup) in definitions.items():
        source = svg_document(w, h, markup, PATTERN)
        image = raster.rasterize(source, round(w*width/W), round(h*width/W), transparent=True)
        (target / f"{name}.png").write_bytes(encode(image))
