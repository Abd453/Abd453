"""Draws the live cards on the profile README: Now, GitHub trophies and GitHub activity.

Each card has a desktop and a phone layout. Edit .github/now.json to change the Now card.
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

USER = "Abd453"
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
    contributionsCollection {
      contributionYears
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { name pushedAt primaryLanguage { name color } stargazerCount languages(first: 20, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
    }
  }
}"""


YEAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestReviewContributions
    }
  }
}"""

# name, score needed for ranks C, B, A and S
TROPHIES = {
    "Commits": (1, 100, 250, 1000),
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


def query(text, **variables):
    body = json.dumps({"query": text, "variables": {"login": USER, **variables}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", body,
        {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if data.get("errors"):
        sys.exit(f"GitHub API error: {data['errors']}")
    return data["data"]["user"]


def fetch_scores(user, langs):
    commits = reviews = 0
    for year in user["contributionsCollection"]["contributionYears"]:
        part = query(YEAR_QUERY, **{"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        commits += part["contributionsCollection"]["totalCommitContributions"]
        reviews += part["contributionsCollection"]["totalPullRequestReviewContributions"]
    created = dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    return {
        "Commits": commits,
        "Repositories": user["repositories"]["totalCount"],
        "Languages": len(langs),
        "Years on GitHub": (dt.datetime.now(dt.timezone.utc) - created).days // 365,
        "Stars": user["stars"],
        "Followers": user["followers"]["totalCount"],
        "Pull requests": user["pullRequests"]["totalCount"],
        "Reviews": reviews,
        "Issues": user["issues"]["totalCount"],
    }


def fetch():
    after, langs, user, stars, repos = None, {}, None, 0, []
    while True:
        page = query(QUERY, after=after)
        user = user or page
        for repo in page["repositories"]["nodes"]:
            stars += repo["stargazerCount"]
            if repo["pushedAt"] and repo["name"].lower() != USER.lower():
                repos.append(repo)
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                size, color = langs.get(name, (0, edge["node"]["color"] or "#8899A6"))
                langs[name] = (size + edge["size"], color)
        info = page["repositories"]["pageInfo"]
        if not info["hasNextPage"]:
            user["stars"] = stars
            user["recent"] = sorted(repos, key=lambda repo: repo["pushedAt"], reverse=True)[:3]
            return user, langs
        after = info["endCursor"]


def longest_streak(days):
    best = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        best = max(best, run)
    return best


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


SHORT = {"Repositories": "Repos", "Years on GitHub": "Years", "Pull requests": "PRs"}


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


def activity_card(theme, user, langs, small):
    t = THEMES[theme]
    cal = user["contributionsCollection"]["contributionCalendar"]
    year = cal["totalContributions"]
    streak = longest_streak([d for w in cal["weeks"] for d in w["contributionDays"]])
    total = sum(size for size, _ in langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]
    label = f"{year:,} contributions in the past year, longest streak {streak} days. Most used languages: "
    label += ", ".join(f"{n} {100 * s / total:.0f}%" for n, (s, _) in top)
    if small:
        body = box(theme, 0, 0, 320, 160)
        for x, value, name in ((16, f"{year:,}", "contributions this year"), (184, f"{streak} days", "longest streak")):
            body += text(x, 34, 20, t["text"], value, 700) + text(x, 51, 12, t["muted"], name)
        body += language_bar(theme, top, total, 16, 68, 288)
        for i, (name, (size, color)) in enumerate(top):
            x, y = 16 + (i % 2) * 148, 103 + (i // 2) * 20
            body += f'<circle cx="{x + 5}" cy="{y - 4}" r="4.5" fill="{color}"/>'
            body += text(x + 16, y, 12.5, t["text"], name, 600)
            body += text(x + 134, y, 12.5, t["muted"], f"{100 * size / total:.0f}%", 400, "end")
        return phone(160, label, body)
    body = box(theme, 0, 0, 410, 178) + box(theme, 414, 0, 410, 178)
    body += text(24, 36, 17, t["accent"], "Activity", 600) + text(438, 36, 17, t["accent"], "Most used languages", 600)
    items = [
        (f"{year:,}", "Contributions, past year"), (f"{streak} days", "Longest streak, past year"),
        (user["repositories"]["totalCount"], "Public repositories"), (user["pullRequests"]["totalCount"], "Pull requests"),
    ]
    for i, (value, name) in enumerate(items):
        x, y = 24 + (i % 2) * 190, 74 + (i // 2) * 58
        body += text(x, y, 25, t["text"], value, 700) + text(x, y + 20, 14, t["muted"], name)
    body += language_bar(theme, top, total, 438, 56, 362)
    for i, (name, (size, color)) in enumerate(top):
        x, y = 438 + (i % 2) * 190, 98 + (i // 2) * 28
        body += f'<circle cx="{x + 6}" cy="{y - 5}" r="5.5" fill="{color}"/>'
        body += text(x + 20, y, 14, t["text"], name, 600)
        body += text(x + 172, y, 14, t["muted"], f"{100 * size / total:.1f}%", 400, "end")
    return svg(824, 178, label, body)


def now_card(theme, user, now, small):
    t = THEMES[theme]
    live = "#3FB950" if theme == "dark" else "#1A7F37"
    today = dt.date.today()
    updated = f"Updated {today:%b} {today.day}"
    recent = []
    for repo in user["recent"]:
        day = dt.datetime.fromisoformat(repo["pushedAt"].replace("Z", "+00:00")).date()
        name = repo["name"] if len(repo["name"]) <= 22 else repo["name"][:21] + "…"
        color = (repo["primaryLanguage"] or {}).get("color") or t["muted"]
        recent.append((name, f"{day:%b} {day.day}", color))
    label = f"Now: {now['working']}. Building: {now['building']}. Exploring: {', '.join(now['exploring'])}. "
    label += "Latest on GitHub: " + ", ".join(f"{n} ({d})" for n, d, _ in recent)
    style = (
        "<style>.p{animation:p 2.4s ease-out infinite;transform-origin:center;transform-box:fill-box}"
        "@keyframes p{0%{transform:scale(1);opacity:.55}80%,100%{transform:scale(2.6);opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.p{animation:none;opacity:0}}</style>"
    )

    def dot(x, y):
        return f'<circle class="p" cx="{x}" cy="{y}" r="5" fill="{live}"/><circle cx="{x}" cy="{y}" r="5" fill="{live}"/>'

    def wrap(value, limit):
        lines = [""]
        for word in value.split():
            if len(lines[-1]) + len(word) + 1 > limit and lines[-1]:
                lines.append("")
            lines[-1] = f"{lines[-1]} {word}".strip()
        return lines

    if small:
        body = style + dot(22, 25) + text(36, 30, 15, t["text"], "Now", 700) + text(304, 30, 12, t["muted"], updated, 400, "end")
        y = 56
        for name, value in (("Working", now["working"]), ("Building", now["building"]), ("Exploring", ", ".join(now["exploring"]))):
            body += text(16, y, 12.5, t["accent"], name, 600)
            for line in wrap(value, 36):
                body += text(84, y, 12.5, t["text"], line)
                y += 17
            y += 5
        body += f'<path d="M16 {y - 6}H304" stroke="{t["line"]}"/>'
        y += 14
        body += text(16, y, 12.5, t["accent"], "Latest on GitHub", 600)
        for name, day, color in recent:
            y += 20
            body += f'<circle cx="21" cy="{y - 4}" r="4.5" fill="{color}"/>' + text(34, y, 12.5, t["text"], name)
            body += text(304, y, 12, t["muted"], day, 400, "end")
        return phone(y + 16, label, box(theme, 0, 0, 320, y + 16) + body)

    body = box(theme, 0, 0, 824, 158) + style + dot(28, 31) + text(44, 37, 18, t["text"], "Now", 700)
    body += text(800, 37, 13, t["muted"], updated, 400, "end")
    for x, name in ((24, "Working on"), (312, "Exploring"), (550, "Latest on GitHub")):
        body += text(x, 70, 14, t["accent"], name, 600)
    body += text(24, 94, 14.5, t["text"], now["working"], 600)
    for i, line in enumerate(wrap(now["building"], 34)):
        body += text(24, 116 + i * 19, 14, t["muted"], line)
    for i, value in enumerate(now["exploring"][:3]):
        body += text(312, 94 + i * 22, 14.5, t["text"], value)
    for i, (name, day, color) in enumerate(recent):
        y = 94 + i * 22
        body += f'<circle cx="555" cy="{y - 5}" r="5" fill="{color}"/>' + text(568, y, 14, t["text"], name)
        body += text(800, y, 13, t["muted"], day, 400, "end")
    for x in (290, 528):
        body += f'<path d="M{x} 58V138" stroke="{t["line"]}"/>'
    return svg(824, 158, label, body)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    now = json.loads(Path(__file__).resolve().parents[1].joinpath("now.json").read_text())
    user, langs = fetch()
    scores = fetch_scores(user, langs)
    trophies = pick_trophies(scores)
    print(scores, [repo["name"] for repo in user["recent"]])
    for theme in THEMES:
        for size, small in (("desktop", False), ("phone", True)):
            (out / f"now-{size}-{theme}.svg").write_text(now_card(theme, user, now, small))
            (out / f"trophies-{size}-{theme}.svg").write_text(trophies_card(theme, trophies, small))
            (out / f"activity-{size}-{theme}.svg").write_text(activity_card(theme, user, langs, small))


if __name__ == "__main__":
    main()
