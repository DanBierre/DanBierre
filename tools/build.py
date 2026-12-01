"""Builds the profile README: a compositing node graph cut into slices (assets/*.svg: top, one per app, viewer; wide and phone, dark and light) + README.md.

python tools/build.py        full build, on Dan's PC (needs the fonts, the app screenshots and Pillow)
python tools/build.py --now  only refreshes the Recto and Genkan rows of the viewer and their release notes (stdlib only, run daily by the Action)
"""
import base64, functools, io, json, os, re, subprocess, sys, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from xml.sax.saxutils import escape as esc
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DARK = dict(ground="#12100e", ink="#ece4d4", muted="#a39b8c", surface="#1c1916", border="#2e2a25", gold="#c9a24f")
LIGHT = dict(ground="#d9d2c4", ink="#161310", muted="#4a4339", surface="#ebe5d8", border="#b8ae9d", gold="#6b4c0f")
THEMES = dict(dark=DARK, light=LIGHT)
PUBLIC = ("Recto", "Genkan")  # Shoji is private, so the Action can't read it; its row is set by the full build
try:
    NZ = ZoneInfo("Pacific/Auckland")
except ZoneInfoNotFoundError:  # Windows without tzdata; the Action runs on Linux, which has it
    NZ = timezone(timedelta(hours=13))

# ----- viewer: one row per app (the Action only touches the Recto and Genkan rows)
def gh(path):
    req = urllib.request.Request(f"https://api.github.com/repos/DanBierre/{path}", headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    return json.load(urllib.request.urlopen(req, timeout=30))

def day(iso):
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(NZ)
    return f"{d.day} {d:%b}"

WEEKS = 10

def weeks(stamps):
    """Days worked in each of the last WEEKS weeks, oldest first, from ISO commit times."""
    today, w = datetime.now(NZ).date(), [set() for _ in range(WEEKS)]
    for iso in stamps:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(NZ).date()
        k = (today - d).days // 7
        if 0 <= k < WEEKS:
            w[WEEKS - 1 - k].add(d)
    return [len(x) for x in w]

def since(): return (datetime.now(timezone.utc) - timedelta(weeks=WEEKS)).strftime("%Y-%m-%dT%H:%M:%SZ")

def latest(repo):
    """(version, release date, last 3 changes as (date, message), days worked per week) from GitHub."""
    rel = gh(f"{repo}/releases/latest")
    msgs = [(day(c["commit"]["author"]["date"]), c["commit"]["message"].split("\n")[0]) for c in gh(f"{repo}/commits?per_page=10")]
    stamps, page = [], 1
    while True:
        got = gh(f"{repo}/commits?since={since()}&per_page=100&page={page}")
        stamps += [c["commit"]["author"]["date"] for c in got]
        if len(got) < 100: break
        page += 1
    return (rel["tag_name"], "released " + day(rel["published_at"]),
            [m for m in msgs if not m[1].startswith(("Merge pull request", "Merge branch"))][:3], weeks(stamps))

def notes(repo):
    """Up to 4 bullets from the latest release, each boiled down to its bold lead or first sentence."""
    out = []
    for line in gh(f"{repo}/releases/latest")["body"].splitlines():
        if line.startswith("- "):
            x = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line[2:]).strip()
            m = re.match(r"\*\*(.+?)\*\*", x)
            out.append(cut((m[1] if m else re.split(r"(?<=[.!?])\s", x)[0]).replace("**", "").rstrip("."), 110))
    return out[:4]

def cut(s, n): return s if len(s) <= n else s[: n - 1].rstrip() + "…"

def t(x, y, s, size, fill, cls="h", extra=""):
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}"{extra}>{esc(s)}</text>'

PLATFORMS = {"Shoji": "Windows · Mac · iPhone · Android", "Recto": "Windows", "Genkan": "Chrome"}
LH, GAP = {False: 34, True: 36}, {False: 24, True: 26}  # line height and gap between apps, wide / phone

ORDER = {"Shoji": 0, "Recto": 1, "Genkan": 2}  # play-in order: each app starts a beat after the last

