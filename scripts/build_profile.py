"""Build the SVG blocks of the GitHub profile README (EN + RU).

    python3 scripts/build_profile.py

Writes assets/profile/*.svg and assets/profile/live.json. The daily workflow
(.github/workflows/profile.yml) runs the same command and commits only when the
output changes, so nothing here may depend on the build date.
"""

import base64
import io
import json
import math
import os
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont


ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "scripts" / "profile" / "fonts"
OUT = ROOT / "assets" / "profile"
LIVE = OUT / "live.json"
CONTRIB = OUT / "contributions.json"
USER = "m4rkellkka"
LANGS = ("en", "ru")


CONTENT = {
    "en": {
        "name": "Mikhail Savushkin",
        "place": "Istanbul",
        "caption": "Istanbul, 2026",
        # (text, is_accent): the accent run stays on one line, set in italic with a hand-drawn underline.
        "headline": [("I build the apps a clinic's teams use", False), ("instead of", True), ("WhatsApp threads.", False)],
        "path": "Data Scientist at Yandex in 2022–23, then a clinic's sales team, now its full-stack engineer.",
        "open": "Open to full-stack and AI roles",
        "last_push": "last push",
        "private_repo": "a private project",
        "invite": [("Have a process that eats people's time?", False), ("Write to me.", True)],
        "stack": "Next.js · React · TypeScript · Postgres / Supabase · Node.js · LLM APIs · Python",
    },
    "ru": {
        "name": "Михаил Савушкин",
        "place": "Стамбул",
        "caption": "Стамбул, 2026",
        "headline": [("Делаю приложения, которыми команды клиники пользуются", False), ("вместо", True), ("тредов в WhatsApp.", False)],
        "path": "Data Scientist в Яндексе в 2022–23, потом продажи в клинике, теперь её full-stack разработчик.",
        "open": "Открыт к full-stack и AI-ролям",
        "last_push": "последний пуш",
        "private_repo": "приватный проект",
        "invite": [("Есть процесс, который съедает время людей?", False), ("Напишите мне.", True)],
        "stack": "Next.js · React · TypeScript · Postgres / Supabase · Node.js · LLM APIs · Python",
    },
}

# README order. "live" marks a status that is real usage (accent dot) rather than a demo or side project.
PROJECTS = [
    {
        "slug": "tamam",
        "visual": {
            "en": {"rows": [("#1042", "Control visit", "Waiting for manager", True), ("#1041", "Hotel change", "With coordinator", False), ("#1039", "Consultation", "Done", False)]},
            "ru": {"rows": [("#1042", "Контроль", "Ждёт менеджера", True), ("#1041", "Смена отеля", "У координатора", False), ("#1039", "Консультация", "Выполнена", False)]},
        },
        "repo": None,
        # Private repos are matched by id, so their names never appear in this public repo.
        "repo_id": 1387651029,
        "title": "Tamam",
        "status": {"en": "in pilot", "ru": "в пилоте"},
        "live": True,
        "desc": {
            "en": "Requests and approvals instead of WhatsApp threads",
            "ru": "Заявки и согласования вместо тредов в WhatsApp",
        },
    },
    {
        "slug": "cv-screening",
        "visual": {
            "en": {"criterion": "Sales experience", "score": "4 / 5", "quote": "“Two years selling to international clients”", "note": "Score computed in code · personal data removed"},
            "ru": {"criterion": "Опыт продаж", "score": "4 / 5", "quote": "«Два года продаж иностранным клиентам»", "note": "Балл считает код · персональные данные убраны"},
        },
        "repo": None,
        "repo_id": 1385646223,
        "title": "CV Screening",
        "status": {"en": "MVP demo", "ru": "демо MVP"},
        "live": False,
        "desc": {
            "en": "Rates each criterion with a quote from the CV; HR decides",
            "ru": "Оценивает каждый критерий цитатой из резюме, решает HR",
        },
    },
    {
        "slug": "whatsapp-qa",
        "visual": {
            "en": {"chat": [("client", "Is this the final price?"), ("seller", "Yes")], "flag": "No next step offered: suggest a consultation"},
            "ru": {"chat": [("client", "Это окончательная цена?"), ("seller", "Да")], "flag": "Нет следующего шага: предложить консультацию"},
        },
        "repo": None,
        "title": "WhatsApp QA",
        "status": {"en": "in production", "ru": "в продакшене"},
        "live": True,
        "desc": {
            "en": "An LLM reads sales chats and points out what to fix",
            "ru": "LLM читает продажные чаты и подсказывает, что исправить",
        },
    },
    {
        "slug": "lumis",
        "visual": {
            "en": {"question": "What does spaced repetition optimise?", "hint": "Card 12 of 40 · written by a local LLM"},
            "ru": {"question": "Что оптимизирует интервальное повторение?", "hint": "Карточка 12 из 40 · написана локальной LLM"},
        },
        "repo": "Lumis",
        "title": "Lumis",
        "status": {"en": "side project", "ru": "пет-проект"},
        "live": False,
        "desc": {
            "en": "Exam prep on local LLMs; nothing leaves the laptop",
            "ru": "Подготовка к экзаменам на локальных LLM, всё остаётся на ноутбуке",
        },
    },
]


def oklch(l, c, h):
    """Convert an oklch() colour to #rrggbb."""
    a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
    l_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )

    def encode(x):
        x = min(max(x, 0.0), 1.0)
        x = 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
        return round(x * 255)

    return "#" + "".join(f"{encode(x):02x}" for x in rgb)


