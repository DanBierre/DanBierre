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

def timeline(c, x, w, gap, days, T, phone):
    """A Nuke-style timeline strip: a baseline with a tick per week, a bar per week (height = days worked, 0-7),
    a gold playhead that slides onto the past 7 days, and a label. An empty week is a flat tick."""
    step, n = w + gap, len(days)
    out = [f'<path d="M{x - 4} 3H{x + n * step - gap + 4}" stroke="{c["muted"]}" stroke-width="1.5" opacity=".6"/>']
    for i, d in enumerate(days):
        bx, y, h = x + i * step, (-3 - d * 17 / 7 if d else -2), (3 + d * 17 / 7 if d else 2)
        out.append(f'<path d="M{bx + w / 2} 3v4" stroke="{c["muted"]}" stroke-width="1.5" opacity=".6"/>')
        if d and i == n - 1:  # the past 7 days: a soft halo that slowly breathes
            out.append(f'<rect class="halo" x="{bx - 3}" y="{y - 3}" width="{w + 6}" height="{h + 6}" rx="4" fill="{c["ink"]}"/>')
        out.append(f'<rect class="bar" style="animation-delay:{T + .2 + i * .07:.2f}s" x="{bx}" y="{y}" width="{w}" height="{h}" rx="1.5" '
                   f'fill="{c["ink"] if d else c["muted"]}" opacity="{.8 if d else .5}"/>')
    cx, d = x + (n - 1) * step + w / 2, days[-1]
    out.append(f'<g class="ph" style="--d:{-(n - 1) * step}px;animation-delay:{T + .2:.2f}s"><path d="M{cx} -22V8" stroke="{c["gold"]}" stroke-width="2"/>'
               f'<path d="M{cx - 5} -30H{cx + 5}L{cx} -21Z" fill="{c["gold"]}"/></g>')
    label = f"{d} day{'' if d == 1 else 's'}" if phone else f"past week: {d} day{'' if d == 1 else 's'}"
    out.append(f'<g class="ln" style="animation-delay:{T + .9:.2f}s">{t(x + n * step + 8, 0, label, 19, c["ink"], "m")}</g>')
    return "".join(out)

def row(c, app, ver, released, changes, days, phone):
    """One app in the viewer, drawn at 0,0: a header line, then its last changes. Its <g> carries the position,
    so the Action can swap the inside only (Recto and Genkan always have 3 changes, so the height never moves).
    The header fades in, then the changes line by line; the delays follow ORDER so apps play in turn."""
    lh, T = LH[phone], .4 + ORDER[app] * 1.1
    def fade(delay, *xs): return f'<g class="ln" style="animation-delay:{delay:.2f}s">{"".join(xs)}</g>'
    def new(i, d, x, lh):  # a gold tick marks each app's newest change
        return f'<rect x="{x}" y="{i * lh - 16}" width="4" height="19" rx="1" fill="{c["gold"]}"/>' if i == 1 and d else ""
    if phone:  # app, version, release date / date, change
        b = [fade(T, t(0, 0, app, 24, c["ink"], "m", ' font-weight="600"'), t(150, 0, ver, 24, c["muted"], "m"),
                  t(620, 0, released.replace("released ", ""), 22, c["muted"], "m", ' text-anchor="end"')), timeline(c, 290, 10, 4, days, T, True)]
        for i, (d, msg) in enumerate(changes, 1):
            b.append(fade(T + .3 + i * .18, new(i, d, -13, lh), t(0, i * lh, d, 22, c["gold"] if i == 1 and d else c["muted"], "m"),
                          t(110 if d else 0, i * lh, cut(msg, 36 if d else 44), 22, c["ink"], "m")))
    else:  # app, version, platforms, release date / date, change, lined up under version and platforms
        b = [fade(T, t(0, 0, app, 22, c["ink"], "m", ' font-weight="600"'), t(170, 0, ver, 22, c["muted"], "m"),
                  t(340, 0, PLATFORMS[app], 22, c["muted"], "m"), t(1476, 0, released, 22, c["muted"], "m", ' text-anchor="end"')),
             timeline(c, 830, 14, 5, days, T, False)]
        for i, (d, msg) in enumerate(changes, 1):
            b.append(fade(T + .3 + i * .18, new(i, d, 157, lh), t(170, i * lh, d, 22, c["gold"] if i == 1 and d else c["muted"], "m"),
                          t(340, i * lh, cut(msg, 78), 22, c["ink"], "m")))
    return "".join(b)