def bars(c, x, w, gap, days, T):
    """A small bar per week, height = days worked that week (0-7). An empty week is a flat tick. They grow in one by one from T."""
    out = []
    for i, d in enumerate(days):
        bx, y, h = x + i * (w + gap), (-3 - d * 17 / 7 if d else -2), (3 + d * 17 / 7 if d else 2)
        if d and i == len(days) - 1:  # this week: a soft halo that slowly breathes
            out.append(f'<rect class="halo" x="{bx - 3}" y="{y - 3}" width="{w + 6}" height="{h + 6}" rx="4" fill="{c["ink"]}"/>')
        out.append(f'<rect class="bar" style="animation-delay:{T + .2 + i * .07:.2f}s" x="{bx}" y="{y}" width="{w}" height="{h}" rx="1.5" '
                   f'fill="{c["ink"] if d else c["muted"]}" opacity="{.8 if d else .5}"/>')
    return "".join(out)

def row(c, app, ver, released, changes, days, phone):
    """One app in the viewer, drawn at 0,0: a header line, then its last changes. Its <g> carries the position,
    so the Action can swap the inside only (Recto and Genkan always have 3 changes, so the height never moves).
    The header fades in, then the changes line by line; the delays follow ORDER so apps play in turn."""
    lh, T = LH[phone], .4 + ORDER[app] * 1.1
    def fade(delay, *xs): return f'<g class="ln" style="animation-delay:{delay:.2f}s">{"".join(xs)}</g>'
    if phone:  # app, version, release date / date, change
        b = [fade(T, t(0, 0, app, 24, c["ink"], "m", ' font-weight="600"'), t(150, 0, ver, 24, c["muted"], "m"),
                  t(620, 0, released.replace("released ", ""), 22, c["muted"], "m", ' text-anchor="end"')), bars(c, 290, 12, 5, days, T)]
        for i, (d, msg) in enumerate(changes, 1):
            b.append(fade(T + .3 + i * .18, t(0, i * lh, d, 22, c["muted"], "m"), t(110 if d else 0, i * lh, cut(msg, 36 if d else 44), 22, c["ink"], "m")))
    else:  # app, version, platforms, release date / date, change, lined up under version and platforms
        b = [fade(T, t(0, 0, app, 22, c["ink"], "m", ' font-weight="600"'), t(170, 0, ver, 22, c["muted"], "m"),
                  t(340, 0, PLATFORMS[app], 22, c["muted"], "m"), t(1476, 0, released, 22, c["muted"], "m", ' text-anchor="end"')),
             bars(c, 1000, 16, 6, days, T)]
        for i, (d, msg) in enumerate(changes, 1):
            b.append(fade(T + .3 + i * .18, t(170, i * lh, d, 22, c["muted"], "m"), t(340, i * lh, cut(msg, 78), 22, c["ink"], "m")))
    return "".join(b)

def viewer_h(rows, phone): return (110 if phone else 70) + sum((1 + len(r[3])) * LH[phone] + GAP[phone] for r in rows)

def viewer(c, rows, x, y, w, phone):
    b = [f'<rect x="{x}" y="{y}" width="{w}" height="{viewer_h(rows, phone)}" rx="6" fill="{c["surface"]}" stroke="{c["border"]}" stroke-width="1.5"/>',
         t(x + 22, y + 34, "viewer · what's new, checked daily", 20 if phone else 19, c["muted"], "m"),
         f'<rect class="blink" x="{x + 22 + 35 * (12.8 if phone else 12.16)}" y="{y + 18}" width="{11 if phone else 10}" height="{21 if phone else 20}" fill="{c["muted"]}"/>',
         t(x + 22, y + viewer_h(rows, phone) - 30, "bars: days worked each week, last 10 weeks", 20, c["muted"], "m") if phone else
         t(x + w - 22, y + 34, "bars: days worked each week, last 10 weeks", 19, c["muted"], "m", ' text-anchor="end"')]
    ry = y + 84
    for r in rows:
        b.append(f'<g id="row-{r[0]}" transform="translate({x + 22} {ry})">{row(c, *r, phone)}</g><!--/row-->')
        ry += (1 + len(r[3])) * LH[phone] + GAP[phone]
    return "".join(b)

LINKS = {"Shoji": "https://getshoji.app", "Recto": "https://github.com/DanBierre/Recto/releases/latest", "Genkan": "https://github.com/DanBierre/Genkan/releases/latest"}

def notes_md(app, ver, released, items):
    head = f"**[{app}]({LINKS[app]})** {ver}{' · ' + released if released else ''}"
    return "\n".join([head] + [f"- {i}" for i in items])

