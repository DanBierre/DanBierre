"""Builds the profile README: a compositing node graph (assets/graph-{dark,light}.svg) + README.md.

python tools/build.py        full build, on Dan's PC (needs the fonts, the app screenshots and Pillow)
python tools/build.py --now  only refreshes the "viewer" row of latest commits (stdlib only, run daily by the Action)
"""
import base64, io, json, os, re, sys, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from xml.sax.saxutils import escape as esc

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DARK = dict(ground="#12100e", ink="#ece4d4", muted="#a39b8c", surface="#1c1916", border="#2e2a25", gold="#c9a24f")
LIGHT = dict(ground="#d9d2c4", ink="#161310", muted="#4a4339", surface="#ebe5d8", border="#b8ae9d", gold="#6b4c0f")
THEMES = (("dark", DARK), ("light", LIGHT))
PUBLIC = ("Recto", "Genkan")  # Shoji is private, so the Action can't read its commits
NZ = timezone(timedelta(hours=13))  # ponytail: fixed NZDT, shows an hour out in winter (NZST)

# ----- viewer: latest commits (the only part the daily Action touches)
def commits():
    out = []
    for r in PUBLIC:
        req = urllib.request.Request(f"https://api.github.com/repos/DanBierre/{r}/commits?per_page=5",
                                     headers={"Accept": "application/vnd.github+json"})
        if os.environ.get("GITHUB_TOKEN"):
            req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
        for x in json.load(urllib.request.urlopen(req, timeout=30)):
            d = datetime.fromisoformat(x["commit"]["author"]["date"].replace("Z", "+00:00")).astimezone(NZ)
            out.append((d, r, x["commit"]["message"].split("\n")[0]))
    return sorted(out, reverse=True)[:3]

def cut(s, n): return s if len(s) <= n else s[: n - 1].rstrip() + "…"

VY = 900
def viewer(c, rows):
    b = [f'<g id="viewer"><rect x="40" y="{VY}" width="1520" height="180" rx="6" fill="{c["surface"]}" stroke="{c["border"]}" stroke-width="1.5"/>'
         f'<text x="62" y="{VY+34}" class="m" font-size="19" fill="{c["muted"]}">viewer · latest commits, updated daily</text>']
    for i, (d, r, msg) in enumerate(rows):
        y = VY + 80 + i * 38
        b.append(f'<text x="62" y="{y}" class="m" font-size="22" fill="{c["muted"]}">{d:%d %b %H:%M}</text>'
                 f'<text x="300" y="{y}" class="m" font-size="22" fill="{c["gold"]}">{r}</text>'
                 f'<text x="470" y="{y}" class="m" font-size="22" fill="{c["ink"]}">{esc(cut(msg, 62))}</text>')
    return "".join(b) + "</g>"

def refresh_now():
    rows = commits()
    for mode, c in THEMES:
        p = ASSETS / f"graph-{mode}.svg"
        s, n = re.subn(r'<g id="viewer">.*?</g>', lambda _: viewer(c, rows), p.read_text(encoding="utf-8"), flags=re.S)
        assert n == 1, f"viewer group not found in {p.name}"
        p.write_text(s, encoding="utf-8")

# ----- full build
FONTS = Path("C:/Dev/Personal Website v3/node_modules/@fontsource-variable")
DEV = Path("C:/Dev")
SHOJI_IMG = DEV / "Shoji/Shoji Website Main/build/img"
SHOTS = {  # the best-looking screen of each app, per theme
    "Shoji": {m: [SHOJI_IMG / f"{m}-today.png", SHOJI_IMG / f"{m}-timer.png"] for m in ("dark", "light")},
    "Recto": {"dark": [(DEV / "Recto/docs/screenshots/editor-dark.png", (.12, 0, .74, .62))],  # zoom on the code
              "light": [(DEV / "Recto/docs/screenshots/markdown-preview.png", (.15, 0, .95, .8))]},
    "Genkan": {m: [DEV / "Genkan/store/screens/3-planet.png"] for m in ("dark", "light")},
}
SW, SH = 440, 275  # stamp size in the graph (8:5)

def b64(p): return base64.b64encode(Path(p).read_bytes()).decode()

