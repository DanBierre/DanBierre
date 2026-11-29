"""Builds the README banner SVGs, project card images and a local preview.
Run: python tools/build.py   (from the repo root)
Fonts and photos come from the portfolio site and app repos in C:/Dev.
"""
import base64, io, math, re, subprocess, json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEV = Path("C:/Dev")
SITE = DEV / "Personal Website v3"
ASSETS = ROOT / "assets"
PREVIEW = ROOT / "preview"
ASSETS.mkdir(exist_ok=True)
PREVIEW.mkdir(exist_ok=True)

FONTS = SITE / "node_modules/@fontsource-variable"
def b64(p): return base64.b64encode(Path(p).read_bytes()).decode()
HANKEN = b64(FONTS / "hanken-grotesk/files/hanken-grotesk-latin-wght-normal.woff2")
GEIST = b64(FONTS / "geist-mono/files/geist-mono-latin-wght-normal.woff2")

# Tokens from the portfolio's DESIGN.md
DARK = dict(ground="#12100e", ink="#ece4d4", muted="#a39b8c", surface="#1c1916", border="#2e2a25", gold="#c9a24f")
LIGHT = dict(ground="#d9d2c4", ink="#161310", muted="#4a4339", surface="#ebe5d8", border="#b8ae9d", gold="#6b4c0f")
W, H = 1600, 400

def svg(body, extra_style="", w=W, h=H, hanken=True):
    hfont = f'@font-face{{font-family:H;font-weight:100 900;src:url(data:font/woff2;base64,{HANKEN}) format("woff2")}}' if hanken else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs><style>
{hfont}
@font-face{{font-family:M;font-weight:100 900;src:url(data:font/woff2;base64,{GEIST}) format("woff2")}}
.h{{font-family:H,sans-serif}} .m{{font-family:M,monospace;letter-spacing:.08em}}
{extra_style}
</style>
<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 .5  0 0 0 0 .5  0 0 0 0 .5  0 0 0 .07 0"/></filter>
</defs>
{body}
</svg>'''

def jpeg_b64(path, size, quality=78):
    im = Image.open(path).convert("RGB")
    tw, th = size  # cover crop
    s = max(tw / im.width, th / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - tw) // 2, (im.height - th) // 2
    buf = io.BytesIO()
    im.crop((l, t, l + tw, t + th)).save(buf, "JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode()

# --- Option A: one frame of 16mm film. Same image works on light and dark pages.
def frame():
    c = DARK
    photo = jpeg_b64(SITE / "public/media/japan/aklnight.jpg", (1552, 304))
    holes = "".join(f'<rect x="{x}" y="14" width="26" height="20" rx="3" fill="#000"/>' for x in range(40, W - 20, 96))
    edge = "SOFT LIGHT SOFTWARE".ljust(26) + "AUCKLAND NZ".ljust(22) + "36°51'S 174°46'E".ljust(26) + "FRAME 01"
    body = f'''<mask id="cut"><rect width="{W}" height="{H}" rx="6" fill="#fff"/>{holes}</mask>
<g mask="url(#cut)">
<rect width="{W}" height="{H}" fill="{c['ground']}"/>
<image x="24" y="48" width="1552" height="304" xlink:href="data:image/jpeg;base64,{photo}"/>
<linearGradient id="fade" x1="0" x2="1"><stop offset="0" stop-color="#000" stop-opacity=".62"/><stop offset=".55" stop-color="#000" stop-opacity="0"/></linearGradient>
<rect x="24" y="48" width="1552" height="304" fill="url(#fade)"/>
<rect width="{W}" height="{H}" filter="url(#grain)"/>
<text class="h" x="72" y="270" font-size="150" font-weight="430" letter-spacing="-7" fill="{c['ink']}">Dan Bierre</text>
<text class="h" x="76" y="320" font-size="32" font-weight="400" fill="{c['ink']}" opacity=".82">Small, calm apps from Auckland.</text>
<text class="m" x="40" y="382" font-size="19" fill="{c['gold']}" xml:space="preserve">{edge}</text>
</g>'''
    return svg(body)

# --- Option B: a title card. Big tight name, tiny meta in the corners, one gold cue dot.
def title(c):
    body = f'''<rect width="{W}" height="{H}" rx="6" fill="{c['ground']}"/>
