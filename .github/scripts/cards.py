"""Draws the live cards on the profile README: Now, trophies, streaks, commits and languages.

Each card has a desktop and a phone layout. Edit .github/now.json to change the Now card.
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

USER = "Abd453"
ZONE = ZoneInfo("Africa/Addis_Ababa")
# An optional STATS_TOKEN secret lets GitHub count commits in private repos exactly.
# Without it, the cards count contributions, which already include private work.
TOKEN = os.environ.get("STATS_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
EXACT = bool(os.environ.get("STATS_TOKEN"))
UNIT = "Commits" if EXACT else "Contributions"
THEMES = {
    "dark": dict(bg="#0B1622", line="#1E3347", accent="#4DB0F0", text="#F2F7FB", muted="#9DB2C4"),
    "light": dict(bg="#F5F9FC", line="#D3E0EA", accent="#0E75B6", text="#0F2233", muted="#4C6275"),
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    issues { totalCount }
    pullRequests { totalCount }
    contributionsCollection { contributionYears }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount languages(first: 20, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
    }
  }
}"""


# name, score needed for ranks C, B, A and S
TROPHIES = {
    "Commits": (1, 100, 250, 1000),
    "Contributions": (1, 250, 1000, 2500),
    "Repositories": (1, 10, 20, 50),
    "Languages": (1, 4, 7, 10),
    "Years on GitHub": (1, 2, 3, 6),
    "Stars": (1, 10, 30, 100),
    "Followers": (1, 10, 25, 100),
    "Pull requests": (1, 10, 25, 100),
    "Reviews": (1, 10, 25, 100),
    "Issues": (1, 10, 25, 100),
}
RANKS = "CBAS"
MEDALS = {
    "dark": {"S": "#F2C14E", "A": "#C9D6E2", "B": "#D9925A", "C": "#6F8FAA"},
    "light": {"S": "#A87400", "A": "#5B7083", "B": "#A65A22", "C": "#64809A"},
}


def local_now():
    return dt.datetime.now(ZONE)


