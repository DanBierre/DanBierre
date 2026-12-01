"""Builds the profile README: a compositing node graph (assets/graph-*.svg, wide and phone, dark and light) + README.md.

python tools/build.py        full build, on Dan's PC (needs the fonts, the app screenshots and Pillow)
python tools/build.py --now  only refreshes the Recto and Genkan rows of the viewer (stdlib only, run daily by the Action)
"""
import base64, io, json, os, re, subprocess, sys, urllib.request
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

def cut(s, n): return s if len(s) <= n else s[: n - 1].rstrip() + "…"

def t(x, y, s, size, fill, cls="h", extra=""):
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}"{extra}>{esc(s)}</text>'

PLATFORMS = {"Shoji": "Windows · Mac · iPhone · Android", "Recto": "Windows", "Genkan": "Chrome"}
LH, GAP = {False: 34, True: 36}, {False: 24, True: 26}  # line height and gap between apps, wide / phone

def bars(c, x, w, gap, days):
    """A small bar per week, height = days worked that week (0-7). An empty week is a flat tick."""
    return "".join(f'<rect x="{x + i * (w + gap)}" y="{-3 - d * 17 / 7 if d else -2}" width="{w}" height="{3 + d * 17 / 7 if d else 2}" rx="1.5" '
                   f'fill="{c["ink"] if d else c["muted"]}" opacity="{.8 if d else .5}"/>' for i, d in enumerate(days))

def row(c, app, ver, released, changes, days, phone):
    """One app in the viewer, drawn at 0,0: a header line, then its last changes. Its <g> carries the position,
    so the Action can swap the inside only (Recto and Genkan always have 3 changes, so the height never moves)."""
    lh = LH[phone]
    if phone:  # app, version, release date / date, change
        b = [t(0, 0, app, 24, c["ink"], "m", ' font-weight="600"'), t(150, 0, ver, 24, c["muted"], "m"),
             t(620, 0, released.replace("released ", ""), 22, c["muted"], "m", ' text-anchor="end"'), bars(c, 290, 12, 5, days)]
        for i, (d, msg) in enumerate(changes, 1):
            b += [t(0, i * lh, d, 22, c["muted"], "m"), t(110 if d else 0, i * lh, cut(msg, 36 if d else 44), 22, c["ink"], "m")]
    else:  # app, version, platforms, release date / date, change, lined up under version and platforms
        b = [t(0, 0, app, 22, c["ink"], "m", ' font-weight="600"'), t(170, 0, ver, 22, c["muted"], "m"),
             t(340, 0, PLATFORMS[app], 22, c["muted"], "m"), t(1476, 0, released, 22, c["muted"], "m", ' text-anchor="end"'), bars(c, 1000, 16, 6, days)]
        for i, (d, msg) in enumerate(changes, 1):
            b += [t(170, i * lh, d, 22, c["muted"], "m"), t(340, i * lh, cut(msg, 78), 22, c["ink"], "m")]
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
        b.append(f'<g id="row-{r[0]}" transform="translate({x + 22} {ry})">{row(c, *r, phone)}</g>')
        ry += (1 + len(r[3])) * LH[phone] + GAP[phone]
    return "".join(b)

def refresh_now():
    rows = {r: latest(r) for r in PUBLIC}
    for p in sorted(ASSETS.glob("graph-*.svg")):
        c, phone, s = THEMES[p.stem.split("-")[-1]], "phone" in p.stem, p.read_text(encoding="utf-8")
        for r, data in rows.items():
            s, n = re.subn(rf'(<g id="row-{r}"[^>]*>).*?</g>', lambda m: m[1] + row(c, r, *data, phone) + "</g>", s, flags=re.S)
            assert n == 1, f"row-{r} not found in {p.name}"
        p.write_text(s, encoding="utf-8")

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

