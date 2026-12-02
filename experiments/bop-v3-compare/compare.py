"""Produce PNG evidence, a self-contained gallery and uncached rendering samples."""

import argparse
import asyncio
import json
from base64 import b64encode
from dataclasses import asdict, replace
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from time import perf_counter

from components import HERE, LINKED_ASSETS
from direct import DirectRenderer
from fixtures import sample_scenes
from PIL import Image, ImageDraw, ImageFont
from raster import Engine, bake_layers
from runtime import html_document

METHODS = {"chromium": "Chromium CDP", "svg": "Компонентный SVG", "layers": "PNG-слои"}
REPRESENTATIVE = dict(zip(("menu", "catalogue", "overview", "progress", "result", "journal"),
                          ("menu-coffee", "catalogue", "overview", "progress-comment",
                           "result-hard", "journal"), strict=True))
REDUCED = {"progress-comment", "result-hard", "journal"}


def cpu_usage():
    path = Path("/sys/fs/cgroup/cpu.stat")
    return int(dict(line.split() for line in path.read_text().splitlines())["usage_usec"])


async def capture(option):
    LINKED_ASSETS.set(True)
    cases = await sample_scenes()
    option.out.mkdir(parents=True, exist_ok=True)
    (option.out / "fixtures.json").write_text(json.dumps(
        [asdict(scene) for scene in cases], ensure_ascii=False, indent=2,
    ) + "\n")
    engine = Engine(option.engine, option.width, option.layers)
    renderer = DirectRenderer(width=option.width) if option.engine == "chromium" else None
    samples = []

    async def create(scene, phase):
        cpu = cpu_usage() if option.dedicated_cgroup else None
        start = perf_counter()
        if renderer:
            html = html_document(scene.markup)
            prepared = perf_counter()
            png = await renderer.render(html)
            timing = {**renderer.capture_timing, "prepare_ms": (prepared-start)*1000,
                      "render_ms": (perf_counter()-start)*1000, "png_bytes": len(png)}
        else:
            png, timing = engine.render(scene.markup)
            timing["thread_cpu_ms"] = timing.pop("cpu_ms")
        if cpu is not None:
            timing["cpu_ms"] = (cpu_usage()-cpu)/1000
        if phase:
            samples.append({"phase": phase, "family": scene.family, "scene": scene.name, **timing})
        return png

    try:
        if option.preview:
            folder = option.out / f"png-{option.width}" / option.engine
            folder.mkdir(parents=True, exist_ok=True)
            selected = cases if option.width == 1000 else [s for s in cases if s.name in REDUCED]
            for scene in selected:
                png = await create(scene, None)
                with Image.open(BytesIO(png)) as image:
                    assert image.width == option.width and 0 < image.height <= 4000
                    image.verify()
                (folder / f"{scene.name}.png").write_bytes(png)
        if option.repeat:
            for family, name in REPRESENTATIVE.items():
                if option.family and family != option.family:
                    continue
                case = next(scene for scene in cases if scene.name == name)
                await create(case, "first")
                seen = set()
                for index in range(option.repeat):
                    # The first paragraph is the subtitle in all six representative scenes.
                    markup = case.markup.replace("</p>", f" · {index+1:02}</p>", 1)
                    png = await create(replace(case, markup=markup), "warm")
                    digest = sha256(png).hexdigest()
                    assert digest not in seen, (family, option.engine, index)
                    seen.add(digest)
                    samples[-1]["png_sha256"] = digest
    finally:
        if renderer:
            await renderer.close()
    if samples:
        path = option.out / f"micro-{option.engine}-{option.family or 'all'}-{option.width}.json"
        cpu_limit = Path("/sys/fs/cgroup/cpu.max")
        path.write_text(json.dumps({
            "engine": option.engine, "width": option.width, "samples": samples,
            "cpu_max": cpu_limit.read_text().strip() if cpu_limit.exists() else None,
            "dedicated_cgroup": option.dedicated_cgroup,
            "fresh_process_per_family": bool(option.family),
        }, ensure_ascii=False, indent=2) + "\n")


