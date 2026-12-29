"""Builds the profile README and its pictures from public GitHub activity. Python's standard library only.

    python tools/build.py

Runs daily in .github/workflows/refresh.yml. Everything is fetched and drawn first, then written, so a failed
fetch leaves the last good page alone. On Windows, run `pip install tzdata` once.
"""
import base64, html, json, math, os, re, subprocess, sys, time, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

USER = "DanBierre"
ZONE = "Pacific/Auckland"  # the clock the days are drawn in: change it when I move
DAYS, ROWS = 90, 14
APPS = {  # name: link, what it is, on two lines
    "Recto": ("https://github.com/DanBierre/Recto/releases/latest", "A small text editor", "for Windows."),
    "Genkan": ("https://github.com/DanBierre/Genkan/releases/latest", "A new tab page", "for Chrome."),
    "Shoji": ("https://getshoji.app", "Plans your day and", "times your work."),
}
UNRELEASED = {"Shoji": "Out soon"}

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONT = json.loads((ROOT / "tools/font.json").read_text(encoding="utf-8"))
THEMES = {
    "light": dict(ink="#1b1c1f", sub="#5a5e66", line="#dfe1e5", accent="#b8481b", page="#ffffff"),
    "dark": dict(ink="#f0efeb", sub="#9ba1ab", line="#2a2f37", accent="#f0925c", page="#0d1117"),
}
WIDTHS = (846, 575, 320)  # computer, small window or tablet, phone


# ---------- GitHub

QUERY = """query($user:String!){user(login:$user){repositories(first:100,privacy:PUBLIC,ownerAffiliations:OWNER,isFork:false,orderBy:{field:CREATED_AT,direction:ASC}){nodes{name isPrivate latestRelease{tagName publishedAt}}}}}"""
HISTORY = """query($user:String!,$repo:String!,$since:GitTimestamp!,$after:String){repository(owner:$user,name:$repo){isPrivate defaultBranchRef{target{... on Commit{history(since:$since,first:100,after:$after){pageInfo{hasNextPage endCursor} nodes{oid messageHeadline authoredDate additions deletions parents{totalCount} author{user{login}}}}}}}}}"""

def token():
    return os.environ.get("GITHUB_TOKEN") or subprocess.run(["gh", "auth", "token", "--user", USER], capture_output=True, text=True, check=True).stdout.strip()

def ask(query, **variables):
    body = json.dumps({"query": query, "variables": {"user": USER, **variables}}).encode()
    for attempt in range(4):
        try:
            req = urllib.request.Request("https://api.github.com/graphql", body, {"Authorization": f"Bearer {token()}", "User-Agent": "profile-readme"})
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.load(r)
            if out.get("errors"):
                raise RuntimeError(out["errors"][0].get("message", "GitHub sent an error"))
            return out["data"]
        except (OSError, RuntimeError, ValueError) as e:
            if attempt == 3:
                raise SystemExit(f"GitHub didn't answer, so nothing was changed: {e}")
            time.sleep(2 ** attempt * 3)

