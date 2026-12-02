"""Build the standalone review of the second student card design study."""

import json
from base64 import b64encode
from functools import cache
from html import escape
from io import BytesIO
from pathlib import Path

from matplotlib import get_data_path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
INCUMBENT = HERE.parent / "bop-student-gallery"
CURRENT = {entry["name"]: entry for entry in json.loads(
    (INCUMBENT / "manifest.json").read_text(encoding="utf-8")
)["cases"]}
CATALOG = (
    ("N-A", "adaptive-number-picker", "Компактные плитки",
     "Номер и название собраны в отдельную ячейку. Практические задания видны отдельным рядом."),
    ("N-B", "adaptive-number-picker", "Редакционная сетка",
     "Открытые строки, общие колонки для номеров, знакомый ритм журнала."),
    ("N-C", "adaptive-number-picker", "Группы заданий",
     "Отдельные области практических заданий, алгебры и геометрии."),
    ("W-A", "adaptive-written-picker", "Три столбца × два ряда",
     "Сетка совпадает с порядком кнопок. Длинные названия переносятся."),
    ("W-B", "adaptive-written-picker", "Два столбца × три ряда",
     "Больше ширины на название. Порядок номеров читается слева направо."),
    ("PN-A", "progress-number-picker", "Выбор номера в прогрессе",
     "Общая сетка с названиями всех 25 номеров и отдельно обозначенной письменной частью."),
    ("T-A", "picker-recommended", "Рекомендация перед списком",
     "Реплика и конкретная цель собраны над списком. Все строки типов одинакового формата."),
    ("T-B", "picker-recommended", "Рекомендация внутри сетки",
     "Реплика находится над списком, цель выделена на строке обычной высоты."),
)
VARIANTS = {
    ident: dict(id=ident, current=current, title=title, note=note,
                art="point-left" if ident.startswith("T-") else "B1")
    for ident, current, title, note in CATALOG
}
VARIANTS.update({entry["id"]: entry for entry in json.loads(
    (HERE / "progress-study.json").read_text(encoding="utf-8")
)})
for key, title, description, art in (
    ("A", "Приглашение", "Боп обращён к ученику. Место для жеста выделено справа.", "A1"),
    ("B", "Редакционное меню", "Компактная реплика продолжает строку под заголовком.", "A2"),
    ("C", "Боп у края", "Персонаж держится за вертикальный край и смотрит на содержимое.", "B2"),
):
    for state, current in (
        ("menu", "main-menu"), ("resume", "main-menu-resume"), ("trainings", "trainings"),
    ):
        ident = f"M-{key}-{state}"
        VARIANTS[ident] = dict(id=ident, current=current, title=title, note=description, art=art)
VARIANTS.update({
    "S-A": dict(id="S-A", current="story-picker", title="Шесть согласованных иллюстраций",
                note="Проверка толщины линий и читаемости в прежней сетке сюжетов.", art="B1"),
    "E-A": dict(id="E-A", current="error-review-corrected", title="Спокойная реакция",
                note="Боп слева смотрит на итог учебного повтора. Реплика здесь опущена.",
                art="D1"),
    "M-fix": dict(id="M-fix", current="main-menu", title="Исправленное меню в PR",
                  note="Заголовок, подзаголовок и облачко занимают разные области."),
})
ART = (
    ("A1", "Открытое приглашение", "M-A-menu", 142),
    ("A2", "Короткое приветствие", "M-B-menu", 72),
    ("B1", "Указание на выбор", "N-B", 46),
    ("B2", "Выглядывание из-за края", "M-C-menu", 132),
    ("C1", "Аналитик с планшетом", "O-A", 57),
    ("C2", "Аналитик с блокнотом", "PW-A", 57),
    ("D1", "Приглашение к следующему шагу", "E-A", 56),
    ("D2", "Спокойное внимание", "R-weak", 67),
)


@cache
def embedded(path):
    with Image.open(path) as source, BytesIO() as data:
        width, height = source.size
        is_cutout = path.parent.name == "prepared"
        limit = 400 if is_cutout else 840
        if width > limit:
            source = source.resize((limit, round(height * limit / width)), Image.Resampling.LANCZOS)
        source.save(data, "WEBP", lossless=is_cutout, quality=94, method=5)
        return "data:image/webp;base64," + b64encode(data.getvalue()).decode(), width, height


def keyboard(labels):
    rows = ("<div class='key-row'>" + "".join(f"<span>{escape(label)}</span>" for label in row)
            + "</div>" for row in labels)
    return "<div class='keyboard' aria-label='Кнопки Telegram'>" + "".join(rows) + "</div>"