def refresh_now():
    rows = {r: latest(r) for r in PUBLIC}
    for p in sorted(ASSETS.glob("*-view.svg")):
        c, phone, s = THEMES[p.stem.split("-")[-2]], "phone" in p.stem, p.read_text(encoding="utf-8")
        for r, data in rows.items():
            s, n = re.subn(rf'(<g id="row-{r}"[^>]*>).*?</g>(?=<!--/row-->)', lambda m: m[1] + row(c, r, *data, phone) + "</g>", s, flags=re.S)
            assert n == 1, f"row-{r} not found in {p.name}"
        p.write_text(s, encoding="utf-8")
    readme = ROOT / "README.md"
    s = readme.read_text(encoding="utf-8")
    for r, data in rows.items():
        md = notes_md(r, data[0], data[1], notes(r))
        s, n = re.subn(rf"(<!--notes-{r}-->).*?(<!--/notes-{r}-->)", lambda m: "\n".join([m[1], md, m[2]]), s, flags=re.S)
        assert n == 1, f"notes-{r} not found in README.md"
    readme.write_text(s, encoding="utf-8")

# ----- full build
FONTS = Path("C:/Dev/Personal Website v3/node_modules/@fontsource-variable")
DEV = Path("C:/Dev")
SHOJI_PKG = DEV / "Shoji/Shoji App Dev/Shoji Main/package.json"
SHOJI_IMG = DEV / "Shoji/Shoji Website Main/build/img"
RECTO_IMG = DEV / "Recto/docs/screenshots"
GENKAN_IMG = DEV / "Genkan/store/screens"
CODE = (.08, 0, .6, .47)  # Recto: the code, a bit bigger than the whole window
SHOTS = {  # (screenshot, crop box as fractions or None, fit) per app and theme: the same screen in both where the app has both
    "Shoji": {m: (SHOJI_IMG / f"{m}-timer.png", None, "contain") for m in THEMES},  # the Focus ring, whole, as the hero
    "Recto": {m: (RECTO_IMG / f"editor-{m}.png", CODE, "cover") for m in THEMES},
    "Genkan": {"dark": (GENKAN_IMG / "3-planet.png", None, "cover"),
               "light": (GENKAN_IMG / "4-sunrise.png", None, "cover")},  # Genkan is dark-only; the warm sunrise sits better on paper
}
SW, SH = 440, 275  # stamp size in the wide graph (8:5)

@functools.lru_cache(None)
def b64(p): return base64.b64encode(Path(p).read_bytes()).decode()