def fetch(now):
    """My commits from the last 90 days and each repo's latest release. Public repos only, and never this one."""
    zone, commits, releases = ZoneInfo(ZONE), [], {}
    local = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(zone)
    first = (now.astimezone(zone) - timedelta(days=DAYS - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    for repo in ask(QUERY)["user"]["repositories"]["nodes"]:
        name = repo["name"]
        if repo["isPrivate"] or name == USER:
            continue
        if repo["latestRelease"]:
            releases[name] = (repo["latestRelease"]["tagName"].lstrip("v"), local(repo["latestRelease"]["publishedAt"]))
        after = None
        while True:
            r = ask(HISTORY, repo=name, since=first.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), after=after)["repository"]
            if r["isPrivate"] or not r["defaultBranchRef"]:
                break
            page = r["defaultBranchRef"]["target"]["history"]
            for c in page["nodes"]:
                if c["parents"]["totalCount"] > 1:  # a merge repeats work that's already counted
                    continue
                at = local(c["authoredDate"])
                if ((c["author"] or {}).get("user") or {}).get("login") == USER and at >= first:
                    commits.append(dict(repo=name, at=at, text=c["messageHeadline"], size=c["additions"] + c["deletions"], id=c["oid"]))
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
    return sorted(commits, key=lambda c: (c["at"], c["id"])), releases


# ---------- drawing

def wide(s, size):
    return sum(FONT["widths"].get(ch, .6) for ch in s) * size

def text(x, y, s, size, fill, weight=400, anchor="start", track=0):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" letter-spacing="{track}em">{html.escape(s)}</text>'

def svg(w, h, body, label, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{html.escape(label)}"><style>'
            f'@font-face{{font-family:H;font-weight:400 500;src:url(data:font/woff2;base64,{FONT["woff2"]})}}text{{font-family:H,"Segoe UI",system-ui,sans-serif}}'
            f'{css}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>\n')

def mark(x, y, r, kind, colour, c, stroke=1.6, gap=0):
    """Filled for the first repo, open for the second, a diamond for any after that. A gap keeps an open one clear of a bigger filled one below."""
    if kind == 1:
        behind = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r+gap:.1f}" fill="{c["page"]}"/>' if gap else ""
        return behind + f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r-stroke/2:.1f}" fill="{c["page"]}" stroke="{colour}" stroke-width="{stroke}"/>'
    if kind == 0:
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{colour}"/>'
    return f'<path d="M{x:.1f} {y-r*1.15:.1f}L{x+r*1.15:.1f} {y:.1f}L{x:.1f} {y+r*1.15:.1f}L{x-r*1.15:.1f} {y:.1f}z" fill="{colour}"/>'

SIZES = {  # everything that changes between the three widths
    846: dict(name=(44, 40), sub=(18, 70), key=(16, 40), top=130, row=33, x=(128, 778), day=16, axis=14, dots=1),
    575: dict(name=(38, 35), sub=(17, 63), key=(15, 35), top=120, row=33, x=(118, 512), day=16, axis=14, dots=.9),
    320: dict(name=(30, 27), sub=(15.5, 51), key=(15.5, 78), top=122, row=33, x=(68, 313), day=15.5, axis=15.5, dots=.74),
}

def hour_name(h, short):
    if h % 24 == 0:
        return "12am" if short else "midnight"
    if h == 12:
        return "noon" if short else "midday"
    return f"{h % 12 or 12}{'am' if h < 12 else 'pm'}"