def graph(c, mode, rows, phone):
    """Flows top to bottom like a Nuke tree: three reads into a merge (inputs B, A, A2), out to three writes."""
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
    b = []
    if not phone:
        W, mx, my, wy = 1600, 620, 210, 400
        rx = [80, 620, 1160]
        for x, (name, sub, inp), dx in zip(rx, READS, (-90, 0, 90)):
            b += [pipe(x + 180, 144, mx + 180 + dx, my, inp), card(x, 40, 360, 104, fill="ground"),
                  t(x + 22, 72, "read", 19, c["muted"], "m"), t(x + 22, 106, name, 30, c["ink"], extra=' font-weight="500"'),
                  t(x + 22, 132, sub, 20, c["muted"])]
        b.append(merge(mx, my, 360, 34))
        for x, (name, sub) in zip([40, 560, 1080], WRITES):
            b += [pipe(mx + 180, my + 104, x + 240, wy), stamp(x, wy, 480, name, sub, SW, SH, (19, 34, 21))]
        vy = wy + SH + 120 + 60
        b.append(viewer(c, rows, 40, vy, 1520, False))
        H = vy + viewer_h(rows, False) + 40
    else:  # one column, bigger type, for a ~350px wide phone screen
        W, mx, my = 720, 180, 170
        for x, (name, sub, inp), dx in zip([30, 257, 484], READS, (-90, 0, 90)):
            b += [pipe(x + 103, 110, mx + 180 + dx, my, inp), card(x, 30, 206, 80, fill="ground"),
                  t(x + 16, 58, "read", 18, c["muted"], "m"), t(x + 16, 92, name, 22, c["ink"], extra=' font-weight="500"')]
        b.append(merge(mx, my, 360, 34))
        iw = 590; ih = round(iw * SH / SW)
        y0, gap = my + 104 + 60, 30
        ys = [y0 + i * (ih + 120 + gap) for i in range(3)]
        # one trunk down the left edge, a branch into each write
        b.append(wire(f"M{mx + 180} {my + 104} C{mx + 180} {y0} 28 {my + 104} 28 {y0} L28 {ys[-1] + 52}"))
        for y, (name, sub) in zip(ys, WRITES):
            b += [wire(f"M28 {y + 52} L64 {y + 52}") + f'<circle cx="64" cy="{y + 52}" r="5" fill="{c["muted"]}"/>',
                  stamp(64, y, 630, name, sub, iw, ih, (22, 38, 26))]
        vy = ys[-1] + ih + 120 + 40
        b.append(viewer(c, rows, 30, vy, 664, True))
        H = vy + viewer_h(rows, True) + 30
    return W, H, f'<rect width="{W}" height="{H}" rx="8" fill="{c["ground"]}"/>' + "".join(b)

def svg(body, w, h):
    hanken = b64(FONTS / "hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2")
    geist = b64(FONTS / "geist-mono/files/geist-mono-latin-wght-normal.woff2")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs><style>
@font-face{{font-family:H;font-weight:100 900;src:url(data:font/woff2;base64,{hanken}) format("woff2")}}
@font-face{{font-family:M;font-weight:100 900;src:url(data:font/woff2;base64,{geist}) format("woff2")}}
.h{{font-family:H,sans-serif}} .m{{font-family:M,monospace;letter-spacing:.04em}}
.flow{{stroke-dasharray:2 46;opacity:.55;animation:flow 2.4s linear infinite}}
@keyframes flow{{to{{stroke-dashoffset:-48}}}}
.blink{{animation:blink 1.1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.flow{{display:none}} .blink{{animation:none}}}}
</style></defs>
{body}
</svg>'''

ALT = "Dan's path as a compositing node graph: 3D compositing, Japanese and Auckland merge into Dan, who outputs Shoji, Recto and Genkan, each with a screenshot. Below, each app's version, how many days a week I've worked on it lately, and its last few changes."
README = f"""<a href="https://danbierre.dev"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/graph-phone-dark.svg"><source media="(max-width: 600px)" srcset="assets/graph-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="assets/graph-dark.svg"><img src="assets/graph-light.svg" alt="{ALT}" width="100%"></picture></a>

Hey, I'm Dan. I spent years in Nuke compositing 3D renders, and old habits die hard, so even my profile ended up as a node graph. Things go in at the top and come out the bottom.

I'm from Auckland, NZ. I like making small tools that take a bit of hassle out of everyday life, the kind of thing I reckon most people could use. Japanese has been a big part of my life for years, and I lived there for a while too, so a few Japanese names crept into my apps.

- [**Shoji**](https://getshoji.app). A planner for working from home, and a fair bit more. Your day in blocks, a focus timer, time tracking, invoices, a money planner, habit trackers, reminders and a journal, all in one spot. Runs on Windows, Mac, iPhone and Android.
- [**Recto**](https://github.com/DanBierre/Recto). A small, quiet text editor for Windows. Free and open source, so [grab it](https://github.com/DanBierre/Recto/releases/latest) if you're keen.
- [**Genkan**](https://github.com/DanBierre/Genkan). A calm new tab page for Chrome, and browsers built on it.

Shoji's code is private because it's a paid app, but I'm happy to show you round it. Flick me a message through [danbierre.dev](https://danbierre.dev).
"""

def build():
    log = subprocess.run(["git", "-C", str(SHOJI_PKG.parent), "log", f"--since={since()}", "--format=%aI"], capture_output=True, text=True, check=True).stdout
    shoji = ("Shoji", "v" + json.loads(SHOJI_PKG.read_text(encoding="utf-8"))["version"], "", [("", "code's private, keen to show you round")], weeks(log.split()))
    rows = [shoji] + [(r, *latest(r)) for r in PUBLIC]
    for mode, c in THEMES.items():
        for phone in (False, True):
            w, h, body = graph(c, mode, rows, phone)
            (ASSETS / f"graph-{'phone-' if phone else ''}{mode}.svg").write_text(svg(body, w, h), encoding="utf-8")
    (ROOT / "README.md").write_text(README, encoding="utf-8")

if __name__ == "__main__":
    refresh_now() if "--now" in sys.argv else build()
