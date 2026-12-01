"""A small flow layout for the V3 component vocabulary shared by SVG and layers."""

import re
from functools import lru_cache
from math import ceil
from threading import get_ident
from xml.etree import ElementTree as ET

from components import HERE, stylesheet
from PIL import ImageFont

W, P, BODY = 400, 20, 360
TOKENS = dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-f]{6});", stylesheet(linked=True)))
TOKENS.update(edge="#c9c8ce", bubble="#a2a0a9", hatch="#c8c6ce", hatch_base="#edecef")
TONES = {"self": "accent", "other": "other", "unsolved": "unsolved", "skip": "hatch",
         "gap": "accent-ink", "working": "other", "mastered": "ink"}


def color(name):
    return TOKENS.get(name, name)


def font(family, size, weight):
    return thread_font(family, size, weight, get_ident())


@lru_cache(maxsize=96)
def thread_font(family, size, weight, _thread_id):
    face = ImageFont.truetype(HERE / "fonts" / f"{family}.ttf", size)
    face.set_variation_by_axes([weight])
    return face


@lru_cache(maxsize=2048)
def measure(value, family, size, weight):
    return font(family, round(size * 4), weight).getlength(value) / 4


def classes(node):
    return node.get("class", "").split() if node is not None else []


def child(node, name):
    return next((element for element in node if name in classes(element)), None)


def content(node):
    return "".join(node.itertext()).strip() if node is not None else ""


def ratio(node):
    return float(node.get("style", "flex:1").split(":")[1].rstrip("%"))


def wrap(value, width, family, size, weight):
    for line in value.splitlines():
        current = ""
        for word in line.split():
            proposal = f"{current} {word}" if current else word
            if measure(proposal, family, size, weight) <= width:
                current = proposal
                continue
            if current:
                yield current
            current = ""
            for char in word:
                if current and measure(current + char, family, size, weight) > width:
                    yield current
                    current = ""
                current += char
        if current:
            yield current