def stamp_jpg(paths, c):
    """One wide screenshot fills the stamp. Shoji's are tall phone-style screens, so two sit side by side."""
    from PIL import Image
    W, H = SW * 2, SH * 2
    canvas = Image.new("RGB", (W, H), c["ground"])
    gap = 12
    pw = (W - gap * (len(paths) - 1)) // len(paths)
    for i, p in enumerate(paths):
        p, box = p if isinstance(p, tuple) else (p, None)  # box: optional crop, as fractions (x0, y0, x1, y1)
        im = Image.open(p).convert("RGB")
        if box: im = im.crop(tuple(round(v * (im.width, im.height)[k % 2]) for k, v in enumerate(box)))
        s = max(pw / im.width, H / im.height)  # cover, keep the top (that's where the good stuff is)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        left = (im.width - pw) // 2
        canvas.paste(im.crop((left, 0, left + pw, H)), (i * (pw + gap), 0))
    buf = io.BytesIO(); canvas.save(buf, "JPEG", quality=80, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()

def graph(c, mode, rows):
    W, H = 1600, 1100
    def node(x, y, w, kind, name, sub, accent=False):
        stroke = c["gold"] if accent else c["border"]
        return (f'<rect x="{x}" y="{y}" width="{w}" height="104" rx="6" fill="{c["surface"]}" stroke="{stroke}" stroke-width="{2 if accent else 1.5}"/>'
                f'<text x="{x+22}" y="{y+32}" class="m" font-size="19" fill="{c["gold"] if accent else c["muted"]}">{kind}</text>'
                f'<text x="{x+22}" y="{y+66}" class="h" font-size="32" font-weight="500" fill="{c["ink"]}">{esc(name)}</text>'
                f'<text x="{x+22}" y="{y+92}" class="h" font-size="21" fill="{c["muted"]}">{esc(sub)}</text>')
    def pipe(x1, y1, x2, y2):  # flows top to bottom, like a Nuke tree
        m = (y1 + y2) / 2
        return (f'<path d="M{x1} {y1} C{x1} {m} {x2} {m} {x2} {y2}" fill="none" stroke="{c["muted"]}" stroke-width="1.6" opacity=".7"/>'
                f'<circle cx="{x2}" cy="{y2}" r="5" fill="{c["muted"]}"/>')
    def stamp(x, y, w, name, sub):  # write node with a postage stamp, the way Nuke shows a thumbnail
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{SH + 130}" rx="6" fill="{c["surface"]}" stroke="{c["border"]}" stroke-width="1.5"/>'
                f'<text x="{x+22}" y="{y+32}" class="m" font-size="19" fill="{c["muted"]}">write</text>'
                f'<text x="{x+22}" y="{y+70}" class="h" font-size="34" font-weight="500" fill="{c["ink"]}">{esc(name)}</text>'
                f'<text x="{x+w-22}" y="{y+70}" text-anchor="end" class="h" font-size="21" fill="{c["muted"]}">{esc(sub)}</text>'
                f'<clipPath id="c{x}"><rect x="{x+20}" y="{y+100}" width="{SW}" height="{SH}" rx="4"/></clipPath>'
                f'<image x="{x+20}" y="{y+100}" width="{SW}" height="{SH}" clip-path="url(#c{x})" '
                f'href="data:image/jpeg;base64,{stamp_jpg(SHOTS[name][mode], c)}"/>')
    reads = [("read", "3D compositing", "renders, mattes, roto"), ("read", "Japanese", "studying for N2"), ("read", "Auckland, NZ", "36°51'S 174°46'E")]
    writes = [("Shoji", "planner · v0.50.1"), ("Recto", "text editor · v0.1.4"), ("Genkan", "new tab page · v1.0.1")]
    rx, wx, mx, my, wy = [80, 620, 1160], [40, 560, 1080], 620, 210, 400
    b = [f'<pattern id="dots" width="32" height="32" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.6" fill="{c["border"]}"/></pattern>',
         f'<rect width="{W}" height="{H}" fill="url(#dots)"/>']
    b += [pipe(x + 180, 144, mx + 180, my) for x in rx]
    b += [pipe(mx + 180, my + 104, x + 240, wy) for x in wx]
    b += [node(x, 40, 360, *r) for x, r in zip(rx, reads)]
    b.append(node(mx, my, 360, "merge", "Dan Bierre", "self-taught dev, Auckland", accent=True))
    b += [stamp(x, wy, 480, *w) for x, w in zip(wx, writes)]
    b.append(viewer(c, rows))
    return W, H, "".join(b)

def svg(body, w, h):
    hanken = b64(FONTS / "hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2")
    geist = b64(FONTS / "geist-mono/files/geist-mono-latin-wght-normal.woff2")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs><style>
@font-face{{font-family:H;font-weight:100 900;src:url(data:font/woff2;base64,{hanken}) format("woff2")}}
@font-face{{font-family:M;font-weight:100 900;src:url(data:font/woff2;base64,{geist}) format("woff2")}}
.h{{font-family:H,sans-serif}} .m{{font-family:M,monospace;letter-spacing:.04em}}
</style></defs>
{body}
</svg>'''

README = """<picture><source media="(prefers-color-scheme: dark)" srcset="assets/graph-dark.svg"><img src="assets/graph-light.svg" alt="Dan's path as a compositing node graph: 3D compositing, Japanese and Auckland merge into Dan, who outputs Shoji, Recto and Genkan, each with a screenshot. Below, the latest commits." width="100%"></picture>

Hey, I'm Dan. I used to composite 3D renders for a living, now I write code. Everything here is something I use every day, so if it's annoying, I find out first. I'm in Auckland, learning Japanese on the side, which is why half the apps have Japanese names.

- [**Shoji**](https://getshoji.app). A planner for working from home. Blocks, focus mode, invoices, a journal. Windows, Mac, iPhone and Android.
- [**Recto**](https://github.com/DanBierre/Recto). A small, quiet text editor for Windows. Free and open source, [grab it here](https://github.com/DanBierre/Recto/releases/latest).
- [**Genkan**](https://github.com/DanBierre/Genkan). A calm new tab page for Chrome-based browsers.

Shoji's code is private since it's a paid app, but I'm keen to walk you through it. Flick me a message through [danbierre.dev](https://danbierre.dev).
"""

def build():
    rows = commits()
    for mode, c in THEMES:
        w, h, body = graph(c, mode, rows)
        (ASSETS / f"graph-{mode}.svg").write_text(svg(body, w, h), encoding="utf-8")
    (ROOT / "README.md").write_text(README, encoding="utf-8")

if __name__ == "__main__":
    refresh_now() if "--now" in sys.argv else build()