def today():
    n = datetime.now(NZ)
    return f"{n.day} {n:%b %Y}"

def render_stamp(c, phone, when):
    """A status dot and the date of the last daily refresh, drawn right-aligned at 0,0."""
    size, label = (20, when) if phone else (19, f"last render {when}")
    return f'<circle class="live" cx="{-len(label) * .64 * size - 14:.1f}" cy="-6" r="5" fill="{c["gold"]}"/>' + t(0, 0, label, size, c["muted"], "m", ' text-anchor="end"')

def viewer_h(rows, phone): return 110 + sum((1 + len(r[3])) * LH[phone] + GAP[phone] for r in rows)

def viewer(c, rows, x, y, w, phone):
    b = [f'<rect x="{x}" y="{y}" width="{w}" height="{viewer_h(rows, phone)}" rx="6" fill="{c["surface"]}" stroke="{c["border"]}" stroke-width="1.5"/>',
         t(x + 22, y + 34, "viewer · what's new, checked daily", 20 if phone else 19, c["muted"], "m"),
         f'<rect class="blink" x="{x + 22 + 35 * (12.8 if phone else 12.16)}" y="{y + 18}" width="{11 if phone else 10}" height="{21 if phone else 20}" fill="{c["muted"]}"/>',
         f'<g id="stamp" transform="translate({x + w - 22} {y + 34})">{render_stamp(c, phone, today())}</g><!--/stamp-->',
         t(x + 22, y + viewer_h(rows, phone) - 30, "days worked per week, last 10 weeks" if phone else
           "timeline: days worked per week, last 10 weeks · gold playhead = the past 7 days", 19, c["muted"], "m")]
    ry = y + 84
    for r in rows:
        b.append(f'<g id="row-{r[0]}" transform="translate({x + 22} {ry})">{row(c, *r, phone)}</g><!--/row-->')
        ry += (1 + len(r[3])) * LH[phone] + GAP[phone]
    return "".join(b)

LINKS = {"Shoji": "https://getshoji.app", "Recto": "https://github.com/DanBierre/Recto/releases/latest", "Genkan": "https://github.com/DanBierre/Genkan/releases/latest"}

def notes_md(app, ver, released, items):
    head = f"**[{app}]({LINKS[app]})** {ver}{' · ' + released if released else ''}"
    return "\n".join([head] + [f"- {i}" for i in items])

def badge(c, ver, released, size):
    """Version and release date on a card, right-aligned at 0,0."""
    return t(0, 0, f"{ver} · {released.replace('released ', '')}" if released else ver, size, c["muted"], "m", ' text-anchor="end"')

def now_md():
    """The newest public commit, plus what I'm studying."""
    c, r = max(((gh(f"{r}/commits?per_page=1")[0], r) for r in PUBLIC), key=lambda x: x[0]["commit"]["author"]["date"])
    msg = re.sub(r"[`*_<>\[\]]", "", c["commit"]["message"].split("\n")[0])
    return f"**Right now:** the latest public commit is to [{r}](https://github.com/DanBierre/{r}) on {day(c['commit']['author']['date'])} (“{cut(msg, 60)}”). Japanese: studying for N2."

def refresh_now():
    rows = {r: latest(r) for r in PUBLIC}
    for p in sorted(ASSETS.glob("*.svg")):
        m = re.fullmatch(r"(phone-)?(dark|light)-(view|recto|genkan)", p.stem)
        if not m:
            continue
        phone, c, name, s = bool(m[1]), THEMES[m[2]], m[3], p.read_text(encoding="utf-8")
        if name == "view":
            for r, data in rows.items():
                s, n = re.subn(rf'(<g id="row-{r}"[^>]*>).*?</g>(?=<!--/row-->)', lambda x: x[1] + row(c, r, *data, phone) + "</g>", s, flags=re.S)
                assert n == 1, f"row-{r} not found in {p.name}"
            s, n = re.subn(r'(<g id="stamp"[^>]*>).*?</g>(?=<!--/stamp-->)', lambda x: x[1] + render_stamp(c, phone, today()) + "</g>", s, flags=re.S)
            assert n == 1, f"stamp not found in {p.name}"
        else:
            r, data = name.title(), rows[name.title()]
            s, n = re.subn(rf'(<g id="badge-{r}"[^>]*>).*?</g>(?=<!--/badge-->)', lambda x: x[1] + badge(c, data[0], data[1], 22 if phone else 19) + "</g>", s, flags=re.S)
            assert n == 1, f"badge-{r} not found in {p.name}"
        p.write_text(s, encoding="utf-8")
    readme = ROOT / "README.md"
    s = readme.read_text(encoding="utf-8")
    for r, data in rows.items():
        md = notes_md(r, data[0], data[1], notes(r))
        s, n = re.subn(rf"(<!--notes-{r}-->).*?(<!--/notes-{r}-->)", lambda m: "\n".join([m[1], md, m[2]]), s, flags=re.S)
        assert n == 1, f"notes-{r} not found in README.md"
    s, n = re.subn(r"(<!--now-->).*?(<!--/now-->)", lambda m: "\n".join([m[1], now_md(), m[2]]), s, flags=re.S)
    assert n == 1, "now not found in README.md"
    readme.write_text(s, encoding="utf-8")