def over(color, alpha, base):
    """`color` at `alpha` laid flat over `base`, as one solid #rrggbb."""
    mix = (round(alpha * int(color[i : i + 2], 16) + (1 - alpha) * int(base[i : i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{v:02x}" for v in mix)


# Same tokens as the :root blocks in index.html, so the profile and the resume site share one palette.
# One dark palette for both GitHub themes: near-black (not brown), warm ink, a single terracotta accent.
C = {
    "bg": oklch(0.16, 0.004, 60),
    "raised": oklch(0.205, 0.006, 60),
    "ink": oklch(0.94, 0.01, 80),
    "soft": oklch(0.82, 0.012, 78),
    "muted": oklch(0.66, 0.014, 72),
    "accent": oklch(0.68, 0.155, 40),
    "line": "rgba(255,255,255,0.09)",
    "line_strong": "rgba(255,255,255,0.16)",
}
PHOTO = Path(__file__).resolve().parent / "profile" / "photo.jpg"


class Face:
    def __init__(self, family, filename):
        self.family = family
        self.path = FONTS / filename
        font = TTFont(self.path)
        self.cmap = font.getBestCmap()
        self.advance = font["hmtx"].metrics
        self.upm = font["head"].unitsPerEm
        self._cache = {}

    def width(self, text, size, spacing=0.0):
        units = sum(self.advance[self.cmap.get(ord(ch), ".notdef")][0] for ch in text)
        return units * size / self.upm + spacing * len(text)

    def woff2(self, chars):
        key = "".join(sorted(chars))
        if key not in self._cache:
            missing = sorted(ch for ch in chars if ord(ch) not in self.cmap)
            if missing:
                raise ValueError(f"{self.path.name} has no glyphs for {missing}")
            font = TTFont(self.path, recalcTimestamp=False)
            options = subset.Options()
            options.layout_features = ["kern", "liga", "calt", "locl"]
            subsetter = subset.Subsetter(options)
            subsetter.populate(text=key)
            subsetter.subset(font)
            font.flavor = "woff2"
            buffer = io.BytesIO()
            font.save(buffer)
            self._cache[key] = base64.b64encode(buffer.getvalue()).decode()
        return self._cache[key]


FACES = {
    face.family: face
    for face in (
        Face("pf-serif", "Literata-Display.ttf"),
        Face("pf-serif-it", "Literata-Display-Italic.ttf"),
        Face("pf-body", "Manrope-Regular.ttf"),
    )
}
SERIF, SERIF_IT, BODY = (FACES[k] for k in ("pf-serif", "pf-serif-it", "pf-body"))


def num(value):
    if isinstance(value, float):
        value = round(value, 2)
        return str(int(value)) if value.is_integer() else f"{value:.2f}".rstrip("0")
    return str(value)


def attrs(**values):
    # class_ -> class, stroke_width -> stroke-width; camelCase SMIL names pass through.
    return "".join(
        f' {name.rstrip("_").replace("_", "-")}="{escape(num(value), {chr(34): "&quot;"})}"'
        for name, value in values.items()
        if value is not None
    )


def el(tag, content=None, **values):
    if content is None:
        return f"<{tag}{attrs(**values)}/>"
    return f"<{tag}{attrs(**values)}>{content}</{tag}>"


class Svg:
    def __init__(self, width, height, title):
        self.width, self.height, self.title = width, height, title
        self.defs, self.body, self.styles = [], [], []
        self.chars = {}

    def add(self, *parts):
        self.body.extend(parts)

    def text(self, x, y, content, face, size, fill=None, **values):
        """content is a string or a list of (text, fill) or (text, fill, face) spans."""
        spans = [(content, None)] if isinstance(content, str) else content
        inner = ""
        for span in spans:
            part, span_fill = span[0], span[1]
            span_face = span[2] if len(span) > 2 else face
            self.chars.setdefault(span_face.family, set()).update(part)
            own_class = span_face.family if span_face is not face else None
            inner += el("tspan", escape(part), fill=span_fill, class_=own_class) if span_fill or own_class else escape(part)
        extra = values.pop("class_", None)  # e.g. an animation class next to the font class
        css = f"{face.family} {extra}" if extra else face.family
        self.add(el("text", inner, x=x, y=y, class_=css, font_size=size, fill=fill, **values))

    def render(self):
        fonts = "".join(
            f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{FACES[family].woff2(chars)}) format('woff2')}}"
            f".{family}{{font-family:{family}}}"
            for family, chars in sorted(self.chars.items())
        )
        head = f'<svg xmlns="http://www.w3.org/2000/svg"{attrs(width=self.width, height=self.height, viewBox=f"0 0 {self.width} {self.height}", role="img")}>'
        style = "text{text-rendering:geometricPrecision;white-space:pre}" + fonts + "".join(self.styles)
        return "\n".join(
            [head, el("title", escape(self.title)), el("style", style), el("defs", "".join(self.defs)), *self.body, "</svg>\n"]
        )


def day_first(iso_date):
    """2026-09-10 -> 10.09.2026; live.json keeps ISO, only the rendered text flips."""
    year, month, day = iso_date.split("-")
    return f"{day}.{month}.{year}"


def fit(face, text, size, max_width, spacing=0.0):
    width = face.width(text, size, spacing)
    return size if width <= max_width else size * max_width / width


def greedy_lines(face, text, size, max_width):
    lines = []
    for word in text.split():
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and face.width(trial, size) <= max_width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def wrap(face, text, size, max_width, max_lines):
    lines = greedy_lines(face, text, size, max_width)
    if len(lines) > max_lines:
        raise ValueError(f"{len(lines)} lines > {max_lines}: {text!r}")
    # Narrow the measure until the last line is at least half as long as the longest, so it is never a lone word.
    width = max_width

    def short_tail(candidate):
        return face.width(candidate[-1], size) < 0.5 * max(face.width(line, size) for line in candidate)

    while len(lines) > 1 and short_tail(lines):
        narrower = greedy_lines(face, text, size, width - 8)
        if len(narrower) > len(lines):
            break
        lines, width = narrower, width - 8
    return lines


def rich_lines(runs, size, max_width):
    """runs: [(text, is_accent)] -> lines of [(word, is_accent)]. An accent run is never split."""
    words = []
    for text, accent in runs:
        words += [(text, True)] if accent else [(w, False) for w in text.split()]
    lines, line, width = [], [], 0.0
    for word, accent in words:
        face = SERIF_IT if accent else SERIF
        add = face.width(word, size) + (SERIF.width(" ", size) if line else 0)
        if line and width + add > max_width:
            lines.append(line)
            line, width, add = [], 0.0, face.width(word, size)
        line.append((word, accent))
        width += add
    if line:
        lines.append(line)
    return lines


def balanced_lines(runs, size, max_width):
    """Like CSS text-wrap: balance: the narrowest measure that keeps the same number of lines."""
    lines = rich_lines(runs, size, max_width)
    width = max_width
    while width > max_width * 0.55:
        narrower = rich_lines(runs, size, width - 8)
        if len(narrower) > len(lines):
            break
        lines, width = narrower, width - 8
    return lines


def rich_text(svg, x, y, line, size, c):
    """Draw one line of (word, is_accent); return (start, end) x of the accent run, if any."""
    spans, cursor, accent_span = [], x, None
    for i, (word, accent) in enumerate(line):
        text = (" " if i else "") + word
        face = SERIF_IT if accent else SERIF
        if accent:
            start = cursor + (SERIF_IT.width(" ", size) if i else 0)
            accent_span = (start, cursor + face.width(text, size))
        spans.append((text, c["accent"] if accent else c["ink"], face))
        cursor += face.width(text, size)
    svg.text(x, y, spans, SERIF, size)
    return accent_span


def scribble(svg, start, end, y, c):
    """Hand-drawn underline that draws itself once when the image loads."""
    w = end - start
    d = (
        f"M{num(start)} {num(y)}C{num(start + w * 0.18)} {num(y - 3)} {num(start + w * 0.34)} {num(y + 2.6)} "
        f"{num(start + w * 0.52)} {num(y - 0.4)}S{num(start + w * 0.84)} {num(y - 2.6)} {num(end)} {num(y + 0.2)}"
    )
    svg.styles.append(
        # Visible by default: a renderer that skips CSS animation still shows the line.
        "@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
        ".scribble{stroke-dasharray:1;stroke-dashoffset:0;animation:draw .9s cubic-bezier(.65,0,.35,1) .5s both}"
        "@media (prefers-reduced-motion:reduce){.scribble{animation:none}}"
    )
    svg.add(el("path", d=d, pathLength=1, fill="none", stroke=c["accent"], stroke_width=2.6, stroke_linecap="round", class_="scribble"))


def backdrop(svg, radius=18, glow=None):
    """Flat near-black card, hairline edge, at most one soft terracotta glow. No grid, no grain."""
    w, h = svg.width, svg.height
    svg.defs.append(el("clipPath", el("rect", width=w, height=h, rx=radius), id="frame"))
    layers = el("rect", width=w, height=h, fill=C["bg"])
    if glow:
        cx, cy, r = glow
        svg.defs.append(
            el(
                "radialGradient",
                el("stop", offset=0, stop_color=C["accent"], stop_opacity=0.08) + el("stop", offset=1, stop_color=C["accent"], stop_opacity=0),
                id="glow", cx=cx, cy=cy, r=r,
            )
        )
        layers += el("rect", width=w, height=h, fill="url(#glow)")
    svg.add(el("g", layers, clip_path="url(#frame)"))
    svg.add(el("rect", x=0.5, y=0.5, width=w - 1, height=h - 1, rx=radius - 0.5, fill="none", stroke=C["line_strong"]))


def pill(svg, right, y, label, size, accent=False):
    """Status pill anchored by its right edge; returns its left x."""
    w = BODY.width(label, size) + 22
    svg.add(el("rect", x=num(right - w), y=num(y - size - 2), width=num(w), height=num(size + 13), rx=num((size + 13) / 2),
               fill=C["accent"] if accent else "#ffffff", fill_opacity=0.16 if accent else 0.06))
    svg.text(num(right - 11), num(y + 1), label, BODY, size, C["accent"] if accent else C["soft"], text_anchor="end")
    return right - w


def hero(lang, live):
    t = CONTENT[lang]
    pad, size, leading = 64, 54, 64
    text_right = 820
    lines = balanced_lines(t["headline"], size, text_right - pad)
    first = 176
    last = first + (len(lines) - 1) * leading
    path_lines = wrap(BODY, t["path"], 19, text_right - pad, 2)
    path_y = last + 58
    rule_y = max(path_y + (len(path_lines) - 1) * 28 + 44, 420)
    foot_y = rule_y + 42
    headline = " ".join(text for text, _ in t["headline"])
    svg = Svg(1200, foot_y + 38, f"{t['name']}. {headline}")
    backdrop(svg, glow=(0.12, 0.0, 0.7))
    svg.styles.append(
        "@keyframes ping{0%{transform:scale(1);opacity:.7}80%,100%{transform:scale(2.6);opacity:0}}"
        ".ping{transform-box:fill-box;transform-origin:center;animation:ping 2.4s cubic-bezier(0,0,.2,1) infinite}"
        "@media (prefers-reduced-motion:reduce){.ping{animation:none;opacity:0}}"
    )

    svg.text(pad, 82, t["name"], SERIF, 24, C["ink"])
    svg.text(pad + SERIF.width(t["name"], 24) + 14, 82, f"· {t['place']}", BODY, 16, C["muted"])
    for i, line in enumerate(lines):
        y = first + i * leading
        accent = rich_text(svg, pad, y, line, size, C)
        if accent:
            scribble(svg, accent[0] - 2, accent[1] + 2, y + 13, C)
    for i, line in enumerate(path_lines):
        svg.text(pad, path_y + i * 28, line, BODY, 19, C["soft"])

    # The photo as a print, tilted, like on the resume site.
    fx, fy, fw, fh = 900, 58, 236, 336
    photo = base64.b64encode(PHOTO.read_bytes()).decode()
    svg.defs.append(el("filter", el("feDropShadow", dx=0, dy=14, stdDeviation=14, flood_color="#000", flood_opacity=0.5), id="lift", x="-30%", y="-30%", width="160%", height="160%"))
    print_ = (
        el("rect", x=fx, y=fy, width=fw, height=fh, fill="#f6f2ea", filter="url(#lift)")
        + el("image", x=fx + 10, y=fy + 10, width=fw - 20, height=num((fw - 20) * 4 / 3), href=f"data:image/jpeg;base64,{photo}", preserveAspectRatio="xMidYMid slice")
    )
    svg.add(el("g", print_, transform=f"rotate(3 {fx + fw / 2} {fy + fh / 2})"))
    svg.text(num(fx + fw / 2), fy + fh - 16, t["caption"], SERIF_IT, 17, "#5a534b", text_anchor="middle", transform=f"rotate(3 {fx + fw / 2} {fy + fh / 2})")

    svg.add(el("path", d=f"M{pad} {rule_y}H1136", stroke=C["line"]))
    svg.text(pad, foot_y, t["open"], BODY, 15, C["muted"])
    latest = live["latest"]
    title = latest["title"] or t["private_repo"]
    status = [(f"{t['last_push']} → ", C["muted"]), (title, C["ink"]), (f" · {day_first(latest['pushed'])}", C["muted"])]
    width = sum(BODY.width(part, 15) for part, _ in status)
    dot_x = 1136 - width - 14
    svg.add(el("circle", cx=num(dot_x), cy=foot_y - 5, r=4, fill=C["accent"], class_="ping"), el("circle", cx=num(dot_x), cy=foot_y - 5, r=4, fill=C["accent"]))
    svg.text(1136, foot_y, status, BODY, 15, text_anchor="end")
    return svg


def visual_tamam(svg, x, y, w, v):
    for i, (rid, kind, status, waiting) in enumerate(v["rows"]):
        ry = y + 36 + i * 44
        if i:
            svg.add(el("path", d=f"M{x + 16} {ry - 29}H{x + w - 16}", stroke=C["line"]))
        svg.text(x + 16, ry, rid, BODY, 15, C["muted"])
        svg.text(x + 76, ry, kind, BODY, 17, C["ink"])
        pill(svg, x + w - 16, ry, status, 14, accent=waiting)


def visual_cv(svg, x, y, w, v):
    svg.text(x + 18, y + 34, v["criterion"], BODY, 17, C["ink"])
    svg.text(x + w - 18, y + 34, v["score"], BODY, 17, C["accent"], text_anchor="end")
    bar_w = w - 36
    svg.add(
        el("rect", x=x + 18, y=y + 48, width=bar_w, height=6, rx=3, fill="#ffffff", fill_opacity=0.08),
        el("rect", x=x + 18, y=y + 48, width=num(bar_w * 0.8), height=6, rx=3, fill=C["accent"]),
        el("path", d=f"M{x + 18} {y + 76}V{y + 104}", stroke=C["accent"], stroke_width=2),
    )
    svg.text(x + 30, y + 96, v["quote"], SERIF_IT, num(fit(SERIF_IT, v["quote"], 18, w - 48)), C["soft"])
    svg.text(x + 18, y + 128, v["note"], BODY, 14, C["muted"])


def visual_qa(svg, x, y, w, v):
    (who1, msg1), (who2, msg2) = v["chat"]
    b1 = BODY.width(msg1, 16) + 28
    svg.add(el("rect", x=x + 16, y=y + 14, width=num(b1), height=34, rx=14, fill="#ffffff", fill_opacity=0.07))
    svg.text(x + 30, y + 36, msg1, BODY, 16, C["soft"])
    b2 = BODY.width(msg2, 16) + 28
    svg.add(el("rect", x=num(x + w - 16 - b2), y=y + 56, width=num(b2), height=34, rx=14, fill=C["accent"], fill_opacity=0.18))
    svg.text(num(x + w - 30), y + 78, msg2, BODY, 16, C["ink"], text_anchor="end")
    svg.add(el("circle", cx=x + 22, cy=y + 117, r=4, fill=C["accent"]))
    svg.text(x + 34, y + 122, v["flag"], BODY, 15, C["accent"])


def visual_lumis(svg, x, y, w, v):
    svg.add(
        el("rect", x=x + 26, y=y + 22, width=w - 52, height=78, rx=10, fill="#ffffff", fill_opacity=0.04, stroke=C["line"], transform=f"rotate(-2 {x + w / 2} {y + 61})"),
        el("rect", x=x + 18, y=y + 16, width=w - 36, height=82, rx=10, fill=C["raised"], stroke=C["line_strong"]),
    )
    svg.text(x + 34, y + 50, v["question"], SERIF, num(fit(SERIF, v["question"], 18, w - 68)), C["ink"])
    svg.text(x + 34, y + 80, v["hint"], BODY, 14, C["muted"])
    track = w - 36
    svg.add(
        el("rect", x=x + 18, y=y + 116, width=track, height=6, rx=3, fill="#ffffff", fill_opacity=0.08),
        el("rect", x=x + 18, y=y + 116, width=num(track * 0.3), height=6, rx=3, fill=C["accent"]),
    )


VISUALS = {"tamam": visual_tamam, "cv-screening": visual_cv, "whatsapp-qa": visual_qa, "lumis": visual_lumis}


def card(project, index, lang):
    w, h, pad = 600, 388, 34
    svg = Svg(w, h, f"{project['title']} — {project['desc'][lang]} ({project['status'][lang]})")
    backdrop(svg, 16)
    svg.text(pad, 60, f"0{index}", SERIF_IT, 28, C["accent"])
    status = project["status"][lang]
    svg.text(w - pad, 56, status, BODY, 15, C["muted"], text_anchor="end")
    svg.add(el("circle", cx=num(w - pad - BODY.width(status, 15) - 12), cy=51, r=4, fill=C["accent"] if project["live"] else C["line_strong"]))
    svg.text(pad, 106, project["title"], SERIF, num(fit(SERIF, project["title"], 34, w - 2 * pad)), C["ink"])
    for i, line in enumerate(wrap(BODY, project["desc"][lang], 18, w - 2 * pad, 2)):
        svg.text(pad, 142 + i * 26, line, BODY, 18, C["soft"])
    bx, by, bw, bh = pad, 206, w - 2 * pad, 148
    svg.add(el("rect", x=bx, y=by, width=bw, height=bh, rx=12, fill=C["raised"], stroke=C["line"]))
    VISUALS[project["slug"]](svg, bx, by, bw, project["visual"][lang])
    return svg


def footer(lang):
    t = CONTENT[lang]
    pad, right, size, leading = 64, 1136, 34, 44
    lines = balanced_lines(t["invite"], size, right - pad)
    first = 82
    stack_y = first + (len(lines) - 1) * leading + 50
    invite = " ".join(text for text, _ in t["invite"])
    svg = Svg(1200, stack_y + 46, f"{invite} {t['stack']}")
    backdrop(svg, glow=(0.9, 1.0, 0.7))
    for i, line in enumerate(lines):
        accent = rich_text(svg, pad, first + i * leading, line, size, C)
    svg.text(pad, stack_y, t["stack"], BODY, 16, C["muted"])
    return svg


# Contribution cells by level (GitHub's own levels), flat on the card background. Shared by the graph and the snake.
LEVEL_FILLS = [over("#ffffff", 0.06, C["bg"])] + [over(C["accent"], a, C["bg"]) for a in (0.3, 0.55, 0.8, 1)]
GITHUB_LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def contribution_levels(contrib):
    """GitHub's level (0–4) per day. Older data without levels: GitHub's rule, quarters of the busiest day."""
    if len(contrib.get("levels", "")) == len(contrib["days"]):
        return [int(v) for v in contrib["levels"]]
    top = max((c for _, c in contrib["days"]), default=0)
    return [min(4, 1 + int(4 * c / top)) if c else 0 for _, c in contrib["days"]]


GRAPH_TEXT = {
    "en": {
        "total": "contributions in the last year",
        "longest": "longest streak",
        "current": "current streak",
        "days": "days",
        "busiest": "busiest day: {count}, {date}",
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "city": "A year of commits, as a skyline over the Bosphorus",
        "city_note": "each building is a week · lit windows are contributions",
        "busiest_week": "busiest week",
        "snake_eating": "a snake is eating my year of commits",
        "snake_done": [("{total}", "ink"), (" contributions eaten. Back for more tomorrow.", "soft")],
    },
    "ru": {
        "total": "контрибуций за последний год",
        "longest": "самая длинная серия",
        "current": "текущая серия",
        "days": "дн.",
        "busiest": "самый плотный день: {count}, {date}",
        "months": ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"],
        "city": "Год коммитов — силуэт города над Босфором",
        "city_note": "каждое здание — неделя · горящие окна — контрибуции",
        "busiest_week": "самая плотная неделя",
        "snake_eating": "змейка ест мой год коммитов",
        "snake_done": [("Съедено ", "soft"), ("{total}", "ink"), (" контрибуций. Завтра ещё.", "soft")],
    },
}


def contribution_stats(days):
    counts = [c for _, c in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    tail = counts[:-1] if counts and counts[-1] == 0 else counts  # today may simply not have started yet
    for c in reversed(tail):
        if not c:
            break
        current += 1
    busiest = max(range(len(days)), key=lambda i: (days[i][1], i))
    return {"longest": longest, "current": current, "busiest": busiest}


def grouped(n, lang):
    return f"{n:,}".replace(",", " " if lang == "ru" else ",")


def calendar_layout(days):
    """Cell index per day (GitHub weeks start on Sunday, so the first week is padded), week count, and the grid's left x."""
    offset = (date.fromisoformat(days[0][0]).weekday() + 1) % 7
    cells = [offset + i for i in range(len(days))]
    weeks = cells[-1] // 7 + 1
    return cells, weeks, (1200 - weeks * 20) // 2 + 2


def contribution_graph(lang, contrib):
    """The contribution calendar inked in week by week, with a hand-written note on the busiest day."""
    t = GRAPH_TEXT[lang]
    days = contrib["days"]
    stats = contribution_stats(days)
    cells, weeks, x0 = calendar_layout(days)
    step, size = 20, 16
    y0 = 214
    levels = contribution_levels(contrib)

    svg = Svg(1200, 404, f"{grouped(contrib['total'], lang)} {t['total']}")
    backdrop(svg)
    svg.styles.append(
        "@keyframes ink{from{opacity:0;transform:translateY(5px)}}"
        ".wk{animation:ink .6s cubic-bezier(.2,.7,.2,1) both}"
        "@keyframes show{from{opacity:0}}.late{animation:show .6s ease 1.7s both}"
        "@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
        ".arrow{stroke-dasharray:1;animation:draw .8s cubic-bezier(.65,0,.35,1) 1.5s both}"
        "@keyframes ping{0%{transform:scale(1);opacity:.8}80%,100%{transform:scale(2.2);opacity:0}}"
        ".ping{transform-box:fill-box;transform-origin:center;animation:ping 2.4s cubic-bezier(0,0,.2,1) 2s infinite both}"
        "@keyframes blink{0%,91%,100%{opacity:1}93%,97%{opacity:0}}.eo{animation:blink 4.6s infinite}"
        "@keyframes blinkc{0%,91%,100%{opacity:0}93%,97%{opacity:1}}.ec{animation:blinkc 4.6s infinite}"
        ".cat-still{display:none}"
        "@media (prefers-reduced-motion:reduce){.wk,.late,.arrow,.ping,.eo,.ec{animation:none}.ping,.ec{opacity:0}.cat{display:none}.cat-still{display:inline}}"
    )

    total = grouped(contrib["total"], lang)
    svg.text(64, 106, total, SERIF, 58, C["ink"])
    svg.text(64 + SERIF.width(total, 58) + 16, 104, t["total"], BODY, 19, C["soft"])
    for i, (label, value) in enumerate(((t["longest"], stats["longest"]), (t["current"], stats["current"]))):
        y = 78 + i * 28
        svg.text(1136, y, [(f"{label}  ", C["muted"]), (f"{value} {t['days']}", C["ink"])], BODY, 16, text_anchor="end")

    for week in range(weeks):
        rects = ""
        for i, cell in enumerate(cells):
            if cell // 7 != week:
                continue
            rects += el("rect", x=x0 + week * step, y=y0 + (cell % 7) * step, width=size, height=size, rx=4, fill=LEVEL_FILLS[levels[i]])
        svg.add(el("g", rects, class_="wk", style=f"animation-delay:{week * 26}ms"))

    # Month names under the first column that starts a new month.
    seen = set()
    for i, (iso, _) in enumerate(days):
        d = date.fromisoformat(iso)
        week = cells[i] // 7
        if d.day <= 7 and (d.year, d.month) not in seen and week < weeks - 1:
            seen.add((d.year, d.month))
            svg.text(x0 + week * step, y0 + 7 * step + 22, t["months"][d.month - 1], BODY, 13, C["muted"])

    # Today: a ring that keeps breathing.
    today = cells[-1]
    tx, ty = x0 + (today // 7) * step + size / 2, y0 + (today % 7) * step + size / 2
    svg.add(el("rect", x=num(tx - 11), y=num(ty - 11), width=22, height=22, rx=7, fill="none", stroke=C["accent"], stroke_width=1.5, class_="ping"))

    # Hand-written note with a curved arrow to the busiest day.
    b = stats["busiest"]
    bd = date.fromisoformat(days[b][0])
    bx, by = x0 + (cells[b] // 7) * step + size / 2, y0 + (cells[b] % 7) * step
    note = t["busiest"].format(count=days[b][1], date=f"{bd.day} {t['months'][bd.month - 1]}")
    note_w = SERIF_IT.width(note, 19)
    right_side = bx < 600
    nx = bx + 34 if right_side else bx - 34 - note_w
    ny = 174
    sx = nx - 8 if right_side else nx + note_w + 8
    svg.text(num(nx), ny, note, SERIF_IT, 19, C["soft"], class_="late")
    d = f"M{num(sx)} {ny - 6}C{num(bx + (sx - bx) * 0.35)} {ny - 8} {num(bx)} {ny + 2} {num(bx)} {num(by - 6)}"
    svg.add(
        el("path", d=d, pathLength=1, fill="none", stroke=C["accent"], stroke_width=1.6, stroke_linecap="round", class_="arrow"),
        el("path", d=f"M{num(bx - 4)} {num(by - 11)}L{num(bx)} {num(by - 5)}L{num(bx + 4)} {num(by - 11)}", fill="none", stroke=C["accent"], stroke_width=1.6, stroke_linecap="round", stroke_linejoin="round", class_="late"),
    )

    return svg


def snake(lang, contrib):
    """The graph's calendar again, eaten by a snake: palest days first, the busiest day last, then a nap."""
    t = GRAPH_TEXT[lang]
    days = contrib["days"]
    levels = contribution_levels(contrib)
    cells, weeks, x0 = calendar_layout(days)
    step, size, y0 = 20, 16, 52

    def center(col, row):
        return x0 + col * step + size / 2, y0 + row * step + size / 2

    # Eat level by level, palest first, so the snake sweeps the year several times. Within a level it goes to the
    # nearest day, steering around days it may not eat yet and around its own body: it never runs into itself.
    # The busiest day is kept for the very last bite.
    # It grows with what it eats: every contribution adds the same bit of length, so busy days add more.
    span, grows = 4, 8  # body length in cells at the start, and how many it gains by the last bite
    food = {(c // 7, c % 7): i for i, c in enumerate(cells) if levels[i]}
    meal = sum(days[i][1] for i in food.values()) or 1
    busiest = max(food, key=lambda p: (days[food[p]][1], food[p])) if food else None
    pos = (-5, 3)  # just off the card's left edge
    trail, eaten, left = [pos], [], set(food)

    def inside(p):
        return (0 <= p[0] < weeks and 0 <= p[1] < 7) or (p[1] == 3 and -5 <= p[0] < 0)

    def route(start, may_eat, avoid_body=True):
        """Shortest walk from start to the nearest day in may_eat, crossing no other uneaten day.
        A cell under the body is free again once the tail has crawled off it."""
        now = span + grows * sum(days[i][1] for _, i in eaten) / meal
        body = trail[-math.ceil(now) - 2 :]  # one cell of margin for what it gains on the way
        free_after = {cell: m + 1 for m, cell in enumerate(body)} if avoid_body else {}
        prev, steps, queue = {start: None}, {start: 0}, [start]
        for p in queue:
            if p in may_eat and p != start:
                walk = []
                while p != start:
                    walk.append(p)
                    p = prev[p]
                return walk[::-1]
            for dx, dy in ((1, 0), (0, 1), (0, -1), (-1, 0)):
                q = (p[0] + dx, p[1] + dy)
                if q in prev or not inside(q) or (q in left and q not in may_eat):
                    continue
                if steps[p] + 1 < free_after.get(q, 0):
                    continue
                prev[q], steps[q] = p, steps[p] + 1
                queue.append(q)
        return None

    for level in (1, 2, 3, 4):
        while True:
            targets = {p for p in left if levels[food[p]] <= level and (p != busiest or left == {busiest})}
            if not targets:
                break
            # Walled in: first it may eat its way out (never through the busiest day), and only as a last resort cross itself.
            spare = targets | (left - {busiest})
            walk = route(pos, targets) or route(pos, spare) or route(pos, spare, avoid_body=False) or route(pos, left, avoid_body=False)
            for pos in walk:
                trail.append(pos)
                if pos in left:
                    left.discard(pos)
                    eaten.append((len(trail) - 1, food[pos]))
    if len(trail) < 8:  # a year without commits: crawl in anyway
        trail += [(-5 + k, 3) for k in range(len(trail), 8)]

    n = len(trail) - 1
    dt = min(0.1, 26 / n)  # seconds per cell
    lead, rest = 0.6, 5.5
    end = lead + n * dt
    T = end + rest

    def at(k):
        return lead + k * dt

    def pct(sec):
        return f"{100 * min(max(sec, 0), T) / T:.3f}".rstrip("0").rstrip(".") + "%"

    def frames(name, keys):
        """keys: (seconds, css) pairs; equal times keep the last one."""
        merged = {}
        for sec, css in sorted(keys, key=lambda k: k[0]):
            merged[pct(sec)] = css
        return f"@keyframes {name}{{" + "".join(f"{p}{{{css}}}" for p, css in merged.items()) + "}"

    pts = [center(*p) for p in trail]
    turns = [k for k in range(1, n) if (trail[k][0] - trail[k - 1][0], trail[k][1] - trail[k - 1][1]) != (trail[k + 1][0] - trail[k][0], trail[k + 1][1] - trail[k][1])]
    path = "M" + "L".join(f"{num(pts[k][0])} {num(pts[k][1])}" for k in [0, *turns, n])

    # Body: dashes sliding along the path, shorter and lighter ones riding at the front, so it brightens from
    # the tail to the tip. No head, no face. It grows with every contribution it eats.
    base = span * step
    gap = n * step + 2000
    ease = 0.3

    def length(sec):
        done = sum(days[i][1] * min(max((sec - at(k)) / ease, 0), 1) for k, i in eaten)
        return base + grows * step * done / meal

    def travelled(sec):
        return step * min(max((sec - lead) / dt, 0), n)

    def dash(name, size_at, marks):
        return frames(name, [(m, f"stroke-dasharray:{num(size_at(m))} {gap};stroke-dashoffset:{num(size_at(m) - travelled(m))}") for m in marks])

    still = {0, lead, end, T}  # a fixed-length dash moves at a constant speed, so four frames are enough
    marks = still | {at(k) for k, _ in eaten} | {at(k) + ease for k, _ in eaten}
    layers = [  # (name, length, colour, width)
        ("tail", length, LEVEL_FILLS[3], 12),
        ("mid", lambda m: base * 0.6, C["accent"], 12),
        ("front", lambda m: base * 0.25, over("#f4b884", 0.5, C["accent"]), 12),
        ("tip", lambda m: 3, "#f4b884", 14),
    ]
    nap, gone, back = end + 0.5, T - 1.5, T - 1.1
    curl = pts[-span - grows - 1 :]  # where the body lies while it sleeps: the z's rise beside it, not over it
    hx, hy = max(x for x, _ in curl) + 14, min(y for _, y in curl) + 4
    svg = Svg(1200, 280, t["snake_eating"])
    backdrop(svg)
    css = [dash(name, size_at, marks if name == "tail" else still) for name, size_at, _, _ in layers]
    css += [
        frames("gone", [(0, "opacity:1"), (gone, "opacity:1"), (back, "opacity:0"), (T, "opacity:0")]),
        frames("say", [(0, "opacity:1"), (end, "opacity:1"), (end + 0.4, "opacity:0"), (T - 0.6, "opacity:0"), (T, "opacity:1")]),
        frames("done", [(0, "opacity:0"), (end + 0.4, "opacity:0"), (end + 0.9, "opacity:1"), (gone, "opacity:1"), (back, "opacity:0"), (T, "opacity:0")]),
        # Asleep: the tip breathes slowly.
        frames("rest", [(0, "opacity:1"), (nap, "opacity:1"), (nap + 1, "opacity:.45"), (nap + 2, "opacity:1"), (nap + 3, "opacity:.45"), (T, "opacity:1")]),
        f".a{{animation:{num(round(T, 2))}s linear infinite both}}",
        "@media (prefers-reduced-motion:reduce){.a{animation:none}.mv{display:none}}",
    ]

    # Cells: each eaten day goes dark as the tip reaches it and comes back just before the loop restarts.
    total = sum(c for _, c in days) or 1
    rects, bar, so_far = "", [(0, "transform:scaleX(0)"), (lead, "transform:scaleX(0)")], 0
    eaten_at = {i: k for k, i in eaten}
    for i, c in enumerate(cells):
        x, y = x0 + (c // 7) * step, y0 + (c % 7) * step
        fill = LEVEL_FILLS[levels[i]]
        style = None
        if i in eaten_at:
            k = eaten_at[i]
            css.append(frames(f"e{i}", [(0, f"fill:{fill}"), (at(k), f"fill:{fill}"), (at(k) + 0.08, f"fill:{LEVEL_FILLS[0]}"), (T - 1.2, f"fill:{LEVEL_FILLS[0]}"), (T - 0.3, f"fill:{fill}"), (T, f"fill:{fill}")]))
            style = f"animation-name:e{i}"
        rects += el("rect", x=x, y=y, width=size, height=size, rx=4, fill=fill, class_="a" if style else None, style=style)
    for k, i in eaten:
        so_far += days[i][1]
        bar.append((at(k), f"transform:scaleX({so_far / total:.4f})"))
    bar += [(T - 1.2, "transform:scaleX(1)"), (T - 0.3, "transform:scaleX(0)"), (T, "transform:scaleX(0)")]
    css.append(frames("bar", bar))
    svg.add(rects)

    # Progress: a hairline under the grid fills with the contributions eaten so far.
    gw = weeks * step - (step - size)
    svg.add(
        el("rect", x=x0, y=y0 + 152, width=gw, height=3, rx=1.5, fill="#ffffff", fill_opacity=0.06),
        el("rect", x=x0, y=y0 + 152, width=gw, height=3, rx=1.5, fill=C["accent"], class_="a mv", style="animation-name:bar;transform-box:fill-box;transform-origin:0 50%"),
    )

    body = "".join(
        el("path", d=path, fill="none", stroke=color, stroke_width=width, stroke_linecap="round", stroke_linejoin="round", class_="a", style=f"animation-name:{name}")
        for name, _, color, width in layers
    )
    zzz = ""
    for j, (dx, dy, fs) in enumerate(((0, 0, 13), (11, -12, 16), (24, -26, 20))):
        start = nap + 0.4 + j * 0.45
        css.append(frames(f"z{j}", [(0, "opacity:0;transform:translateY(4px)"), (start, "opacity:0;transform:translateY(4px)"), (start + 0.5, "opacity:1;transform:translateY(0)"), (gone, "opacity:1;transform:translateY(-3px)"), (back, "opacity:0;transform:translateY(-3px)"), (T, "opacity:0;transform:translateY(-3px)")]))
        svg.chars.setdefault(SERIF_IT.family, set()).add("z")
        zzz += el("text", "z", x=num(hx + dx), y=num(hy + dy), class_=f"{SERIF_IT.family} a", font_size=fs, fill=C["soft"], style=f"animation-name:z{j}")
    svg.add(el("g", el("g", body, class_="a", style="animation-name:rest") + zzz, class_="a mv", style="animation-name:gone"))

    # The last bite, the busiest day, the one the graph points at, pops its count out of its cell.
    if eaten:
        k, i = eaten[-1]
        cx, cy = pts[k]
        css.append(frames("pop", [
            (0, "opacity:0;transform:translateY(0)"),
            (at(k), "opacity:0;transform:translateY(0)"),
            (at(k) + 0.06, "opacity:1;transform:translateY(-2px)"),
            (at(k) + 1.1, "opacity:1;transform:translateY(-16px)"),
            (at(k) + 1.8, "opacity:0;transform:translateY(-26px)"),
            (T, "opacity:0;transform:translateY(-26px)"),
        ]))
        css.append(f".n{{fill:{C['ink']};stroke:{C['bg']};stroke-width:3px;paint-order:stroke}}")
        svg.text(num(cx), num(cy - 10), f"+{days[i][1]}", SERIF_IT, 26, text_anchor="middle", class_="a mv n", style="animation-name:pop")

    # On the right of the caption line, a running count: it starts at 0, and each bite shows the count so far
    # with "+N" next to it, until the next bite adds it in. A count stays up for a whole number of steps, so there
    # is one shared animation per length, started at its bite by a delay.
    gw_right = x0 + weeks * step - (step - size)
    if eaten:
        first = at(eaten[0][0])
        css.append(frames("t0", [(0, "opacity:1"), (first, "opacity:1"), (first + 0.01, "opacity:0"), (T, "opacity:0")]))
        svg.text(gw_right, y0 + 196, "0", SERIF, 19, C["ink"], text_anchor="end", class_="a mv", style="animation-name:t0")
    shown, so_far = set(), 0
    for j, (k, i) in enumerate(eaten):
        stay = eaten[j + 1][0] - k if j + 1 < len(eaten) else "end"
        name = f"t{stay}"
        if name not in shown:
            shown.add(name)
            up = (end + 0.4 - at(k)) if stay == "end" else stay * dt
            # Hidden at 0%: until its delay runs out, a count shows that first frame.
            css.append(frames(name, [(0, "opacity:0"), (0.01, "opacity:1"), (up, "opacity:1"), (up + 0.01, "opacity:0"), (T, "opacity:0")]))
        line = [(grouped(so_far, lang), C["ink"], SERIF), (f" +{days[i][1]}", C["accent"], SERIF_IT)]
        svg.text(gw_right, y0 + 196, line, SERIF, 19, text_anchor="end", class_="a mv", style=f"animation-name:{name};animation-delay:{at(k):.3f}s")
        so_far += days[i][1]

    # Under the grid: what is happening while it eats, the tally once it is done.
    svg.text(x0, y0 + 196, t["snake_eating"], SERIF_IT, 19, C["soft"], class_="a", style="animation-name:say")
    done = [(text.format(total=grouped(contrib["total"], lang)), C[color], SERIF if color == "ink" else SERIF_IT) for text, color in t["snake_done"]]
    svg.text(x0, y0 + 196, done, SERIF_IT, 19, class_="a mv", style="animation-name:done")
    svg.styles.append("".join(css))
    return svg


def ferry_art(hull, deck, light, wake="#ffffff"):
    """A small Istanbul ferry at the waterline (0), facing right."""
    windows = "".join(f"M{x} -9h2v2h-2z" for x in range(8, 40, 4)) + "".join(f"M{x} -14h2v2h-2z" for x in range(14, 34, 4))
    return (
        el("path", d="M-6 -1h-18M-8 2h-28", stroke=wake, stroke_opacity=0.18, stroke_linecap="round")
        + el("path", d="M0 -5H48L44 1H5Z", fill=hull)
        + el("rect", x=4, y=-11, width=38, height=6, rx=1, fill=deck)
        + el("rect", x=11, y=-16, width=24, height=5, rx=1, fill=deck)
        + el("rect", x=21, y=-23, width=5, height=7, fill=deck)
        + el("rect", x=21, y=-24, width=5, height=2.5, fill="#1b1b1b")
        + el("path", d=windows, fill=light)
    )


def window_lit(week, row, col, pct):
    # Stable pseudo-random pattern: the same data always lights the same windows.
    return (week * 7919 + row * 104729 + col * 1299709) % 100 < pct


def skyline(lang, contrib):
    """Weekly totals as buildings over the water: height and lit windows grow with contributions."""
    t = GRAPH_TEXT[lang]
    days = contrib["days"]
    first = date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7
    weekly = {}
    for i, (_, c) in enumerate(days):
        weekly[(offset + i) // 7] = weekly.get((offset + i) // 7, 0) + c
    totals = [weekly[w] for w in sorted(weekly)]
    peak = max(totals) or 1
    step, bw, depth = 20, 14, 6
    x0 = (1200 - len(totals) * step) // 2
    base = 318
    svg = Svg(1200, 430, f"{t['city']}. {t['busiest_week']}: {peak}")
    backdrop(svg)
    # A hazy far layer across the whole width, so quiet months still read as a city at night.
    far = ""
    for i in range(len(totals) * 2):
        fh = 22 + (i * 7919 % 97) / 97 * 70
        fx = x0 - 6 + i * step / 2
        far += f"M{num(fx)} {base}V{num(base - fh)}h{num(step / 2 - 1)}V{base}z"
    svg.add(el("path", d=far, fill="#ffffff", fill_opacity=0.045))
    svg.styles.append(
        "@keyframes rise{from{transform:scaleY(0)}}"
        ".bld{transform-box:fill-box;transform-origin:bottom;animation:rise .9s cubic-bezier(.2,.7,.2,1) both}"
        "@keyframes show{from{opacity:0}}.lights{animation:show .8s ease 1.3s both}"
        "@keyframes flicker{0%,100%{opacity:1}45%{opacity:.25}55%{opacity:.9}}"
        ".tw{animation:flicker 3.2s ease-in-out infinite}"
        "@keyframes drift{from{transform:translateX(-14px)}to{transform:translateX(14px)}}"
        ".rip{animation:drift 6s ease-in-out infinite alternate}"
        # Living city: some lit windows switch off for a while, some dark ones switch on.
        "@keyframes off{0%,36%{opacity:1}40%,68%{opacity:0}72%,100%{opacity:1}}"
        "@keyframes on{0%,42%{opacity:0}46%,80%{opacity:1}84%,100%{opacity:0}}"
        ".off0{animation:off 9s ease-in-out -1s infinite}.off1{animation:off 13s ease-in-out -6s infinite}.off2{animation:off 17s ease-in-out -11s infinite}"
        ".on0{animation:on 8s ease-in-out -3s infinite}.on1{animation:on 12s ease-in-out -7s infinite}.on2{animation:on 15s ease-in-out -2s infinite}"
        "@keyframes sail{from{transform:translateX(-90px)}to{transform:translateX(1290px)}}.ferry{animation:sail 75s linear infinite}"
        "@keyframes beacon{0%,100%{opacity:1}50%{opacity:.15}}.beacon{animation:beacon 1.6s ease-in-out infinite}"
        "@media (prefers-reduced-motion:reduce){.bld,.tw,.rip,.lights,.off0,.off1,.off2,.on0,.on1,.on2,.beacon{animation:none}.on0,.on1,.on2{opacity:0}"
        ".ferry{animation:none;transform:translateX(820px)}}"
    )
    svg.text(64, 76, t["city"], SERIF_IT, 24, C["ink"])
    svg.text(64, 104, t["city_note"], BODY, 15, C["muted"])
    svg.text(1136, 76, [(f"{t['busiest_week']}  ", C["muted"]), (str(peak), C["ink"])], BODY, 16, text_anchor="end")

    groups, mirror = {}, ""
    for w, total in enumerate(totals):
        share = total / peak
        h = 5 if not total else 14 + (share ** 0.7) * 176
        x, y = x0 + w * step, base - h
        body = (
            el("polygon", points=f"{x + bw},{num(y)} {x + bw + depth},{num(y - 4)} {x + bw + depth},{base - 4} {x + bw},{base}", fill="#15120f")
            + el("polygon", points=f"{x},{num(y)} {x + depth},{num(y - 4)} {x + bw + depth},{num(y - 4)} {x + bw},{num(y)}", fill="#5a4a3d")
            + el("rect", x=x, y=num(y), width=bw, height=num(h), fill="url(#facade)")
        )
        svg.add(el("g", body, class_="bld", style=f"animation-delay:{w * 22}ms"))
        mirror += el("rect", x=x, y=base, width=bw, height=num(h * 0.55), fill="#1d1916")
        if not total:
            continue
        pct = 30 + 62 * share
        rows = int((h - 10) // 7)
        for r in range(rows):
            for col, wx in enumerate((x + 3, x + 8)):
                rect = f"M{wx} {num(y + 6 + r * 7)}h3v3h-3z"
                mix = w * 7919 + r * 104729 + col * 1299709
                if window_lit(w, r, col, pct):
                    group = "tw" if (w * 31 + r * 7 + col) % 23 == 0 else f"off{mix % 3}" if mix % 4 == 0 else "lit"
                elif mix % 6 == 0:
                    group = f"on{mix % 3}"
                else:
                    continue
                groups.setdefault(group, []).append(rect)
    lit = groups.get("lit", [])
    svg.defs.append(
        el("linearGradient", el("stop", offset=0, stop_color="#3d342c") + el("stop", offset=1, stop_color="#221d19"), id="facade", x1=0, y1=0, x2=0, y2=1)
    )
    lights = el("path", d="".join(lit), fill="#f4b884", fill_opacity=0.85)
    for name in sorted(k for k in groups if k != "lit"):
        lights += el("path", d="".join(groups[name]), fill="#ffd2a6" if name == "tw" else "#f4b884", fill_opacity=0.9, class_=name)
    svg.add(el("g", lights, class_="lights"))
    # The water: a faded mirror image and a few slow ripples.
    svg.defs.append(
        el("linearGradient", el("stop", offset=0, stop_color="#fff", stop_opacity=0.5) + el("stop", offset=1, stop_color="#fff", stop_opacity=0), id="fadew", x1=0, y1=0, x2=0, y2=1)
    )
    svg.defs.append(el("mask", el("rect", x=0, y=base, width=1200, height=110, fill="url(#fadew)"), id="water"))
    svg.add(el("g", mirror + el("path", d="".join(lit), fill="#f4b884", fill_opacity=0.5, transform=f"translate(0 {2 * base}) scale(1 -1)"), mask="url(#water)"))
    svg.add(el("path", d=f"M64 {base}H1136", stroke=C["line_strong"]))
    ripples = "".join(
        el("path", d=f"M{120 + (i * 173) % 900} {base + 14 + i * 11}h{60 + (i * 37) % 80}", stroke="#ffffff", stroke_opacity=0.08, stroke_linecap="round")
        for i in range(7)
    )
    svg.add(el("g", ripples, class_="rip"))
    # The current week: an antenna with a blinking red light on its roof.
    ax, ay = x + bw / 2 + 3, y - 4
    svg.add(
        el("path", d=f"M{num(ax)} {num(ay)}V{num(ay - 11)}", stroke="#6a5847", stroke_width=1.2),
        el("circle", cx=num(ax), cy=num(ay - 12), r=5, fill="#ff5a4f", fill_opacity=0.2, class_="beacon"),
        el("circle", cx=num(ax), cy=num(ay - 12), r=2, fill="#ff5a4f", class_="beacon"),
    )
    # A ferry crossing the Bosphorus.
    svg.add(el("g", el("g", ferry_art("#22303a", "#ece4d6", "#f4b884"), transform=f"translate(0 {base + 26})"), class_="ferry"))
    return svg


def fetch_live():
    # PROFILE_TOKEN (fine-grained, read-only metadata on my repos) lets private pushes count for "latest push".
    # Without it only public repos are visible: the workflow's GITHUB_TOKEN cannot see other repos.
    profile_token = os.environ.get("PROFILE_TOKEN")
    token = profile_token or os.environ.get("GITHUB_TOKEN")
    if profile_token:
        url = "https://api.github.com/user/repos?per_page=100&affiliation=owner"
    else:
        url = f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"{USER}-profile-builder"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as response:
            repos = json.load(response)
    except urllib.error.HTTPError as error:
        if profile_token and error.code == 401:
            # Fail the run so GitHub emails about it, instead of silently freezing the status.
            raise SystemExit("PROFILE_TOKEN was rejected, it has probably expired: create a new one and update the secret")
        print(f"GitHub API unavailable ({error}), using {LIVE.relative_to(ROOT)}")
        return json.loads(LIVE.read_text())
    except (OSError, ValueError) as error:
        print(f"GitHub API unavailable ({error}), using {LIVE.relative_to(ROOT)}")
        return json.loads(LIVE.read_text())

    # The profile repo itself is left out: every bot commit would change its push date and trigger another commit.
    repos = [r for r in repos if not r["fork"] and r["name"] != USER]
    latest = max(repos, key=lambda r: r["pushed_at"])
    if latest["private"]:
        # live.json is public: a private repo is named only by its card title, or not at all.
        title = next((p["title"] for p in PROJECTS if p.get("repo_id") == latest["id"]), None)
    else:
        title = next((p["title"] for p in PROJECTS if p["repo"] == latest["name"]), latest["name"])
    return {
        "latest": {"title": title, "pushed": latest["pushed_at"][:10]},
        "repos": {
            r["name"]: {"language": r["language"], "stars": r["stargazers_count"], "pushed": r["pushed_at"][:10]}
            for r in sorted(repos, key=lambda r: r["name"].lower())
            if not r["private"]
        },
    }


def fetch_contributions():
    """Daily contribution counts for the last year. Counts only: no repository names, so private work stays private."""
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        query = '{user(login:"%s"){contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}' % USER
        request = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": query}).encode(),
            headers={"Authorization": f"Bearer {token}", "User-Agent": f"{USER}-profile-builder"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                calendar = json.load(response)["data"]["user"]["contributionsCollection"]["contributionCalendar"]
            flat = [d for w in calendar["weeks"] for d in w["contributionDays"]]
            return {
                "total": calendar["totalContributions"],
                "days": [[d["date"], d["contributionCount"]] for d in flat],
                # One digit per day, kept apart from "days" so the resume site reads the file as before.
                "levels": "".join(str(GITHUB_LEVELS[d["contributionLevel"]]) for d in flat),
            }
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Contributions unavailable ({error}), using {CONTRIB.relative_to(ROOT)}")
    return json.loads(CONTRIB.read_text())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    live = fetch_live()
    LIVE.write_text(json.dumps(live, ensure_ascii=False, indent=2) + "\n")
    contrib = fetch_contributions()
    CONTRIB.write_text(json.dumps(contrib, separators=(",", ":")) + "\n")
    outputs = {}
    for lang in LANGS:
        outputs[f"hero.{lang}.svg"] = hero(lang, live)
        outputs[f"graph.{lang}.svg"] = contribution_graph(lang, contrib)
        outputs[f"city.{lang}.svg"] = skyline(lang, contrib)
        outputs[f"snake.{lang}.svg"] = snake(lang, contrib)
        for index, project in enumerate(PROJECTS, start=1):
            outputs[f"card-{project['slug']}.{lang}.svg"] = card(project, index, lang)
        outputs[f"footer.{lang}.svg"] = footer(lang)
    # Drop blocks that are no longer generated, so the folder always matches the README.
    for stale in OUT.glob("*.svg"):
        if stale.name not in outputs:
            stale.unlink()
    for name, svg in outputs.items():
        path = OUT / name
        path.write_text(svg.render())
        print(f"{name:32} {path.stat().st_size / 1024:6.1f} KB")


if __name__ == "__main__":
    main()