def stamp_jpg(shot):
    from PIL import Image
    p, box, fit = shot
    W, H = SW * 2, SH * 2
    im = Image.open(p).convert("RGB")
    if box: im = im.crop(tuple(round(v * (im.width, im.height)[k % 2]) for k, v in enumerate(box)))
    if fit == "contain":  # whole screen in the middle, sides filled with the screen's own background
        canvas = Image.new("RGB", (W, H), im.getpixel((2, im.height // 2)))
        s = min(W / im.width, H / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        canvas.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
    else:  # cover, keep the top
        s = max(W / im.width, H / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        left = (im.width - W) // 2
        canvas = im.crop((left, 0, left + W, H))
    buf = io.BytesIO(); canvas.save(buf, "JPEG", quality=82, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()

READS = [("3D compositing", "renders, mattes, roto", "B"), ("Japanese", "studying for N2", "A"), ("Auckland, NZ", "36°51'S 174°46'E", "A2")]
WRITES = [("Shoji", "planner · focus · money · journal"), ("Recto", "text editor"), ("Genkan", "new tab page")]

def pop(delay, s):
    """A node that fades up into place; delay is when, in seconds, so the graph plays in top to bottom."""
    return f'<g class="pop" style="animation-delay:{delay:.2f}s">{s}</g>'

def graph(c, mode, rows, phone):
    """Flows top to bottom like a Nuke tree: three reads into a merge (inputs B, A, A2), out to three writes.
    Returns the picture as slices, one per clickable part: [(name, viewBox (x, y, w, h), kind, body)].
    Every slice is cropped from the same coordinates, and a wire that crosses a seam is drawn in both, so it lines up."""
    def card(x, y, w, h, fill="surface", stroke="border", sw=1.5):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{c[fill]}" stroke="{c[stroke]}" stroke-width="{sw}"/>'
    def wire(d):
        return (f'<path d="{d}" fill="none" stroke="{c["muted"]}" stroke-width="2.2"/>'
                f'<path d="{d}" class="flow" fill="none" stroke="{c["ink"]}" stroke-width="3" stroke-linecap="round"/>')
    def pipe(x1, y1, x2, y2, label=None):
        m = (y1 + y2) / 2
        s = wire(f"M{x1} {y1} C{x1} {m} {x2} {m} {x2} {y2}") + f'<circle cx="{x2}" cy="{y2}" r="5" fill="{c["muted"]}"/>'
        if not label:
            return s
        left = x1 > x2  # pipe arrives from the right, so keep the letter off it
        return s + t(x2 - 9 if left else x2 + 9, y2 - 10, label, 17, c["muted"], "m", ' text-anchor="end"' if left else "")
    def stamp(x, y, w, name, sub, iw, ih, fs):  # write node with a postage stamp, the way Nuke shows a thumbnail
        return (card(x, y, w, ih + 120)
                + t(x + 20, y + 32, "write", fs[0], c["muted"], "m")
                + t(x + 20, y + 72, name, fs[1], c["ink"], extra=' font-weight="500"')
                + t(x + w - 20, y + 72, sub, fs[2], c["muted"], extra=' text-anchor="end"')
                + f'<clipPath id="c{name}"><rect x="{x+20}" y="{y+96}" width="{iw}" height="{ih}" rx="4"/></clipPath>'
                + f'<image x="{x+20}" y="{y+96}" width="{iw}" height="{ih}" clip-path="url(#c{name})" '
                  f'href="data:image/jpeg;base64,{stamp_jpg(SHOTS[name][mode])}"/>')
    def merge(x, y, w, fs):
        return (card(x, y, w, 104, stroke="gold", sw=2.5) + t(x + 22, y + 32, "merge", 19, c["gold"], "m")
                + t(x + 22, y + 70, "Dan Bierre", fs, c["ink"], extra=' font-weight="600"')
                + t(x + 22, y + 94, "self-taught dev", 20, c["muted"]))
    names = [w[0].lower() for w in WRITES]
    top = []
    if not phone:
        W, mx, my, wy = 1600, 620, 210, 400
        for i, (x, (name, sub, inp), dx) in enumerate(zip([80, 620, 1160], READS, (-90, 0, 90))):
            top += [pipe(x + 180, 144, mx + 180 + dx, my, inp),
                    pop(i * .12, card(x, 40, 360, 104, fill="ground") + t(x + 22, 72, "read", 19, c["muted"], "m")
                        + t(x + 22, 106, name, 30, c["ink"], extra=' font-weight="500"') + t(x + 22, 132, sub, 20, c["muted"]))]
        top.append(pop(.45, merge(mx, my, 360, 34)))
        cards = []
        for i, (x, (name, sub)) in enumerate(zip([40, 560, 1080], WRITES)):
            p = pipe(mx + 180, my + 104, x + 240, wy)
            top.append(p)
            cards.append(p + pop(.75 + i * .12, stamp(x, wy, 480, name, sub, SW, SH, (19, 34, 21))))
        vy = wy + SH + 120 + 60
        view, H = viewer(c, rows, 40, vy, 1520, False), vy + viewer_h(rows, False) + 40
        y1, y2 = wy - 8, vy - 20  # seams: just above the cards' pipe ends, and in the gap above the viewer
        xs = [0, 540, 1060, W]    # card seams sit in the gaps between the cards
        return [("top", (0, 0, W, y1), "top", "".join(top))] + [
            (n, (xs[i], y1, xs[i + 1] - xs[i], y2 - y1), "mid", cards[i]) for i, n in enumerate(names)] + [
            ("view", (0, y2, W, H - y2), "end", view)]
    # one column, bigger type, for a ~350px wide phone screen
    W, mx, my = 720, 180, 170
    for i, (x, (name, sub, inp), dx) in enumerate(zip([30, 257, 484], READS, (-90, 0, 90))):
        top += [pipe(x + 103, 110, mx + 180 + dx, my, inp),
                pop(i * .12, card(x, 30, 206, 80, fill="ground") + t(x + 16, 58, "read", 18, c["muted"], "m")
                    + t(x + 16, 92, name, 22, c["ink"], extra=' font-weight="500"'))]
    top.append(pop(.45, merge(mx, my, 360, 34)))
    iw = 590; ih = round(iw * SH / SW)
    y0, gap = my + 104 + 60, 30
    ys = [y0 + i * (ih + 120 + gap) for i in range(3)]
    # one trunk down the left edge, a branch into each write
    trunk = wire(f"M{mx + 180} {my + 104} C{mx + 180} {y0} 28 {my + 104} 28 {y0} L28 {ys[-1] + 52}")
    top.append(trunk)
    cards = [trunk + wire(f"M28 {y + 52} L64 {y + 52}") + f'<circle cx="64" cy="{y + 52}" r="5" fill="{c["muted"]}"/>'
             + pop(.75 + i * .12, stamp(64, y, 630, name, sub, iw, ih, (22, 38, 26))) for i, (y, (name, sub)) in enumerate(zip(ys, WRITES))]
    vy = ys[-1] + ih + 120 + 40
    view, H = viewer(c, rows, 30, vy, 664, True), vy + viewer_h(rows, True) + 30
    cuts = [y0 - gap // 2, ys[1] - gap // 2, ys[2] - gap // 2, vy - 20]  # seams sit in the gaps between the cards
    return [("top", (0, 0, W, cuts[0]), "top", "".join(top))] + [
        (n, (0, cuts[i], W, cuts[i + 1] - cuts[i]), "mid", cards[i]) for i, n in enumerate(names)] + [
        ("view", (0, cuts[3], W, H - cuts[3]), "end", view)]

FONT_FILES = {"h": "hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2", "m": "geist-mono/files/geist-mono-latin-wght-normal.woff2"}

def svg(c, vb, kind, body):
    """One slice. The ground colour runs past the edges that touch another slice, so only the picture's outer corners are round."""
    x, y, w, h = vb
    ground = {"top": (x, y, w, h + 20, ' rx="8"'), "end": (x, y - 20, w, h + 20, ' rx="8"'), "mid": (x - 20, y - 20, w + 40, h + 40, "")}[kind]
    fonts = "".join(f'@font-face{{font-family:{k.upper()};font-weight:100 900;src:url(data:font/woff2;base64,{b64(FONTS / f)}) format("woff2")}}\n'
                    for k, f in FONT_FILES.items() if f'class="{k}"' in body)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" width="{w}" height="{h}">
<defs><style>
{fonts}.h{{font-family:H,sans-serif}} .m{{font-family:M,monospace;letter-spacing:.04em}}
.flow{{stroke-dasharray:2 46;opacity:.55;animation:flow 2.4s linear infinite}}
@keyframes flow{{to{{stroke-dashoffset:-48}}}}
.blink{{animation:blink 1.1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.pop{{animation:pop .7s ease-out both}}
@keyframes pop{{from{{opacity:0;transform:translateY(10px)}}}}
.ln{{animation:ln .5s ease-out both}}
@keyframes ln{{from{{opacity:0;transform:translateX(-8px)}}}}
.bar{{transform-box:fill-box;transform-origin:50% 100%;animation:grow .7s cubic-bezier(.2,.8,.2,1) both}}
@keyframes grow{{from{{transform:scaleY(0)}}}}
.halo{{opacity:0;animation:halo 3s ease-in-out 2.4s infinite}}
@keyframes halo{{50%{{opacity:.22}}}}
@media (prefers-reduced-motion:reduce){{.flow{{display:none}} .blink,.pop,.ln,.bar,.halo{{animation:none}}}}
</style></defs>
<rect x="{ground[0]}" y="{ground[1]}" width="{ground[2]}" height="{ground[3]}"{ground[4]} fill="{c["ground"]}"/>
{body}
</svg>'''

ALT = "Dan's path as a compositing node graph: 3D compositing, Japanese and Auckland merge into Dan, who outputs Shoji, Recto and Genkan."
APP_ALT = {"shoji": "Shoji, a planner for working from home. Opens getshoji.app.", "recto": "Recto, a text editor for Windows. Opens its GitHub page.",
           "genkan": "Genkan, a new tab page for Chrome. Opens its GitHub page."}
VIEW_ALT = "Viewer: each app's version, how many days a week I've worked on it lately, and its last few changes."
BLANK = "assets/blank.svg"  # a 1px-tall nothing, shown in place of the slices meant for the other screen size

def pic(part, width, alt, show, href=None):
    """One slice as a floated image (floats butt up against each other with no gaps).
    show: 'both' = a wide file and a phone file, 'wide' = hidden on phones, 'phone' = hidden on wide screens."""
    f = lambda phone, mode: f"assets/{'phone-' if phone else ''}{mode}-{part}.svg"
    dark = "(prefers-color-scheme: dark)"
    if show == "both":
        src = [(f"{dark} and (max-width: 600px)", f(1, "dark")), ("(max-width: 600px)", f(1, "light")), (dark, f(0, "dark"))]
        img = f(0, "light")
    elif show == "wide":
        src, img = [("(max-width: 600px)", BLANK), (dark, f(0, "dark"))], f(0, "light")
    else:
        src, img = [("(min-width: 601px)", BLANK), (dark, f(1, "dark"))], f(1, "light")
    p = "<picture>" + "".join(f'<source media="{m}" srcset="{s}">' for m, s in src) + f'<img align="left" src="{img}" width="{width}" alt="{alt}"></picture>'
    return f'<a href="{href}">{p}</a>' if href else p

def readme(blocks):
    """The page. blocks: the release notes per app, as markdown (the Action swaps Recto and Genkan between their markers)."""
    urls = {"shoji": "https://getshoji.app", "recto": "https://github.com/DanBierre/Recto", "genkan": "https://github.com/DanBierre/Genkan"}
    parts = [pic("top", "100%", ALT, "both", "https://danbierre.dev")]
    parts += [pic(n, w, APP_ALT[n], "wide", urls[n]) for n, w in zip(urls, ("33.75%", "32.5%", "33.75%"))]
    parts += [pic(n, "100%", APP_ALT[n], "phone", urls[n]) for n in urls]
    parts += [pic("view", "100%", VIEW_ALT, "both"), '<br clear="all">']
    notes_html = "".join(f"<!--notes-{a}-->\n{md}\n<!--/notes-{a}-->\n\n" for a, md in blocks.items())
    return f"""{"".join(parts)}

<details>
<summary><b>What I've been up to</b></summary>

{notes_html}</details>

Hey, I'm Dan. I spent years in Nuke compositing 3D renders, and old habits die hard, so even my profile ended up as a node graph. Things go in at the top and come out the bottom. Click an app in the picture to have a look.

I'm from Auckland, NZ. I like making small tools that take a bit of hassle out of everyday life, the kind of thing I reckon most people could use. Japanese has been a big part of my life for years, and I lived there for a while too, so a few Japanese names crept into my apps.

- [**Shoji**](https://getshoji.app). A planner for working from home, and a fair bit more. Your day in blocks, a focus timer, time tracking, invoices, a money planner, habit trackers, reminders and a journal, all in one spot. Runs on Windows, Mac, iPhone and Android.
- [**Recto**](https://github.com/DanBierre/Recto). A small, quiet text editor for Windows. Free and open source, so [grab it](https://github.com/DanBierre/Recto/releases/latest) if you're keen.
- [**Genkan**](https://github.com/DanBierre/Genkan). A calm new tab page for Chrome, and browsers built on it.

Shoji's code is private because it's a paid app, but I'm happy to show you round it. Flick me a message through [danbierre.dev](https://danbierre.dev).
"""

SKIP = re.compile(r"\b(shots?|screenshots?|plans?|design|tests?|docs?|handoff|roadmap|queue|lint|refactor|bump|merge)\b", re.I)

def shoji_notes():
    """Shoji is private, so its 'notes' are the last few feature-looking commit lines from the local repo."""
    log = subprocess.run(["git", "-C", str(SHOJI_PKG.parent), "log", "-60", "--format=%s"], capture_output=True, text=True, check=True).stdout
    return [m for m in dict.fromkeys(log.splitlines()) if not SKIP.search(m)][:5]

def build():
    log = subprocess.run(["git", "-C", str(SHOJI_PKG.parent), "log", f"--since={since()}", "--format=%aI"], capture_output=True, text=True, check=True).stdout
    ver = "v" + json.loads(SHOJI_PKG.read_text(encoding="utf-8"))["version"]
    shoji = ("Shoji", ver, "", [("", "code's private, keen to show you round")], weeks(log.split()))
    data = {r: latest(r) for r in PUBLIC}
    rows = [shoji] + [(r, *d) for r, d in data.items()]
    for mode, c in THEMES.items():
        for phone in (False, True):
            for name, vb, kind, body in graph(c, mode, rows, phone):
                (ASSETS / f"{'phone-' if phone else ''}{mode}-{name}.svg").write_text(svg(c, vb, kind, body), encoding="utf-8")
    (ASSETS / "blank.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1" width="1000" height="1"/>', encoding="utf-8")
    blocks = {"Shoji": notes_md("Shoji", ver, "latest changes", shoji_notes())}
    blocks.update({r: notes_md(r, d[0], d[1], notes(r)) for r, d in data.items()})
    (ROOT / "README.md").write_text(readme(blocks), encoding="utf-8")

if __name__ == "__main__":
    refresh_now() if "--now" in sys.argv else build()