# ----- full build
FONTS = Path("C:/Dev/Personal Website v3/node_modules/@fontsource-variable")
DEV = Path("C:/Dev")
SHOJI_PKG = DEV / "Shoji/Shoji App Dev/Shoji Main/package.json"
SHOJI_IMG = DEV / "Shoji/Shoji Website Main/build/img"
RECTO_IMG = DEV / "Recto/docs/screenshots"
GENKAN_IMG = DEV / "Genkan/store/screens"
CODE = (.24, .04, .73, .53)  # Recto: just the code, wide enough that the long lines end inside the picture
SHOTS = {  # (screenshot, crop box as fractions or None, fit) per app and theme: the same screen in both where the app has both
    "Shoji": {m: (SHOJI_IMG / f"{m}-timer.png", None, "contain") for m in THEMES},  # the Focus ring, whole, as the hero
    "Recto": {m: (RECTO_IMG / f"editor-{m}.png", CODE, "cover") for m in THEMES},
    "Genkan": {"dark": (GENKAN_IMG / "3-planet.png", None, "cover"),
               "light": (GENKAN_IMG / "4-sunrise.png", None, "cover")},  # Genkan is dark-only; the warm sunrise sits better on paper
}
SW, SH = 440, 275  # stamp size in the wide graph (8:5)

KEEP = list(range(0x20, 0x7F)) + [0xB0, 0xB7, 0x2013, 0x2014, 0x2019, 0x2026]  # the characters the pictures use