<rect width="{W}" height="{H}" rx="6" filter="url(#grain)"/>
<text class="m" x="56" y="68" font-size="21" fill="{c['muted']}">SOFT LIGHT SOFTWARE</text>
<text class="m" x="1544" y="68" font-size="21" fill="{c['muted']}" text-anchor="end">AUCKLAND, NZ</text>
<circle cx="1544" cy="120" r="10" fill="{c['gold']}"/>
<text class="h" x="48" y="290" font-size="210" font-weight="430" letter-spacing="-10" fill="{c['ink']}">Dan Bierre</text>
<text class="h" x="58" y="352" font-size="34" fill="{c['muted']}">Small, calm apps. Fewer features, done properly.</text>
<text class="m" x="1544" y="352" font-size="21" fill="{c['muted']}" text-anchor="end">SHOJI / RECTO / MIMITORI / GENKAN</text>'''
    return svg(body)

# --- Option C: an edit timeline. The apps are clips on a track, a gold playhead marks now.
def timeline(c):
    x0, x1 = 400, 1560
    ticks = "".join(
        f'<line x1="{x}" y1="{92 if (x - x0) % 200 else 80}" x2="{x}" y2="100" stroke="{c["muted"]}" stroke-width="1"/>'
        for x in range(x0, x1 + 1, 40))
    labels = "".join(
        f'<text class="m" x="{x + 6}" y="84" font-size="16" fill="{c["muted"]}">00:{(x - x0) // 200:02d}:00:00</text>'
        for x in range(x0, x1 - 100, 200))
    clips = [("Shoji", 400, 920), ("Recto", 928, 1150), ("Mimitori", 1158, 1404), ("Genkan", 1412, 1560)]
    v1 = "".join(
        f'<rect x="{a}" y="150" width="{b - a}" height="84" rx="2" fill="{c["surface"]}" stroke="{c["border"]}"/>'
        f'<text class="h" x="{a + 16}" y="184" font-size="30" font-weight="480" fill="{c["ink"]}">{n}</text>'
        for n, a, b in clips)
    wave = "".join(
        f'<rect x="{x}" y="{298 - h}" width="3" height="{2 * h}" fill="{c["muted"]}" opacity=".55"/>'
        for x in range(x0 + 4, x1 - 4, 6)
        for h in [round(4 + 22 * abs(math.sin(x * .013) * math.sin(x * .051 + 1)))])
    ph = 1540
    body = f'''<rect width="{W}" height="{H}" rx="6" fill="{c['ground']}"/>
<rect width="{W}" height="{H}" rx="6" filter="url(#grain)"/>
<text class="h" x="48" y="200" font-size="62" font-weight="440" letter-spacing="-2.5" fill="{c['ink']}">Dan Bierre</text>
<text class="m" x="50" y="244" font-size="19" fill="{c['muted']}">SOFT LIGHT SOFTWARE</text>
<text class="m" x="50" y="272" font-size="19" fill="{c['muted']}">AUCKLAND, NZ</text>
<line x1="{x0}" y1="100" x2="{x1}" y2="100" stroke="{c['border']}"/>
{ticks}{labels}
<text class="m" x="360" y="198" font-size="18" fill="{c['muted']}">V1</text>
<text class="m" x="360" y="304" font-size="18" fill="{c['muted']}">A1</text>
{v1}{wave}
<line x1="{x0}" y1="342" x2="{x1}" y2="342" stroke="{c['border']}"/>
<path d="M{ph - 9} 100 h18 l-9 12 z" fill="{c['gold']}"/>
<line x1="{ph}" y1="100" x2="{ph}" y2="342" stroke="{c['gold']}" stroke-width="2"/>'''
    return svg(body)

(ASSETS / "banner-frame.svg").write_text(frame(), encoding="utf-8")
for name, c in (("dark", DARK), ("light", LIGHT)):
    (ASSETS / f"banner-title-{name}.svg").write_text(title(c), encoding="utf-8")
    (ASSETS / f"banner-timeline-{name}.svg").write_text(timeline(c), encoding="utf-8")

# --- Section headings (banner's sans + a small gold frame number) and the tools as end credits.
HEADINGS = {"Things I've made": "02", "What I build with": "03"}
CREDITS = [("Languages", "JavaScript, TypeScript"), ("Front end", "React, Astro, Vite, Tailwind CSS"),
           ("Desktop", "Electron"), ("Mobile", "React Native, Expo, Capacitor"),
           ("Back end", "Cloudflare Workers and D1"), ("Learning", "Python, SQL, TypeScript done properly")]
def slug(t): return re.sub(r"[^a-z]+", "-", t.lower()).strip("-")

def heading(text, n, c):
    body = f'''<text class="m" x="0" y="52" font-size="24" fill="{c['gold']}">{n}</text>