def month_starts(today, count=12):
    """First day of each of the last `count` months, oldest first."""
    first = today.year * 12 + today.month - 1
    return [dt.date((first - i) // 12, (first - i) % 12 + 1, 1) for i in reversed(range(count))]


def count_of(year):
    return year["totalCommitContributions"] if EXACT else year["contributionCalendar"]["totalContributions"]


def fetch_history(years):
    """Commits, reviews and daily contributions, across every year on GitHub."""
    today = local_now().date()
    # include this year even before its first contribution, so an old streak cannot linger
    years = sorted({*years, today.year})
    fields = "totalCommitContributions restrictedContributionsCount totalPullRequestReviewContributions contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }"
    parts = [
        f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") {{ {fields} }}' for y in years
    ]
    data = query("query($login: String!) { user(login: $login) { " + " ".join(parts) + " } }")
    days = {}
    for y in years:
        for week in data[f"y{y}"]["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                # only this year's own days: a week can cross New Year
                if d["date"][:4] == str(y) and d["date"] <= today.isoformat():
                    days[d["date"]] = d["contributionCount"]
    return {
        "days": sorted(days.items()),
        "today": days.get(today.isoformat(), 0),
        "total": sum(data[f"y{y}"]["contributionCalendar"]["totalContributions"] for y in years),
        "years": [
            (y, count_of(data[f"y{y}"])) for y in years if y != today.year or count_of(data[f"y{y}"])
        ],
        "months": [
            (m, sum(count for day, count in days.items() if day[:7] == f"{m:%Y-%m}")) for m in month_starts(today)
        ],
        "private": sum(data[f"y{y}"]["restrictedContributionsCount"] for y in years),
        "reviews": sum(data[f"y{y}"]["totalPullRequestReviewContributions"] for y in years),
    }


def query(text, **variables):
    body = json.dumps({"query": text, "variables": {"login": USER, **variables}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", body,
        {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if data.get("errors"):
        sys.exit(f"GitHub API error: {data['errors']}")
    return data["data"]["user"]


def fetch_scores(user, langs, history):
    created = dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    return {
        UNIT: sum(count for _, count in history["years"]),
        "Repositories": user["repositories"]["totalCount"],
        "Languages": len(langs),
        "Years on GitHub": (dt.datetime.now(dt.timezone.utc) - created).days // 365,
        "Stars": user["stars"],
        "Followers": user["followers"]["totalCount"],
        "Pull requests": user["pullRequests"]["totalCount"],
        "Reviews": history["reviews"],
        "Issues": user["issues"]["totalCount"],
    }


def fetch():
    after, langs, user, stars = None, {}, None, 0
    while True:
        page = query(QUERY, after=after)
        user = user or page
        for repo in page["repositories"]["nodes"]:
            stars += repo["stargazerCount"]
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                size, color = langs.get(name, (0, edge["node"]["color"] or "#8899A6"))
                langs[name] = (size + edge["size"], color)
        info = page["repositories"]["pageInfo"]
        if not info["hasNextPage"]:
            user["stars"] = stars
            return user, langs
        after = info["endCursor"]


def streaks(days):
    """Current and longest run of days with a contribution, as (length, first day, last day)."""
    runs, run = [(0, None, None)], (0, None, None)
    for day, count in days:
        run = (run[0] + 1, run[1] or day, day) if count else (0, None, None)
        runs.append(run)
    # a day that is not over yet does not break the streak
    current = runs[-1] if runs[-1][0] or len(runs) < 2 else runs[-2]
    return current, max(runs, key=lambda item: item[0])


def short_date(day, year=False):
    day = dt.date.fromisoformat(day) if isinstance(day, str) else day
    return f"{day:%b} {day.day}" + (f", {day.year}" if year else "")


def text(x, y, size, color, value, weight=400, anchor="start"):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" text-anchor="{anchor}">{escape(str(value))}</text>'
    )


def box(theme, x, y, w, h):
    t = THEMES[theme]
    return f'<rect x="{x + 0.5}" y="{y + 0.5}" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>'


def svg(w, h, label, body, shown=None):
    """Phone art is drawn 320 wide but may be shown larger on tablets."""
    shown = shown or w
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{shown}" height="{h * shown / w:.0f}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{escape(label)}"><g font-family="{FONT}">{body}</g></svg>\n'
    )


def phone(h, label, body):
    return svg(320, h, label, body, 460)


def pick_trophies(scores):
    """Best eight earned trophies, highest rank first, then closest to the next rank."""
    earned = []
    for name, score in scores.items():
        steps = TROPHIES[name]
        level = sum(score >= step for step in steps) - 1
        if level < 0:
            continue
        goal = steps[level + 1] if level < 3 else None
        earned.append((level, score / goal if goal else 1, name, score, goal))
    earned.sort(key=lambda e: (-e[0], -e[1]))
    return earned[:8]


def cup(x, y, scale, color):
    return (
        f'<g transform="translate({x} {y}) scale({scale})" fill="none" stroke="{color}" stroke-width="2.5" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M-17-25H17V-6A17 17 0 0 1-17-6Z" fill="{color}" fill-opacity="0.16"/>'
        f'<path d="M-17-19H-26C-26-7-22-1-15 1M17-19H26C26-7 22-1 15 1M0 11V21M-11 23H11"/></g>'
    )


def bar(x, y, w, progress, color, track):
    return (
        f'<rect x="{x:.1f}" y="{y}" width="{w}" height="4" rx="2" fill="{track}"/>'
        f'<rect x="{x:.1f}" y="{y}" width="{max(4, w * progress):.1f}" height="4" rx="2" fill="{color}"/>'
    )


SHORT = {"Contributions": "Contribs", "Repositories": "Repos", "Years on GitHub": "Years", "Pull requests": "PRs"}


def trophies_card(theme, trophies, small):
    t, body = THEMES[theme], ""
    label = "GitHub trophies. " + "; ".join(f"{n}: {s:,}, rank {RANKS[lv]}" for lv, _, n, s, _ in trophies)
    for i, (level, progress, name, score, goal) in enumerate(trophies):
        rank = RANKS[level]
        c = MEDALS[theme][rank]
        if small:
            x, y = (i % 4) * 81, (i // 4) * 104
            body += box(theme, x, y, 77, 100) + cup(x + 38.5, y + 29, 0.68, c)
            body += text(x + 38.5, y + 28.5, 13, c, rank, 700, "middle")
            body += text(x + 38.5, y + 66, 17, t["text"], f"{score:,}", 700, "middle")
            body += text(x + 38.5, y + 81, 11.5, t["muted"], SHORT.get(name, name), 400, "middle")
            body += bar(x + 12, y + 89, 53, progress, c, t["line"])
        else:
            x, y = (i % 4) * 207.3, (i // 4) * 121
            hint = f"Rank {RANKS[level + 1]} at {goal:,}" if goal else "Top rank"
            body += box(theme, x, y, 202, 115) + cup(x + 42, y + 44, 1, c)
            body += text(x + 42, y + 43, 19, c, rank, 700, "middle")
            body += text(x + 82, y + 42, 24, t["text"], f"{score:,}", 700)
            body += text(x + 82, y + 62, 13.5, t["muted"], name)
            body += bar(x + 16, y + 78, 170, progress, c, t["line"])
            body += text(x + 16, y + 101, 12.5, t["muted"], hint)
    rows = max(1, -(-len(trophies) // 4))
    return phone(rows * 104 - 4, label, body) if small else svg(824, rows * 121 - 6, label, body)


def language_bar(theme, top, total, x, y, w):
    out = f'<clipPath id="bar"><rect x="{x}" y="{y}" width="{w}" height="11" rx="5.5"/></clipPath>'
    out += f'<g clip-path="url(#bar)"><rect x="{x}" y="{y}" width="{w}" height="11" fill="{THEMES[theme]["line"]}"/>'
    for _, (size, color) in top:
        part = w * size / total
        out += f'<rect x="{x:.2f}" y="{y}" width="{part:.2f}" height="11" fill="{color}"/>'
        x += part
    return out + "</g>"


def streak_card(theme, history, small):
    t = THEMES[theme]
    current, longest = streaks(history["days"])
    first = next((day for day, count in history["days"] if count), None)
    past = lambda run: run[2][:4] != str(local_now().date().year)
    span = lambda run: f"{short_date(run[1])} – {short_date(run[2], past(run))}" if run[0] else "Starts with the next commit"
    plural = lambda n: f"{n} day" if n == 1 else f"{n} days"
    items = [
        (f"{history['total']:,}", "Total contributions", "Contributions", f"Since {dt.date.fromisoformat(first):%b %Y}" if first else ""),
        (plural(current[0]), "Current streak", "Streak now", span(current)),
        (plural(longest[0]), "Longest streak", "Best streak", span(longest)),
    ]
    now = local_now()
    updated = f"{history['today']} today  ·  Updated {short_date(now.date())}, {now:%I:%M %p}".replace(", 0", ", ") + ("" if small else " Addis Ababa time")
    label = "; ".join(f"{name}: {value}, {note}" for value, name, _, note in items)
    w, h = (320, 112) if small else (824, 156)
    body = box(theme, 0, 0, w, h)
    for i, (value, name, brief, note) in enumerate(items):
        x = w * (2 * i + 1) / 6
        if i:
            body += f'<path d="M{w * i / 3:.1f} {18 if small else 26}V{74 if small else 104}" stroke="{t["line"]}"/>'
        if small:
            note = "Start today" if note.startswith("Starts") else note.split(",")[0]
            body += text(x, 38, 20, t["accent"] if i == 1 else t["text"], value, 700, "middle")
            body += text(x, 57, 12, t["text"], brief, 600, "middle") + text(x, 74, 11, t["muted"], note, 400, "middle")
        else:
            body += text(x, 56, 32, t["accent"] if i == 1 else t["text"], value, 700, "middle")
            body += text(x, 81, 15, t["text"], name, 600, "middle") + text(x, 102, 13, t["muted"], note, 400, "middle")
    body += text(w / 2, h - (13 if small else 18), 11 if small else 12.5, t["muted"], updated, 400, "middle")
    return phone(h, label, body) if small else svg(w, h, label, body)


def months_card(theme, history, small):
    """Contributions per month, one bar each, with the value on top."""
    t, months = THEMES[theme], history["months"]
    total, peak = sum(count for _, count in months), max([count for _, count in months] + [1])
    label = "Contributions per month: " + ", ".join(f"{m:%b %Y} {count}" for m, count in months)
    w, h, left, base, room, width = (320, 168, 16, 138, 78, 14) if small else (824, 220, 28, 180, 104, 24)
    size = 11 if small else 13
    body = box(theme, 0, 0, w, h) + text(left, 28 if small else 38, 14 if small else 17, t["accent"], "Contributions per month", 600)
    body += text(w - left, 28 if small else 38, 12 if small else 14, t["muted"], f"{total:,} in 12 months", 400, "end")
    step = (w - 2 * left) / len(months)
    body += f'<path d="M{left} {base + 0.5}H{w - left}" stroke="{t["line"]}"/>'
    for i, (month, count) in enumerate(months):
        x = left + step * (i + 0.5)
        if count:
            tall = max(4, room * count / peak)
            r = min(4, tall / 2)
            a, b = x - width / 2, x + width / 2
            body += (
                f'<path d="M{a:.1f} {base}V{base - tall + r:.1f}Q{a:.1f} {base - tall:.1f} {a + r:.1f} {base - tall:.1f}'
                f'H{b - r:.1f}Q{b:.1f} {base - tall:.1f} {b:.1f} {base - tall + r:.1f}V{base}Z" fill="{t["accent"]}"/>'
            )
            body += text(x, base - tall - 6, size, t["text"], count, 600, "middle")
        name = f"{month:%b}"[0] if small else f"{month:%b}"
        body += text(x, base + (17 if small else 21), size, t["muted"], name, 400, "middle")
    return phone(h, label, body) if small else svg(w, h, label, body)


def activity_card(theme, history, langs, small):
    """Commits or contributions by year beside the most used languages."""
    t, years = THEMES[theme], history["years"][-5:]
    commits, peak = sum(c for _, c in history["years"]), max([c for _, c in years] + [1])
    total = sum(size for size, _ in langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]
    label = f"{commits:,} {UNIT.lower()} in total, {history['private']:,} in private repos. " + ", ".join(f"{y}: {c}" for y, c in years) + ". Most used languages: "
    label += ", ".join(f"{n} {100 * s / total:.0f}%" for n, (s, _) in top)

    def year_rows(x, y, w, gap, size):
        out = ""
        for i, (year, count) in enumerate(reversed(years)):
            row = y + i * gap
            out += text(x, row, size, t["muted"], year)
            full = w - 100
            out += f'<rect x="{x + 48}" y="{row - 10}" width="{max(2, full * count / peak):.1f}" height="10" rx="4" fill="{t["accent"]}"/>' if count else ""
            out += text(x + w, row, size, t["text"], f"{count:,}", 600, "end")
        return out

    if small:
        split = 52 + len(years) * 21
        h = split + 116
        body = box(theme, 0, 0, 320, h) + text(16, 28, 14, t["accent"], f"{UNIT} by year", 600)
        body += text(304, 28, 12, t["muted"], f"{commits:,} in total", 400, "end") + year_rows(16, 53, 288, 21, 12.5)
        body += f'<path d="M16 {split - 8}H304" stroke="{t["line"]}"/>' + text(16, split + 16, 14, t["accent"], "Most used languages", 600)
        body += language_bar(theme, top, total, 16, split + 28, 288)
        for i, (name, (size, color)) in enumerate(top):
            x, y = 16 + (i % 2) * 154, split + 60 + (i // 2) * 20
            body += f'<circle cx="{x + 5}" cy="{y - 4}" r="4.5" fill="{color}"/>' + text(x + 16, y, 12.5, t["text"], name, 600)
            body += text(x + 134, y, 12.5, t["muted"], f"{100 * size / total:.0f}%", 400, "end")
        return phone(h, label, body)
    body = box(theme, 0, 0, 410, 178) + box(theme, 414, 0, 410, 178)
    body += text(24, 36, 17, t["accent"], f"{UNIT} by year", 600) + text(386, 36, 14, t["muted"], f"{commits:,} in total", 400, "end")
    body += year_rows(24, 68, 362, 24 if len(years) > 4 else 28, 14)
    body += text(438, 36, 17, t["accent"], "Most used languages", 600) + language_bar(theme, top, total, 438, 56, 362)
    for i, (name, (size, color)) in enumerate(top):
        x, y = 438 + (i % 2) * 190, 98 + (i // 2) * 28
        body += f'<circle cx="{x + 6}" cy="{y - 5}" r="5.5" fill="{color}"/>' + text(x + 20, y, 14, t["text"], name, 600)
        body += text(x + 172, y, 14, t["muted"], f"{100 * size / total:.1f}%", 400, "end")
    return svg(824, 178, label, body)


def now_card(theme, now, small):
    """What I am doing now, typed out line by line, above the four steps of my work."""
    t = THEMES[theme]
    live = "#3FB950" if theme == "dark" else "#1A7F37"
    lines, steps = now["lines"], now["steps"][:4]
    each = 5
    cycle, share = each * len(lines), 100 / len(lines)
    css = (
        ".p{animation:p 2.4s ease-out infinite;transform-origin:center;transform-box:fill-box}"
        "@keyframes p{0%{transform:scale(1);opacity:.55}80%,100%{transform:scale(2.6);opacity:0}}"
        f".l{{opacity:0;animation:l {cycle}s infinite}}"
        f"@keyframes l{{0%{{opacity:0}}1%,{share - 2:.2f}%{{opacity:1}}{share:.2f}%,100%{{opacity:0}}}}"
        ".n{animation:n 6s infinite;transform-origin:center;transform-box:fill-box}"
        "@keyframes n{0%,12%{transform:scale(1.35)}22%,100%{transform:scale(1)}}"
        "@media (prefers-reduced-motion:reduce){.p,.l,.n,.c{animation:none!important}.p,.c,.m{display:none}.l0{opacity:1}}"
    )
    body = ""
    for i, line in enumerate(lines):
        begin = f'style="animation-delay:{i * each}s"'
        if small:
            rows = [""]
            for word in line.split():
                if rows[-1] and len(rows[-1]) + len(word) + 1 > 33:
                    rows.append("")
                rows[-1] = f"{rows[-1]} {word}".strip()
            inner = "".join(text(16, 62 + k * 21, 16.5, t["text"], row, 700) for k, row in enumerate(rows))
            body += f'<g class="l l{i}" {begin}>{inner}</g>'
        else:
            wide = len(line) * 13
            css += (
                f".c{i}{{animation:c{i} {cycle}s linear infinite;animation-delay:{i * each}s}}"
                f"@keyframes c{i}{{0%{{transform:translateX(0);opacity:1;animation-timing-function:steps({len(line)})}}"
                f"{share * 0.4:.2f}%{{transform:translateX({wide}px);opacity:1}}{share * 0.41:.2f}%,100%{{transform:translateX({wide}px);opacity:0}}}}"
            )
            body += (
                f'<g class="l l{i}" {begin}>{text(28, 78, 23, t["text"], line, 700)}<g class="c c{i}">'
                f'<rect x="27" y="54" width="770" height="34" fill="{t["bg"]}"/><rect x="28" y="58" width="3" height="25" fill="{t["accent"]}"/></g></g>'
            )
    # the same branch line as the banner: one idea travelling from design to launch
    xs, (low, high), h = ([42, 121, 199, 278], (136, 114), 184) if small else ([110, 312, 512, 714], (154, 124), 218)
    ys = [low, high, high, low]
    bend = (xs[1] - xs[0]) / 2
    path = (
        f"M{xs[0]} {low}C{xs[0] + bend} {low} {xs[1] - bend} {high} {xs[1]} {high}H{xs[2]}"
        f"C{xs[2] + bend} {high} {xs[3] - bend} {low} {xs[3]} {low}"
    )
    k = 0.75 if small else 1
    body += f'<path d="{path}" fill="none" stroke="{t["line"]}" stroke-width="{3 * k}"/>'
    for i, (name, detail, brief) in enumerate(steps):
        x, y = xs[i], ys[i]
        body += (
            f'<circle class="n" style="animation-delay:{i * 1.6:.1f}s" cx="{x}" cy="{y}" r="{8 * k}" '
            f'fill="{t["bg"]}" stroke="{t["accent"]}" stroke-width="{3 * k}"/>'
        )
        if small:
            body += text(x, 157, 13, t["text"], name, 700, "middle") + text(x, 172, 11, t["muted"], brief, 400, "middle")
        else:
            body += text(x, 183, 16, t["text"], name, 700, "middle") + text(x, 202, 13.5, t["muted"], detail, 400, "middle")
    body += (
        f'<circle class="m" r="{6 * k}" fill="{t["accent"]}"><animateMotion dur="6s" repeatCount="indefinite" '
        f'keyPoints="0;1;1" keyTimes="0;0.8;1" calcMode="linear" path="{path}"/></circle>'
    )
    dx, dy = (22, 27) if small else (34, 31)
    head = (
        f'<circle class="p" cx="{dx}" cy="{dy}" r="5" fill="{live}"/><circle cx="{dx}" cy="{dy}" r="5" fill="{live}"/>'
        + text(dx + 14, dy + 5, 13 if small else 15, t["accent"], "What I'm doing now", 600)
    )
    label = "What I'm doing now: " + ". ".join(lines) + ". How I work: " + ", ".join(f"{n} ({d})" for n, d, _ in steps)
    w = 320 if small else 824
    inside = f'<clipPath id="in"><rect x="2" y="2" width="{w - 4}" height="{h - 4}" rx="11"/></clipPath>'
    body = f'<style>{css}</style>{inside}{box(theme, 0, 0, w, h)}<g clip-path="url(#in)">{body}</g>{head}'
    return phone(h, label, body) if small else svg(w, h, label, body)


def check(history):
    """Stop before publishing if the numbers on the cards disagree with each other."""
    counted = sum(count for _, count in history["days"])
    assert counted == history["total"], f"daily sum {counted} is not the total {history['total']}"
    dates = [dt.date.fromisoformat(day) for day, _ in history["days"]]
    assert all((b - a).days == 1 for a, b in zip(dates, dates[1:]) if a.year == b.year), "a day is missing"
    current, longest = streaks(history["days"])
    assert current[0] <= longest[0], "current streak is longer than the longest streak"
    assert (local_now().date() - dates[-1]).days <= 1, f"calendar stops at {dates[-1]}"


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    now = json.loads(Path(__file__).resolve().parents[1].joinpath("now.json").read_text())
    user, langs = fetch()
    history = fetch_history(user["contributionsCollection"]["contributionYears"])
    check(history)
    scores = fetch_scores(user, langs, history)
    trophies = pick_trophies(scores)
    print(scores, streaks(history["days"]), history["years"], [c for _, c in history["months"]])
    for theme in THEMES:
        for size, small in (("desktop", False), ("phone", True)):
            for name, art in (
                ("now", now_card(theme, now, small)),
                ("trophies", trophies_card(theme, trophies, small)),
                ("streak", streak_card(theme, history, small)),
                ("months", months_card(theme, history, small)),
                ("activity", activity_card(theme, history, langs, small)),
            ):
                (out / f"{name}-{size}-{theme}.svg").write_text(art)


if __name__ == "__main__":
    main()