@functools.lru_cache(None)
def font_b64(f):
    """The font cut down to KEEP (the whole file is ~5x the size and the SVG pays for it on every page load)."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    font = TTFont(FONTS / f)
    sub = subset.Subsetter(); sub.populate(unicodes=KEEP); sub.subset(font)
    font.flavor, buf = "woff2", io.BytesIO()
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode()

@functools.lru_cache(None)
def stamp_jpg(shot):
    from PIL import Image
    p, box, fit = shot
    W, H = round(SW * 1.5), round(SH * 1.5)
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
    buf = io.BytesIO(); canvas.save(buf, "JPEG", quality=74, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()

ICONS = {"Shoji": '<path d="M1 1H15V15H1ZM8 1V15M1 8H15"/>',  # a shoji screen: a lattice
         "Recto": '<path d="M1 3H15M1 8H10M1 13H13"/>',  # lines of text
         "Genkan": '<path d="M2 15V7A6 6 0 0 1 14 7V15M1 15H15"/>'}  # a doorway
FEET = {"Shoji": "paid · Windows, Mac, iPhone, Android", "Recto": "free · open source · Windows", "Genkan": "Chrome, and browsers built on it"}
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
        return (f'<path d="{d}" fill="none" stroke="{c["muted"]}" stroke-width="3"/>'
                f'<path d="{d}" class="flow" fill="none" stroke="{c["ink"]}" stroke-width="3.6" stroke-linecap="round"/>')
    def pipe(x1, y1, x2, y2, label=None):
        m = (y1 + y2) / 2
        s = wire(f"M{x1} {y1} C{x1} {m} {x2} {m} {x2} {y2}") + f'<path d="M{x2 - 8} {y2 - 15}H{x2 + 8}L{x2} {y2}Z" fill="{c["muted"]}"/>'  # arrowhead, the way Nuke draws an input
        if not label:
            return s
        left = x1 > x2  # pipe arrives from the right, so keep the letter off it
        return s + t(x2 - 13 if left else x2 + 13, y2 - 10, label, 17, c["muted"], "m", ' text-anchor="end"' if left else "")
    def stamp(x, y, w, name, sub, iw, ih, fs, k):  # write node with a postage stamp, the way Nuke shows a thumbnail
        info, ch = by_app[name], ih + 156
        bw, bh = round(100 * k), round(28 * k)
        x0 = x + w - 20 - bw  # the open button's left edge; the version badge sits to its left
        cy = y + 12 + bh / 2
        icon = (f'<g transform="translate({x + 20} {y + 15 * k:.1f}) scale({1.1 * k:.2f})" fill="none" stroke="{c["muted"]}" stroke-width="1.6" stroke-linejoin="round">'
                f'{ICONS[name]}</g>')
        button = (f'<rect x="{x0}" y="{y + 12}" width="{bw}" height="{bh}" rx="6" fill="none" stroke="{c["muted"]}" stroke-width="1.3"/>'
                  + t(x0 + 13 * k, y + 32, "OPEN", fs[0] - 4, c["ink"], "m", ' style="letter-spacing:.16em"')
                  + f'<path d="M{x0 + bw - 25 * k} {cy + 5 * k}L{x0 + bw - 15 * k} {cy - 5 * k}M{x0 + bw - 24 * k} {cy - 6 * k}H{x0 + bw - 14 * k}V{cy + 4 * k}" '
                    f'fill="none" stroke="{c["ink"]}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>')
        shot = (f'<clipPath id="c{name}"><rect x="{x+20}" y="{y+96}" width="{iw}" height="{ih}" rx="4"/></clipPath>'
                f'<image x="{x+20}" y="{y+96}" width="{iw}" height="{ih}" clip-path="url(#c{name})" href="data:image/jpeg;base64,{stamp_jpg(SHOTS[name][mode])}"/>'
                + (f'<rect x="{x+20}" y="{y+96}" width="{iw}" height="{ih}" rx="4" fill="{c["ground"]}" opacity=".14"/>' if mode == "dark" else "")  # take the edge off a bright shot
                + f'<rect x="{x+20}" y="{y+96}" width="{iw}" height="{ih}" rx="4" fill="none" stroke="{c["border"]}" stroke-width="2"/>')
        return (card(x, y, w, ch) + icon + t(x + 20 + 26 * k, y + 32, "write", fs[0], c["muted"], "m") + button
                + f'<g id="badge-{name}" transform="translate({x0 - 14} {y + 32})">{badge(c, info[1], info[2], fs[0])}</g><!--/badge-->'
                + t(x + 20, y + 72, name, fs[1], c["ink"], extra=' font-weight="500"')
                + t(x + w - 20, y + 72, sub, fs[2], c["muted"], extra=' text-anchor="end"')
                + shot + t(x + 20, y + ch - 24, FEET[name], fs[2] - 3, c["muted"], "m"))
    def merge(x, y, w, fs):
        return (card(x, y, w, 104, stroke="gold", sw=2.5) + t(x + 22, y + 32, "merge", 19, c["gold"], "m")
                + t(x + 22, y + 70, "Dan Bierre", fs, c["ink"], extra=' font-weight="600"')
                + t(x + 22, y + 94, "self-taught dev", 20, c["muted"]))
    names = [w[0].lower() for w in WRITES]
    by_app = {r[0]: r for r in rows}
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
            cards.append(p + pop(.75 + i * .12, stamp(x, wy, 480, name, sub, SW, SH, (19, 34, 21), 1)))
        vy = wy + SH + 156 + 60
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
    ys = [y0 + i * (ih + 156 + gap) for i in range(3)]
    # one trunk down the left edge, a branch into each write
    trunk = wire(f"M{mx + 180} {my + 104} C{mx + 180} {y0} 28 {my + 104} 28 {y0} L28 {ys[-1] + 52}")
    top.append(trunk)
    cards = [trunk + wire(f"M28 {y + 52} L64 {y + 52}") + f'<path d="M49 {y + 44}V{y + 60}L64 {y + 52}Z" fill="{c["muted"]}"/>'
             + pop(.75 + i * .12, stamp(64, y, 630, name, sub, iw, ih, (22, 38, 26), 1.15)) for i, (y, (name, sub)) in enumerate(zip(ys, WRITES))]
    vy = ys[-1] + ih + 156 + 40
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
    fonts = "".join(f'@font-face{{font-family:{k.upper()};font-weight:100 900;src:url(data:font/woff2;base64,{font_b64(f)}) format("woff2")}}\n'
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
.ph{{animation:ph 1.1s cubic-bezier(.2,.8,.2,1) both}}
@keyframes ph{{from{{transform:translateX(var(--d))}}}}
.live{{animation:live 2.4s ease-in-out infinite}}
@keyframes live{{50%{{opacity:.3}}}}
@keyframes halo{{50%{{opacity:.22}}}}
@media (prefers-reduced-motion:reduce){{.flow{{display:none}} .blink,.pop,.ln,.bar,.halo,.ph,.live{{animation:none}}}}
</style></defs>
<rect x="{ground[0]}" y="{ground[1]}" width="{ground[2]}" height="{ground[3]}"{ground[4]} fill="{c["ground"]}"/>
{body}
</svg>'''

ALT = "Dan's path as a compositing node graph: 3D compositing, Japanese and Auckland merge into Dan, who outputs Shoji, Recto and Genkan."
APP_ALT = {"shoji": "Shoji, a planner for working from home. Opens getshoji.app.", "recto": "Recto, a text editor for Windows. Opens its GitHub page.",
           "genkan": "Genkan, a new tab page for Chrome. Opens its GitHub page."}
PHONE_ALT = {n: f"Open {n.title()} (phone layout)" for n in APP_ALT}
VIEW_ALT = "Viewer: each app's version, how many days a week I've worked on it lately, and its last few changes."
BLANK = "assets/blank.svg"  # a hair-thin nothing (about 0.01px tall at page width), shown in place of the slices meant for the other screen size

def pic(part, width, alt, show, href=None):
    """One slice as a floated image (floats butt up against each other with no gaps).
    GitHub pads every align=left image by 20px, so the three cards in a row can't be floats (the third wraps); they sit inline instead, tops aligned, widths just under 100%.
    show: 'both' = a wide file and a phone file, 'wide' = hidden on phones, 'phone' = hidden on wide screens."""
    f = lambda phone, mode: f"assets/{'phone-' if phone else ''}{mode}-{part}.svg"
    dark = "(prefers-color-scheme: dark)"
    if show == "both":
        src = [(f"{dark} and (max-width: 600px)", f(1, "dark")), ("(max-width: 600px)", f(1, "light")), (dark, f(0, "dark"))]
        img = f(0, "light")
    elif show == "wide":  # on phones the row shows a ground-coloured spacer (carrying the trunk wire) so the inline line's 24px strut doesn't open a gap
        g = lambda mode: f"assets/gap-{mode}-{part}.svg"
        src, img = [(f"{dark} and (max-width: 600px)", g("dark")), ("(max-width: 600px)", g("light")), (dark, f(0, "dark"))], f(0, "light")
    else:
        src, img = [("(min-width: 601px)", BLANK), (dark, f(1, "dark"))], f(1, "light")
    p = "<picture>" + "".join(f'<source media="{m}" srcset="{s}">' for m, s in src) + f'<img align="{'top' if show == 'wide' else 'left'}" src="{img}" width="{width}" alt="{alt}"></picture>'
    return f'<a href="{href}">{p}</a>' if href else p

SHOTS_DIR = ASSETS / "shots"
EXTRA = {  # fold-out screenshots per app: (name, {theme: source} or one source, width on the page)
    "Shoji": [("today", {m: SHOJI_IMG / f"{m}-today.png" for m in THEMES}, "30%"), ("insights", {m: SHOJI_IMG / f"{m}-insights.png" for m in THEMES}, "30%")],
    "Recto": [("palette", RECTO_IMG / "palette.png", "48%"), ("split", RECTO_IMG / "split-view.png", "48%")],
    "Genkan": [("milky-way", GENKAN_IMG / "1-milky-way.png", "48%"), ("sun-rays", GENKAN_IMG / "2-sun-rays.png", "48%")],
}
DESC = {
    "Shoji": "A planner for working from home, and a fair bit more. Your day in blocks, a focus timer, time tracking, invoices, a money planner, habit trackers, reminders and a journal, all in one spot. Runs on Windows, Mac, iPhone and Android. [Have a look at getshoji.app](https://getshoji.app).",
    "Recto": "A small, quiet text editor for Windows. Free and open source, so [grab it](https://github.com/DanBierre/Recto/releases/latest) if you're keen. [The code's here](https://github.com/DanBierre/Recto).",
    "Genkan": "A calm new tab page for Chrome, and browsers built on it. [The code's here](https://github.com/DanBierre/Genkan).",
}
TAGLINE = {"Shoji": "your day, a focus timer, money, a journal", "Recto": "a small, quiet text editor", "Genkan": "a calm new tab page"}

def thumb(src, dst):
    from PIL import Image
    im = Image.open(src).convert("RGB")
    im = im.resize((420, round(im.height * 420 / im.width)), Image.LANCZOS)
    im.save(dst, "JPEG", quality=70, optimize=True)

def thumbs():
    """Cut the fold-out screenshots into assets/shots/ and return the img markup per app."""
    SHOTS_DIR.mkdir(exist_ok=True)
    out = {}
    for app, items in EXTRA.items():
        html = []
        for name, src, width in items:
            key = f"{app.lower()}-{name}"
            if isinstance(src, dict):
                for m, f in src.items(): thumb(f, SHOTS_DIR / f"{key}-{m}.jpg")
                html.append(f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/shots/{key}-dark.jpg"><img src="assets/shots/{key}-light.jpg" width="{width}" alt="{app}: {name}"></picture>')
            else:
                thumb(src, SHOTS_DIR / f"{key}.jpg")
                html.append(f'<img src="assets/shots/{key}.jpg" width="{width}" alt="{app}: {name.replace("-", " ")}">')
        out[app] = " ".join(html)
    return out

def readme(blocks, shots, now):
    """The page. blocks: the release notes per app, as markdown (the Action swaps Recto and Genkan between their markers)."""
    urls = {"shoji": "https://getshoji.app", "recto": "https://github.com/DanBierre/Recto", "genkan": "https://github.com/DanBierre/Genkan"}
    parts = [pic("top", "100%", ALT, "both", "https://danbierre.dev")]
    parts += [pic(n, w, APP_ALT[n], "wide", urls[n]) for n, w in zip(urls, ("33.7%", "32.5%", "33.7%"))]
    parts += [pic(n, "100%", PHONE_ALT[n], "phone", urls[n]) for n in urls]
    parts += [pic("view", "100%", VIEW_ALT, "both"), '<br clear="all">']
    folds = "".join(f"""<details>