def previews(out):
    cases = json.loads((out / "fixtures.json").read_text())
    sections = []
    options = []
    font = ImageFont.truetype(HERE / "fonts/Onest.ttf", 17)
    sheets = out / "comparison"
    sheets.mkdir(exist_ok=True)
    for scene in cases:
        for width in ((1000, 800) if scene["name"] in REDUCED else (1000,)):
            figures, pngs = [], []
            slug = f'{scene["name"]}-{width}'
            name = escape(scene["title"])
            options.append(f'<option value="{slug}">{name} · {width} px</option>')
            for method, label in METHODS.items():
                path = out / f"png-{width}/{method}/{scene['name']}.png"
                with Image.open(path) as image:
                    preview = image.convert("RGB").resize(
                        (346, round(image.height*346/image.width)), Image.Resampling.LANCZOS
                    )
                data = BytesIO()
                preview.save(data, format="WEBP", lossless=True, method=4)
                url = "data:image/webp;base64," + b64encode(data.getvalue()).decode()
                pngs.append((label, preview))
                figures.append(
                    f'<figure><figcaption>{label}</figcaption><a href="{path.relative_to(out)}">'
                    f'<img src="{url}" width="346" height="{preview.height}" '
                    f'alt="{name} · {label}"></a></figure>'
                )
            sections.append(f'<section id="{slug}" hidden>{"".join(figures)}</section>')
            sheet = Image.new("RGB", (1090, 55+max(p.height for _, p in pngs)), "#e8e9ed")
            draw = ImageDraw.Draw(sheet)
            for i, (label, png) in enumerate(pngs):
                x = 14+i*360
                draw.text((x, 12), label, font=font, fill="#1b1b20")
                sheet.paste(png, (x, 42))
            sheet.save(sheets / f"{slug}.webp", lossless=True, method=4)
    html = (
        '<!doctype html><html lang="ru"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>bop Math V3 · рендереры</title><style>'
        'body{margin:0;background:#e8e9ed;color:#1b1b20;font:16px system-ui}'
        'main{padding:18px;max-width:1120px;margin:auto} h1{font-size:23px;margin:0 0 12px}'
        'label{display:block;margin-bottom:16px}select{font:inherit;padding:5px;max-width:100%}'
        'section:not([hidden]){display:flex;gap:14px;overflow-x:auto;align-items:flex-start}'
        'figure{margin:0;flex:0 0 346px}figcaption{font-weight:600;margin-bottom:7px}'
        'img{display:block;width:346px;height:auto}</style><main><h1>bop Math V3</h1>'
        f'<label>Карточка <select>{"".join(options)}</select></label>{"".join(sections)}</main>'
        '<script>const s=document.querySelector("select"); function show(){'
        'for(const p of document.querySelectorAll("section"))p.hidden=p.id!==s.value;'
        'history.replaceState(null,"","#"+s.value)}'
        'if(document.getElementById(location.hash.slice(1)))s.value=location.hash.slice(1);'
        's.addEventListener("change",show);show()</script></html>'
    )
    (out / "index.html").write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--width", type=int, default=1000)
    parser.add_argument("--engine", choices=tuple(METHODS))
    parser.add_argument("--layers", type=Path, default=Path("/opt/bop/layers"))
    parser.add_argument("--repeat", type=int, default=0)
    parser.add_argument("--family", choices=tuple(REPRESENTATIVE))
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--gallery", action="store_true")
    parser.add_argument("--bake", action="store_true")
    parser.add_argument("--dedicated-cgroup", action="store_true")
    option = parser.parse_args()
    if option.dedicated_cgroup:
        assert Path("/sys/fs/cgroup/cpu.max").read_text().strip() == "100000 100000"
    if option.bake:
        bake_layers(option.layers, option.width)
    elif option.gallery:
        previews(option.out)
    else:
        asyncio.run(capture(option))


if __name__ == "__main__":
    main()