class Layout:
    def __init__(self, markup, art_sizes):
        self.art_sizes = art_sizes
        self.commands = []
        self.root = ET.fromstring(re.sub(r"<img ([^>]+)>", r"<img \1/>", markup))
        self.flags = classes(self.root)

    def shape(self, kind, *args):
        self.commands.append((kind, args))

    def text(self, value, x, y, width, size=15, *, weight=500, tone="ink", family="Onest",
             spacing=1.26, align="left"):
        if not value:
            return y
        lines = list(wrap(value, width, family, size, weight))
        for line in lines:
            advance = measure(line, family, size, weight)
            position = x + (width-advance if align == "right" else
                            (width-advance)/2 if align == "center" else 0)
            baseline = y + size * (.83 if family == "Onest" else .93)
            self.shape("text", position, baseline, line, family, size, weight, tone)
            y += size * spacing
        return y

    def rule(self, y, *, x=P, width=BODY, tone="line", thickness=1):
        self.shape("rect", x, y, width, thickness, 0, tone)

    def title(self, node, x, y, width):
        y = self.text(content(node.find("h1")), x, y, width,
                      38 if "result" in self.flags else 41, family="Oswald",
                      weight=650, spacing=1.04)
        subtitle = content(node.find("p"))
        return self.text(subtitle, x, y+8, width, 14.5, tone="muted") if subtitle else y

    def figure(self, node, x, y, width, max_height, *, horizontal=False):
        if node is None:
            return y
        pose = node.get("data-pose")
        intrinsic_w, intrinsic_h = self.art_sizes[pose]
        art_width = min(width, 124) if horizontal else width
        scale = min(art_width/intrinsic_w, max_height/intrinsic_h)
        w, h = intrinsic_w*scale, intrinsic_h*scale
        speech = content(node.find("blockquote"))
        if horizontal:
            bx, bw = x+art_width+12, width-art_width-12
        else:
            bx, bw = x, width
        if speech:
            bh = len(list(wrap(speech, bw-20, "Onest", 13.5, 500))) * 16.47 + 13
            by = y + max(0, (h-bh)/2) if horizontal else y
            self.shape("bubble", bx, by, bw, bh, horizontal)
            self.text(speech, bx+10, by+6, bw-20, 13.5, spacing=1.22)
            if not horizontal:
                y += bh+7
        self.shape("art", pose, x+(art_width-w)/2, y, w, h)
        return y+max(h, bh if speech and horizontal else 0)

    def label(self, node, x, y, width=BODY):
        return self.text(content(node), x, y, width, 22, family="Oswald",
                         weight=620, spacing=1.12)

    def bars(self, node, x, y, width, height, *, skew=False):
        if node is None or not len(node):
            return y
        values = [(ratio(element), next(iter(classes(element)), "")) for element in node]
        values = [(n, kind) for n, kind in values if n > 0]
        if not values:
            return y
        gap = 4 if skew else 2
        total = sum(n for n, _ in values)
        unit = (width-gap*(len(values)-1))/total
        for n, kind in values:
            length = n*unit
            self.shape("segment", x, y, length, height, TONES.get(kind, "skip"), skew)
            x += length+gap
        return y+height

    def legend(self, node, y, *, width=BODY):
        x = P
        for element in node:
            value = content(element)
            icon = element.find("i")
            mark = next(iter(classes(icon)), "")
            length = measure(value, "Onest", 12.5, 500) + (15 if icon is not None else 0)
            if x+length > P+width:
                x, y = P, y+19
            if icon is not None:
                if mark in {"gap", "working", "mastered"}:
                    self.shape("indicator", x, y+4, mark)
                else:
                    self.shape("segment", x, y+4, 9, 9, TONES.get(mark, "skip"), False)
                x += 14
            self.text(value, x, y, min(P+width-x, length+1), 12.5, tone="muted")
            x += length-(14 if icon is not None else 0)+12
        return y+17 if len(node) else y

    def score(self, node, x, y, width, gauge=None):
        main = node.find("b")
        caption = node.find("small")
        line = child(node, "score-line")
        if line is None:
            y = self.text(content(main), x, y, width, 47, family="Oswald", weight=650)
            return self.text(content(caption), x, y, width, 13, tone="muted")
        count, total = content(line.find("b")), content(line.find("span"))
        caption = child(node, "score-caption")
        score_size, total_size = (47, 21) if gauge is not None else (57, 24)
        if gauge is not None:
            arc = next((el for el in gauge if "arc" in classes(el)), None)
            width = min(width, 164 if "lower" in self.flags else 185)
            if arc is not None:
                self.shape("arc", x, y, width, int(count)/int(total.split()[-1]))
        left = measure(count, "Oswald", score_size, 650)
        right = measure(total, "Onest", total_size, 720)
        if left+right+5 > width:
            score_size, total_size = 39, 18
            left = measure(count, "Oswald", score_size, 650)
            right = measure(total, "Onest", total_size, 720)
        inset = max(0, (width-left-right-5)/2) if gauge is not None else 0
        baseline = y+(width*.38 if gauge is not None else score_size*.91)
        self.shape("text", x+inset, baseline, count, "Oswald", score_size, 650, "ink")
        self.shape("text", x+inset+left+5, baseline, total, "Onest", total_size, 720, "ink")
        caption_value = "   ".join(filter(None, (content(caption.find("small")),
                                                content(caption.find("span")))))
        y = self.text(caption_value, x, baseline+8, width, 13, tone="muted",
                      align="center" if gauge is not None else "left")
        if gauge is not None and (bands := child(gauge, "bands")) is not None:
            y = self.bars(bands, x, y+4, width, 8)
        return y+3

    def hero(self, y):
        hero = child(self.root, "hero")
        text = hero[0] if "bop" not in classes(hero[0]) else hero[1]
        heading = text if text.tag == "header" else text.find("header")
        figure = hero.find("figure")
        if figure is None:
            figure = child(hero, "bop")
        left = "left" in self.flags
        lower = "lower" in self.flags
        width = 171 if "invitation" in self.flags else 155
        if left:
            width = 132
        if "progress" in self.flags:
            width = 164
        gap = 14 if left else 7
        tx = P+width+gap if left else P
        content_width = BODY-width-gap if figure is not None or lower else BODY
        if lower and "result" in self.flags:
            content_width = 244
        height = 149 if "catalogue" in self.flags else 179
        if "progress" in self.flags:
            height = 209
        if "editorial" in self.flags:
            height = 112 if "compact-art" in self.flags else 161
        start = len(self.commands)
        head_end = self.title(heading, tx, y+8, content_width)
        gauge = child(text, "gauge")
        if gauge is not None:
            score = child(gauge, "score")
            gx, gy = (P+BODY-164, y+4) if lower else (tx, head_end+8)
            head_end = max(head_end, self.score(score, gx, gy, content_width, gauge))
        elif (score := child(text, "score")) is not None:
            sx, sy = (P+255, y+8) if lower else (tx, head_end+11)
            score_width = BODY-255 if lower else content_width
            head_end = max(head_end, self.score(score, sx, sy, score_width))
        split = len(self.commands)
        art_end = self.figure(figure, P if left else P+BODY-width, y, width, height)
        bottom = max(head_end, art_end, y+(112 if "editorial" in self.flags else 0))
        # Center the title when the portrait sets the row height. Keep the art bottom-aligned.
        if figure is not None:
            self.move_y(start, split, (bottom-head_end)/2)
            self.move_y(split, len(self.commands), bottom-art_end)
        if "catalogue" in self.flags or "editorial" in self.flags:
            self.rule(bottom+5, tone="accent", thickness=2)
            return bottom+7
        return bottom

    def move_y(self, start, end, delta):
        if delta:
            for index in range(start, end):
                kind, args = self.commands[index]
                coordinate = 2 if kind == "art" else 1
                self.commands[index] = (kind, (*args[:coordinate], args[coordinate]+delta,
                                               *args[coordinate+1:]))

    def catalogue(self, node, y):
        for index, group in enumerate(node):
            if index:
                self.rule(y+6)
            y += 14
            label = ("practical", "algebra", "geometry")[index]
            self.shape("icon", label, P, y+2, 46)
            x = P+57
            body = group.find("div")
            start = y
            y = self.label(body.find("h2"), x, y, BODY-57)+5
            if (topics := body.find("ul")) is not None:
                for i, item in enumerate(topics):
                    if i:
                        self.rule(y, x=x, width=BODY-57)
                    y += 3
                    self.text(content(item.find("b")), x, y, 25, weight=720, tone="accent-ink")
                    y = self.text(content(item.find("span")), x+31, y, BODY-88)+3
            else:
                y = self.text(content(body.find("p")), x, y, BODY-57, tone="muted")
            y = max(y, start+44)
        return y

    def topic(self, node, y):
        body = node.find("div")
        meter = child(node, "topic-meter")
        text_width = BODY-88 if meter is not None else BODY
        start = y
        y = self.text(content(body.find("h3")), P, y, text_width, 14.5, weight=700)
        detail = content(body.find("p"))
        if detail:
            y = self.text(detail, P, y+2, text_width, 13,
                          tone="accent-ink" if "gap" in classes(node) else "muted")
        if meter is not None:
            x = P+BODY-77
            bottom = self.text(content(meter.find("b")), x, start, 77, 12.5, align="right",
                               weight=720)
            y = max(y, self.bars(child(meter, "marks"), x, bottom+4, 77,
                                 12 if "result" in self.flags else 8))
        if (art := node.find("figure")) is not None:
            y = self.figure(art, P, y+4, BODY, 112, horizontal=True)
        return y

    def section(self, node, y):
        self.rule(y+12)
        y = self.label(node.find("h2"), P, y+21)+4
        for item in node:
            tags = classes(item)
            if "topics" in tags or "entries" in tags:
                for index, row in enumerate(item):
                    if index:
                        self.rule(y)
                    y = (self.topic(row, y+7) if "topics" in tags else self.entry(row, y+6))+7
            elif "gaps" in tags:
                y = self.legend(item, y)
            elif "proportion" in tags:
                y = self.text(content(item.find("h3")), P, y, BODY, 14.5, weight=700)
                y = self.bars(child(item, "bands"), P, y+4, BODY, 9)
                y = self.legend(child(item, "band-labels"), y+3)+6
        return y

    def entry(self, node, y):
        index, main, aside = node
        self.text(content(index), P, y, 26, 12, weight=720, tone="accent-ink")
        bottom = self.text(content(main.find("h3")), P+32, y, BODY-121, 14.5, weight=700)
        if content(main.find("p")):
            bottom = self.text(content(main.find("p")), P+32, bottom+2, BODY-121, 13, tone="muted")
        x = P+BODY-83
        status = aside.find("b")
        end = self.text(content(status), x, y, 83, 12, weight=720, align="right",
                        tone="accent-ink" if "good" in classes(status) else "muted")
        if (meter := child(aside, "meter")) is not None:
            self.shape("rect", x, end+4, 83, 6, 3, "skip")
            self.shape("rect", x, end+4, 83*ratio(meter[0])/100, 6, 3, "accent")
            end += 10
        return max(bottom, end)

    def metrics(self, node, y):
        y += 11
        width = (BODY-14)/3
        start = len(self.commands)
        height = 0
        placements = []
        for i, item in enumerate(node):
            x = P+i*(width+7)
            end = self.text(content(item.find("b")), x+8, y+8, width-16, 30, family="Oswald",
                            weight=650, spacing=1.1)
            end = self.text(content(item.find("span")), x+8, end, width-16, 12.5, tone="muted")+8
            height = max(height, end-y)
            placements.append(x)
        self.commands[start:start] = [("rect", (x, y, width, height, 8, "warm"))
                                      for x in placements]
        return y+height

    def follow(self, node, y):
        if not len(node):
            return y
        self.rule(y+11)
        y += 21
        art = node.find("figure")
        width = BODY-148 if art is not None else BODY
        bottom = y
        for recommendation in node.findall("section"):
            self.shape("icon", "next", P, bottom, 27)
            note = recommendation.find("div")
            bottom = self.label(note.find("h2"), P+35, bottom, width-35)
            for paragraph in note.findall("p"):
                bottom = self.text(content(paragraph), P+35, bottom+4, width-35)
        return max(bottom, self.figure(art, P+BODY-139, y, 139, 138))

    def build(self):
        self.shape("text", P, 33, "bop Math", "Onest", 19, 720, "accent-ink")
        self.rule(25, x=126, width=254)
        self.rule(24, x=350, width=30, tone="accent", thickness=3)
        y = self.hero(48)
        for node in self.root:
            flags = classes(node)
            if "catalogue-body" in flags:
                y = self.catalogue(node, y+4)
            elif "summary-metrics" in flags:
                y = self.metrics(node, y)
            elif "result-marks" in flags:
                y = self.bars(node, P+4, y+9, BODY-8, 26, skew=True)+6 if len(node) else y
            elif "distribution" in flags:
                y = self.legend(node, y)
            elif "follow-up" in flags:
                y = self.follow(node, y)
            elif node.tag == "section":
                y = self.section(node, y)
            elif node.tag == "p" and (value := content(node)):
                if "progress" in self.flags and "activity" in flags:
                    self.rule(y+2, tone="accent", thickness=2)
                y = self.text(value, P, y+7, BODY, 13, tone="muted")
        height = ceil(y+19)
        if height > 1600:
            raise ValueError(f"V3 card exceeds the supported height: {height}")
        return height, self.commands