<summary><b>{a}</b> · {TAGLINE[a]}. Unfold for screenshots and what's new.</summary>

{shots[a]}

{DESC[a]}

<!--notes-{a}-->
{md}
<!--/notes-{a}-->

</details>

""" for a, md in blocks.items())
    return f"""{"".join(parts)}

<!--now-->
{now}
<!--/now-->

{folds}Hey, I'm Dan. I spent years in Nuke compositing 3D renders, and old habits die hard, so even my profile ended up as a node graph. Things go in at the top and come out the bottom. Click an app in the picture to open it, or unfold one above to see what it does.

I'm from Auckland, NZ. I like making small tools that take a bit of hassle out of everyday life, the kind of thing I reckon most people could use. Japanese has been a big part of my life for years, and I lived there for a while too, so a few Japanese names crept into my apps.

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
    xs = [0, 242.64, 476.64, 720]  # the three desktop-row images cut the 720-wide phone graph at the same ratios as their widths
    for mode, c in THEMES.items():
        for i, n in enumerate(("shoji", "recto", "genkan")):
            wire = f'<path d="M28 0V70" stroke="{c["muted"]}" stroke-width="3"/><path d="M28 0V70" class="flow" stroke="{c["ink"]}" stroke-width="3.6" stroke-linecap="round"/>' if i == 0 else ""
            (ASSETS / f"gap-{mode}-{n}.svg").write_text(svg(c, (xs[i], 0, xs[i + 1] - xs[i], 70), "mid", wire), encoding="utf-8")
    (ASSETS / "blank.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100000 1" width="100000" height="1"/>', encoding="utf-8")
    blocks = {"Shoji": notes_md("Shoji", ver, "latest changes", shoji_notes())}
    blocks.update({r: notes_md(r, d[0], d[1], notes(r)) for r, d in data.items()})
    (ROOT / "README.md").write_text(readme(blocks, thumbs(), now_md()), encoding="utf-8")

if __name__ == "__main__":
    refresh_now() if "--now" in sys.argv else build()