def frame(variant, label, path, base, jump):
    uri, width, height = embedded(path)
    caption = base.get("caption", "")
    caption_html = f"<p class='caption'>{escape(caption)}</p>" if caption else ""
    keys = keyboard(base["keyboard"])
    id_html = f'id="{jump}"' if jump else ""
    code = f"<span class='code'>{escape(variant)}</span>" if variant else ""
    return f"""
      <figure {id_html}>
        <figcaption>{code}<span>{escape(label)}</span></figcaption>
        <div class="chat" role="region" tabindex="0" aria-label="{escape(label)}">
          <div class="message">
            <img src="{uri}" width="{width}" height="{height}" loading="lazy"
              decoding="async" alt="{escape(label)}">
            {caption_html}{keys}
          </div>
        </div>
        <small class="measure" aria-hidden="true"></small>
      </figure>"""


def comparison(title, ids, *, current=None, suffix=""):
    base = CURRENT[current or VARIANTS[ids[0]]["current"]]
    before = frame("", "Версия c9eb0e5", INCUMBENT / base["image"], base, "")
    entries = []
    for ident in ids:
        variant = VARIANTS[ident]
        key_case = base if current else CURRENT[variant["current"]]
        fig = frame(ident, variant["title"], HERE / f"png/{ident}.png", key_case, ident + suffix)
        entries.append(fig)
    notes = "".join(f"<li><b>{escape(ident)}</b> {escape(VARIANTS[ident]['note'])}</li>"
                    for ident in ids)
    return (f"<h3>{escape(title)}</h3><div class='compare'>{before}{''.join(entries)}</div>"
            f"<ul class='notes'>{notes}</ul>")


def candidates():
    result = []
    for ident, name, example, small_height in ART:
        uri, width, height = embedded(HERE / f"art/prepared/{ident}.png")
        result.append(f"""<article class="art" id="art-{ident}">
          <h3><span class="code">{ident}</span> {escape(name)}</h3>
          <div class="art-sizes">
            <img class="large-art" src="{uri}" alt="{escape(name)}"
              width="{width}" height="{height}">
            <img class="small-art" src="{uri}" alt="" height="{height}" width="{width}"
              style="--art-height:{small_height}px">
          </div>
          <p><a href="#{example}">В карточке {example}</a> ·
            <a href="art/original/{ident}.png">Оригинал PNG</a></p>
        </article>""")
    return "<div class='art-grid'>" + "".join(result) + "</div>"


def section(key, title, contents):
    return f'<section id="{key}"><h2>{title}</h2>{"".join(contents)}</section>'


def contact_sheet(name, rows):
    width, gap, margin = 346, 15, 22
    fonts = Path(get_data_path()) / "fonts/ttf"
    title_face = ImageFont.truetype(str(fonts / "DejaVuSans-Bold.ttf"), 19)
    label_face = ImageFont.truetype(str(fonts / "DejaVuSans.ttf"), 14)
    panels = []
    for title, baseline, ids in rows:
        paths = [(ident, HERE / f"png/{ident}.png") for ident in ids]
        if baseline:
            paths.insert(0, ("c9eb0e5", INCUMBENT / CURRENT[baseline]["image"]))
        group = []
        for ident, path in paths:
            with Image.open(path) as source:
                height = round(source.height * width / source.width)
                group.append((ident, source.resize((width, height), Image.Resampling.LANCZOS)))
        panels.append((title, group, max(im.height for _, im in group) + 73))
    columns = max(len(group) for _, group, _ in panels)
    canvas = Image.new("RGB", (2 * margin + columns * width + (columns - 1) * gap,
                               2 * margin + sum(height for _, _, height in panels)), "#F8F6EE")
    draw = ImageDraw.Draw(canvas)
    y = margin
    for title, group, height in panels:
        draw.text((margin, y), title, font=title_face, fill="#18232B")
        for index, (ident, image) in enumerate(group):
            x = margin + index * (width + gap)
            draw.text((x, y + 28), ident, font=label_face, fill="#174C45")
            canvas.paste(image, (x, y + 52))
        y += height
    canvas.save(HERE / f"compare-{name}.png", optimize=True)