<text class="h" x="64" y="56" font-size="46" font-weight="500" letter-spacing="-.5" fill="{c['ink']}">{text.replace("'", "&#8217;")}</text>'''
    return svg(body, w=1600, h=76)

def credits(c):
    rows = "".join(f'''<text class="m" x="780" y="{50 + i * 66}" font-size="24" text-anchor="end" fill="{c['gold'] if role == "Learning" else c['muted']}">{role.upper()}</text>
<text class="h" x="820" y="{52 + i * 66}" font-size="38" fill="{c['ink']}">{names}</text>
''' for i, (role, names) in enumerate(CREDITS))
    return svg(rows, w=1600, h=40 + len(CREDITS) * 66)

for name, c in (("dark", DARK), ("light", LIGHT)):
    for text, n in HEADINGS.items():
        (ASSETS / f"h-{slug(text)}-{name}.svg").write_text(heading(text, n, c), encoding="utf-8")
    (ASSETS / f"credits-{name}.svg").write_text(credits(c), encoding="utf-8")

def themed(base, alt):  # one line, so the README regexes can find it again
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{base}-dark.svg">'
            f'<img src="assets/{base}-light.svg" alt="{alt}" width="100%"></picture>')

# --- Project cards: one 16:10 screenshot each, padded with the app's own background colour.
def card(src, out, box=None, pad=False):
    im = Image.open(src).convert("RGB")
    if box: im = im.crop(box)
    tw, th = 800, 500
    if pad and im.width / im.height < tw / th:  # tall: fit height, stretch the edge pixels out to the sides
        im = im.resize((round(im.width * th / im.height), th), Image.LANCZOS)
        side = (tw - im.width) // 2
        bg = Image.new("RGB", (tw, th))
        bg.paste(im.crop((1, 0, 2, th)).resize((side, th)), (0, 0))
        bg.paste(im.crop((im.width - 2, 0, im.width - 1, th)).resize((tw - side - im.width, th)), (side + im.width, 0))
        bg.paste(im, (side, 0))
        im = bg
    elif im.width / im.height < tw / th:  # tall: fit width, crop from the top
        im = im.resize((tw, round(im.height * tw / im.width)), Image.LANCZOS).crop((0, 0, tw, th))
    else:  # wide: fit width, pad top and bottom with the corner colour
        im = im.resize((tw, round(im.height * tw / im.width)), Image.LANCZOS)
        if im.height > th:
            t = (im.height - th) // 2
            im = im.crop((0, t, tw, t + th))
        else:
            bg = Image.new("RGB", (tw, th), im.getpixel((2, im.height - 2)))
            bg.paste(im, (0, (th - im.height) // 2))
            im = bg
    im.save(ASSETS / out, "JPEG", quality=84)

card(DEV / "Shoji/Shoji Website/build/img/looks/dark-enso-plain-off.jpg", "shoji.jpg", box=(0, 20, 845, 830), pad=True)
card(DEV / "Recto/docs/screenshots/palette.png", "recto.jpg", box=(0, 0, 960, 600))
card(DEV / "Mimitori/Mimitori App/docs/screenshot.jpg", "mimitori.jpg")
card(DEV / "Genkan/media/hero.png", "genkan.jpg")

# --- README variants
def banner(opt):
    if opt == "frame":
        return '<img src="assets/banner-frame.svg" alt="Dan Bierre. Small, calm apps from Auckland." width="100%">'
    return (f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-{opt}-dark.svg">\n'
            f'  <img src="assets/banner-{opt}-light.svg" alt="Dan Bierre, Soft Light Software, Auckland NZ" width="100%">\n</picture>')

def cell(img, url, name, alt, text):
    return (f'<td width="50%" valign="top">\n<a href="{url}"><img src="assets/{img}" alt="{alt}" width="100%"></a>\n'
            f'<p><a href="{url}"><b>{name}</b></a><br>\n{text}</p>\n</td>')

CARDS = f'''<table>
<tr>
{cell("shoji.jpg", "https://getshoji.app", "Shoji", "Shoji's Today screen with the ensō focus ring", "A planner for working from home. Plan the day in blocks and it nudges you as each one starts. Hit focus and it closes any app or site you've set up. Turn on strict mode and there's no way out: Stop, Skip and Quit stay locked till the timer's done. Got a deadline? Chuck in the pieces and it spreads them over the days before. It also turns your hours into invoices, keeps tabs on your savings goals, and has a journal for the end of the day. Windows, Mac, iPhone and Android.")}
{cell("recto.jpg", "https://github.com/DanBierre/Recto", "Recto", "Recto's command palette open over a file", 'A small, quiet text editor for Windows, somewhere between Notepad and Sublime. It opens fast and never asks you to sign in to anything. You get a command palette for everything, Go to file, Markdown preview, CSV files as tables, split view and eight themes. Print, or export to PDF, Word or a web page. Pick one font for notes and another for code. Free and open source. <a href="https://github.com/DanBierre/Recto/releases/latest">Grab it here</a>.')}
</tr>
<tr>
{cell("mimitori.jpg", "https://github.com/DanBierre/Mimitori", "Mimitori", "Mimitori showing a Japanese sentence with a word looked up", "Read and watch real Japanese. Tap any word for its reading and meaning, then send the good ones to Anki. Runs in your browser, free and open source.")}
{cell("genkan.jpg", "https://github.com/DanBierre/Genkan", "Genkan", "Genkan's new tab page with a clock over a night sky", "A calm new tab page extension for Chrome-based browsers.")}
</tr>
</table>'''

def readme(opt):
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    # Swap the heading for the banner and the project list for the cards; the rest stays as Dan wrote it.
    text = re.sub(r"^### Hi, I'm Dan\n", banner(opt) + "\n", text)
    for t in HEADINGS:
        text = re.sub(rf"^### {t}$", lambda m: "<h3>" + themed("h-" + slug(t), t) + "</h3>", text, flags=re.M)
    text = re.sub(r"(^[^\n]*Things I've made[^\n]*\n\n)(?:(?:- [^\n]*\n)+|<table>.*?</table>\n)", lambda m: m.group(1) + CARDS + "\n", text, flags=re.S | re.M)
    text = re.sub(r"(^[^\n]*What I build with[^\n]*\n\n)[^\n]+\n", lambda m: m.group(1) + themed("credits", ". ".join(f"{r}: {n}" for r, n in CREDITS)) + "\n", text, flags=re.M)
    return text

OPTS = ["frame", "title", "timeline"]
for o in OPTS:
    (PREVIEW / f"README-{o}.md").write_text(readme(o), encoding="utf-8")

# --- Local preview that copies GitHub's README box, dark and light side by side.
CSS = """body{margin:0;display:flex;gap:24px;padding:24px;font:14px/1.5 -apple-system,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif}
.col{flex:1;padding:24px;border-radius:6px} .box{max-width:720px;margin:auto;border:1px solid var(--b);border-radius:6px;padding:24px}
.dark{background:#0d1117;color:#f0f6fc;--b:#3d444d;--a:#4493f8;--r:#151b23}
.light{background:#fff;color:#1f2328;--b:#d1d9e0;--a:#0969da;--r:#f6f8fa}
a{color:var(--a);text-decoration:none} img{max-width:100%} p{margin:0 0 16px}
table{border-collapse:collapse;display:block;width:max-content;max-width:100%;overflow:auto;margin-bottom:16px}
td{border:1px solid var(--b);padding:6px 13px} tr:nth-child(2n){background:var(--r)} td p{margin:8px 0 4px}
nav{position:fixed;top:4px;left:24px;font:12px monospace} nav a{margin-right:12px}"""

def render(md):
    r = subprocess.run(["gh", "api", "markdown", "--input", "-"], input=json.dumps({"text": md, "mode": "markdown"}),
                       capture_output=True, text=True, encoding="utf-8", check=True)
    return r.stdout.replace('src="assets/', 'src="../assets/').replace('srcset="assets/', 'srcset="../assets/')

def force(html, mode):  # pick one source so each column shows its own theme
    return re.sub(r'<picture>.*?</picture>',
                  lambda m: re.sub(r'<source[^>]*>', "", m.group(0)).replace("-light.svg", f"-{mode}.svg"),
                  html, flags=re.S)

nav = "<nav>" + "".join(f'<a href="{o}.html">{o}</a>' for o in OPTS) + "</nav>"
for o in OPTS:
    html = render((PREVIEW / f"README-{o}.md").read_text(encoding="utf-8"))
    page = (f'<!doctype html><meta charset="utf-8"><title>README: {o}</title><style>{CSS}</style>{nav}'
            f'<div class="col dark"><div class="box">{force(html, "dark")}</div></div>'
            f'<div class="col light"><div class="box">{force(html, "light")}</div></div>')
    (PREVIEW / f"{o}.html").write_text(page, encoding="utf-8")
print("built", [p.name for p in ASSETS.iterdir()])