def chart(commits, c, w):
    s, phone = SIZES[w], w == 320
    by_day = defaultdict(list)
    for x in commits:
        by_day[x["at"].date()].append(x)
    days = sorted(by_day, reverse=True)[:ROWS]
    shown = [x for d in days for x in by_day[d]]
    repos = list(dict.fromkeys([a for a in APPS if any(x["repo"] == a for x in shown)] + [x["repo"] for x in shown]))
    line = {0: "Nothing public in the last 90 days", 1: "The last day I committed something"}.get(len(days), f"The last {len(days)} days I committed something")
    b = text(-1, s["name"][1], "Dan Bierre", s["name"][0], c["ink"], 500, track=-.03) + text(0, s["sub"][1], line, s["sub"][0], c["sub"])
    if not days:
        return svg(w, s["sub"][1] + 14, b, f"Dan Bierre. {line}.")

    # which mark is which
    z, y = s["key"]
    names = [f'{r}, {sum(x["repo"] == r for x in shown)}' for r in repos[:3]]
    if len(repos) > 3:  # the diamond stands for every repo after the second
        names[2] = f'Others, {sum(x["repo"] in repos[2:] for x in shown)}'
    x = 0 if phone else w - sum(wide(n, z) + z * 1.2 for n in names) - z * 1.1 * (len(names) - 1)
    for i, n in enumerate(names):
        b += mark(x + z * .35, y - z * .34, z * .33, i, c["ink"], c) + text(x + z * 1.2, y, n, z, c["sub"])
        x += wide(n, z) + z * 2.3

    # the clock across the top: from 8am, or earlier if I was up
    hours = lambda t: t.hour + t.minute / 60
    start = min(8, int(min(hours(x["at"]) for x in shown)) // 4 * 4)
    (x0, x1), top, row = s["x"], s["top"], s["row"]
    X = lambda h: x0 + (h - start) / (24 - start) * (x1 - x0)
    h = top + row * len(days) + 4
    for t in range(start, 25, 4 if start == 8 or not phone else 8 if start == 0 else 4):
        b += text(X(t), top - 14, hour_name(t, phone), s["axis"], c["sub"], anchor="start" if t == start else "end" if t == 24 else "middle")
        if start < t < 24:
            b += f'<path d="M{X(t):.1f} {top-6}V{h-4}" stroke="{c["line"]}" stroke-dasharray="1 5"/>'

    newest = commits[-1]
    for i, d in enumerate(days):
        y, day = top + i * row + row / 2, by_day[d]
        b += f'<path d="M0 {y+row/2:.1f}H{w}" stroke="{c["line"]}"/>'
        b += text(0, y + 5, f"{d.day} {d:%b}" if phone else f"{d:%a} {d.day} {d:%b}", s["day"], c["ink"] if i else c["accent"])
        if not phone:
            b += text(w, y + 5, str(len(day)), 16, c["sub"], anchor="end")
        at = [hours(x["at"]) for x in day]
        b += f'<path d="M{X(min(at)):.1f} {y}H{X(max(at)):.1f}" stroke="{c["ink"]}" stroke-width="1.2"/><g class="day" style="animation-delay:{i*.03:.2f}s">'
        below = []
        for x in sorted(day, key=lambda x: -x["size"]):
            r = max(2.2, min(3 + math.sqrt(x["size"]) * .19, 10.5) * s["dots"])
            cx, kind = X(hours(x["at"])), min(repos.index(x["repo"]), 2)
            on_top = any(k != kind and pr > r * 1.4 and abs(px - cx) < pr + r for px, pr, k in below)
            b += mark(cx, y, r, kind, c["accent"] if x is newest else c["ink"], c, 1.3 if phone else 1.6, on_top * (.8 if phone else 1.4))
            below.append((cx, r, kind))
        b += "</g>"
    label = f"Dan Bierre. {line}: " + "; ".join(f"{d.day} {d:%B}, {len(by_day[d])}" for d in days) + "."
    return svg(w, h, b, label, "@keyframes in{from{opacity:.2;transform:translateX(-10px)}}.day{animation:in .6s cubic-bezier(.2,.8,.2,1) backwards}")

def picture(name, theme):
    for f in (f"{name.lower()}-{theme}.webp", f"{name.lower()}.webp"):
        if (ASSETS / "art" / f).exists():
            return "data:image/webp;base64," + base64.b64encode((ASSETS / "art" / f).read_bytes()).decode()
    raise SystemExit(f"No picture for {name} in assets/art")

def app_row(name, release, theme, w):
    c, phone, (_, one, two) = THEMES[theme], w == 320, APPS[name]
    h, iw, ih = (108, 122, 79) if phone else (122, 152, 98)
    y, tx = (h - ih) / 2, iw + (16 if phone else 28)
    top, down = (14 if name == next(iter(APPS)) else 0), 2 if phone else 3  # room under the caption, and to sit centred between the lines
    version, when = (release[0], f"{release[1].day} {release[1]:%B}") if release else (UNRELEASED.get(name, ""), "")
    b = (f'<path d="M0 {top+.5}H{w}" stroke="{c["line"]}"/><g transform="translate(0 {top+down})"><clipPath id="c"><rect x=".5" y="{y+.5}" width="{iw-1}" height="{ih-1}" rx="3.5"/></clipPath>'
         f'<image href="{picture(name, theme)}" y="{y}" width="{iw}" height="{ih}" clip-path="url(#c)"/><rect x=".5" y="{y+.5}" width="{iw-1}" height="{ih-1}" rx="3.5" fill="none" stroke="{c["line"]}"/>')
    if phone:
        b += text(tx, 29, name, 22, c["ink"], track=-.02) + text(tx, 52, one, 15.5, c["sub"]) + text(tx, 71, two, 15.5, c["sub"])
        b += text(tx, 94, ", ".join(filter(None, (version, when))), 15.5, c["ink"])
    else:
        b += text(tx, 58, name, 28, c["ink"], track=-.025) + text(tx, 84, f"{one} {two}", 16, c["sub"])
        b += text(w, 58, version, 18, c["ink"], anchor="end") + text(w, 84, when, 15, c["sub"], anchor="end")
    return svg(w, h + top, b + "</g>", " ".join(filter(None, (f"{name}.", one, two, version, when))))


# ---------- the page

def image(name, alt, link=None):
    """One picture in three widths, light and dark. From 768 GitHub's sidebar leaves about 400px, so the phone one comes back."""
    sources = "".join(f'<source media="{m}{q}" srcset="assets/{name}-{t}-{w}.svg">'
                      for m, w in (("(max-width: 600px)", 320), ("(min-width: 768px) and (max-width: 899px)", 320), ("(max-width: 1199px)", 575)) for t, q in (("dark", " and (prefers-color-scheme: dark)"), ("light", "")))
    p = f'<picture>{sources}<source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark-846.svg"><img src="assets/{name}-light-846.svg" width="100%" alt="{html.escape(alt)}"></picture>'
    return f'<a href="{link}">{p}</a>' if link else p

def plain(s):
    """A commit message as text: no markdown, no HTML, and no @name that would link someone."""
    s = re.sub(r"([\\`*_{}\[\]()#+!|~>-])", r"\\\1", s)
    return html.escape(s, quote=False).replace("\\&gt;", "&gt;").replace("@", "@<!-- -->").replace("#", "#<!-- -->")

def recent(commits, n=24):
    out, last = [], None
    for c in reversed(commits[-n:]):
        day = f'{c["at"].day} {c["at"]:%B}'
        if day != last:
            out.append(f"\n**{day}**\n")
            last = day
        out.append(f'- {c["repo"]}: [{plain(c["text"])}](https://github.com/{USER}/{c["repo"]}/commit/{c["id"]})')
    return "\n".join(out)

def readme(commits, releases):
    rows = "<br>".join(image(f"app-{n.lower()}", " ".join((f"{n}.", *APPS[n][1:])), APPS[n][0]) for n in APPS)
    folded = f"\n<details>\n<summary>Recent commits</summary>\n{recent(commits)}\n\n</details>\n" if commits else ""
    return f"""{image("days", "The last days Dan committed something, one row a day, from the first commit to the last.")}

Each row is a day, from my first commit to my last. Bigger marks are bigger changes.

{rows}
{folded}
I'm a self-taught developer in Auckland. I worked in 3D compositing before this. I'm studying Japanese, and there's more of my work at [danbierre.dev](https://danbierre.dev).
"""

def build(commits, releases):
    """Every file as text, before any of it touches the disk."""
    files = {}
    for theme, c in THEMES.items():
        for w in WIDTHS:
            files[f"assets/days-{theme}-{w}.svg"] = chart(commits, c, w)
            for n in APPS:
                files[f"assets/app-{n.lower()}-{theme}-{w}.svg"] = app_row(n, releases.get(n), theme, w)
    files["README.md"] = readme(commits, releases)
    return files

def main():
    commits, releases = fetch(datetime.now(timezone.utc))
    missing = [n for n in APPS if n not in UNRELEASED and n not in releases]
    if missing:  # a repo that's gone or renamed: better an old page than a blank one
        sys.exit(f"No release found for {', '.join(missing)}, so nothing was changed.")
    for path, body in build(commits, releases).items():
        (ROOT / path).write_text(body, encoding="utf-8", newline="\n")
    print(f"{len(commits)} public commits, newest {commits[-1]['at']:%d %b %H:%M}" if commits else "No public commits in the last 90 days")

if __name__ == "__main__":
    main()