PAGE = """<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>bop Math — вторая визуальная приёмка</title>
<style>
  :root { color-scheme: light; --paper:#f8f6ee; --ink:#18232b; --teal:#174c45;
    --line:#c0cec2; --media:346px; --view:650px; --inset:min(14px, 2.4vw); --gutter:0px; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--paper); color:var(--ink); overflow-wrap:break-word;
    font:1rem/1.5 "Segoe UI", system-ui, sans-serif; }
  main { max-inline-size:82rem; margin-inline:auto; padding:clamp(14px,3vw,36px); }
  @media (max-width:480px) { main { padding-inline:10px; } }
  h1,h2,h3 { line-height:1.13; text-wrap:balance; }
  h1 { font-size:clamp(2rem,6vw,4.2rem); letter-spacing:-.035em;
    max-width:16ch; margin:.5em 0 .32em; }
  h2 { font-size:clamp(1.6rem,3.8vw,2.7rem); letter-spacing:-.025em; }
  h3 { margin:1.25rem 0 .55rem; }
  p { max-inline-size:72ch; }
  a { color:var(--teal); text-underline-offset:.2em; }
  :focus-visible { outline:3px solid #197666; outline-offset:3px; }
  img { max-inline-size:100%; block-size:auto; }
  section { border-block-start:1px solid var(--line);
    padding-block:1rem 2rem; scroll-margin-top:1rem; }
  nav, .controls { display:flex; flex-wrap:wrap; align-items:center;
    gap:.35rem 1.05rem; margin-block:1.5rem; }
  nav a { display:inline-flex; min-block-size:24px; align-items:center; }
  select { max-inline-size:100%; min-block-size:24px; padding:.34rem; font:inherit;
    color:var(--ink); border:1px solid var(--line); border-radius:.3rem; background:white; }
  @media (pointer:coarse) { nav a, select { min-block-size:44px; } }
  @media (pointer:fine) { :root { --gutter:15px; } }
  .compare { display:grid; --chat-width:calc(var(--media) + 2 * var(--inset) + var(--gutter));
    grid-template-columns:repeat(auto-fit,minmax(min(100%,var(--chat-width)),1fr));
    gap:1.05rem 1rem; align-items:start; }
  figure { margin:0; min-inline-size:0; scroll-margin-top:1rem; }
  figcaption { display:flex; flex-wrap:wrap; gap:.4rem; align-items:baseline;
    min-block-size:1.9rem; font-weight:650; }
  .code { color:var(--teal); font:700 .83rem/1.4 "Cascadia Code", Consolas, monospace;
    white-space:nowrap; }
  .chat { max-inline-size:var(--chat-width); max-block-size:var(--view);
    overflow:auto; scrollbar-gutter:stable; padding:var(--inset);
    border-radius:.55rem; background:#e5ede6; color:#22483e; }
  .message { inline-size:var(--media); max-inline-size:100%; }
  .message img { display:block; inline-size:100%; background:#fff; border-radius:.42rem; }
  .keyboard { display:grid; gap:3px; margin-block-start:3px; }
  .key-row { display:flex; gap:3px; }
  .key-row span { flex:1 1 0; min-inline-size:0; min-block-size:32px; padding:5px 3px;
    display:grid; place-items:center; text-align:center; font-size:.82rem; line-height:1.22;
    background:#f8fcfa; border:1px solid #c7d9cf; border-radius:.35rem; }
  .caption { margin:3px 0; padding:.5rem; background:#f8fcfa;
    font-size:.82rem; white-space:pre-line; }
  .measure { display:block; color:#435d53; font-variant-numeric:tabular-nums; }
  .notes { padding-left:1.25rem; }
  .notes li { margin-block:.25rem; max-inline-size:74ch; }
  .art-grid { display:grid; gap:1.5rem;
    grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr)); }
  .art { border-block-start:1px solid var(--line); padding-block-start:.4rem; }
  .art h3 { margin-block:.6rem; }
  .art-sizes { display:flex; gap:.6rem; align-items:end; min-block-size:13rem; }
  .large-art { inline-size:auto; max-inline-size:68%; max-block-size:200px; object-fit:contain; }
  .small-art { block-size:var(--art-height); inline-size:auto;
    max-inline-size:30%; object-fit:contain; }
</style>
<main>
  <h1>Вторая визуальная приёмка bop Math</h1>
  <p>Сравнивай варианты при одной ширине. Для выбора достаточно указать ID композиции и артов.</p>
  <nav aria-label="Разделы галереи">__NAV__</nav>
  <div class="controls">
    <label for="viewport">Размер просмотра</label>
    <select id="viewport">
      <option value="316,740">Мобильный · 360 px</option>
      <option value="346,740" selected>Мобильный · 390 px</option>
      <option value="386,740">Мобильный · 430 px</option>
      <option value="520,658">Telegram Web · 1366 × 768</option>
      <option value="490,658">Telegram Desktop · 1366 × 768</option>
      <option value="560,970">Telegram Web · 1920 × 1080</option>
      <option value="540,970">Telegram Desktop · 1920 × 1080</option>
    </select>
  </div>
  <p>Кнопки взяты из действующих маршрутов.
    Ширины чата и высота сообщения рассчитаны в HTML-модели.</p>
  __SECTIONS__
</main>
<script>
  const controls = document.querySelector('#viewport');
  const figures = document.querySelectorAll('figure');
  function measure() {
    for (const figure of figures) {
      const media = figure.querySelector('.message img');
      const message = figure.querySelector('.message');
      const region = figure.querySelector('.chat');
      const scroll = Math.max(0, region.scrollHeight - region.clientHeight);
      const px = v => Math.round(v) + ' px';
      figure.querySelector('.measure').textContent =
        px(media.clientWidth) + ' медиа · ' + px(message.clientHeight) + ' с кнопками' +
        (scroll ? ' · прокрутка ' + px(scroll) : '');
    }
  }
  function profile() {
    const [media, view] = controls.value.split(',');
    document.documentElement.style.setProperty('--media', media + 'px');
    document.documentElement.style.setProperty('--view', view + 'px');
    requestAnimationFrame(measure);
  }
  controls.addEventListener('change', profile);
  window.addEventListener('resize', measure);
  profile();
</script>
</html>
"""


def main():
    menus = [comparison(title, [f"M-{key}-{state}" for key in "ABC"])
             for state, title in (("menu", "Главное меню"),
                                  ("resume", "Есть незавершённая тренировка"),
                                  ("trainings", "Меню тренировок"))]
    guides = (
        ("art", "Арты", section("art", "Кандидаты в крупном и малом размере", [candidates()])),
        ("menu", "Меню", section("menu", "Меню", menus + [
            comparison("Техническая правка заголовка", ["M-fix"]),
        ])),
        ("catalog", "Каталоги", section("catalog", "Каталоги и рекомендация типа", [
            comparison("Первая часть · короткие тренировки", ["N-A", "N-B", "N-C"]),
            comparison("Вторая часть · короткие тренировки", ["W-A", "W-B"]),
            comparison("Первая часть · обычный маршрут", ["N-B"], current="number-picker",
                       suffix="-standard"),
            comparison("Вторая часть · обычный маршрут", ["W-A"], current="written-picker",
                       suffix="-standard"),
            comparison("Каталог в прогрессе", ["PN-A"]),
            comparison("Выбор сюжета", ["S-A"]),
            comparison("Рекомендация математического типа", ["T-A", "T-B"]),
        ])),
        ("progress", "Прогресс", section("progress", "Сводка и прогресс номера", [
            comparison("Насыщенная сводка", ["O-A", "O-long-name"]),
            comparison("Пустая сводка", ["O-empty"]),
            comparison("Прогресс номера", ["P-A", "P-B", "P-repeat"]),
            comparison("Закрепление типа", ["P-confirmed"]),
            comparison("Номер без ответов", ["P-empty"]),
            comparison("Первая страница типов", ["P-types-1"]),
            comparison("Вторая страница типов", ["P-types-2"]),
        ])),
        ("written", "Письменные работы", section("written", "Письменная статистика", [
            comparison("Одинаковые насыщенные данные", ["PW-A", "PW-B"]),
        ])),
        ("result", "Итоги", section("result", "Итоги и работа над ошибками", [
            comparison(title, [ident]) for ident, title in (
                ("R-strong", "Сильный результат"), ("R-mixed", "Смешанный результат"),
                ("R-weak", "Слабый результат"), ("R-block", "Итог блока из пяти"),
                ("R-target", "Следующий шаг"), ("E-A", "Учебный повтор"),
            )
        ])),
    )
    nav = "".join(f"<a href='#{key}'>{label}</a>" for key, label, _ in guides)
    html = PAGE.replace("__NAV__", nav).replace("__SECTIONS__", "".join(a[2] for a in guides))
    (HERE / "index.html").write_text(html, encoding="utf-8")
    contact_sheet("menu", [
        (title, current, [f"M-{key}-{state}" for key in "ABC"])
        for title, state, current in (
            ("Главное меню", "menu", "main-menu"),
            ("Продолжение", "resume", "main-menu-resume"),
            ("Тренировки", "trainings", "trainings"),
        )
    ])
    contact_sheet("catalog", [
        ("Первая часть · №1–19", "adaptive-number-picker", ["N-A", "N-B", "N-C"]),
        ("Вторая часть · №20–25", "adaptive-written-picker", ["W-A", "W-B"]),
    ])
    contact_sheet("statistics", [
        ("Прогресс по номеру", "progress-rich", ["P-A", "P-B"]),
        ("Письменная статистика", "written-progress-dense", ["PW-A", "PW-B"]),
        ("Сильный, смешанный и слабый итоги", None, ["R-strong", "R-mixed", "R-weak"]),
    ])


if __name__ == "__main__":
    main()
