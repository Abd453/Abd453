"""Draws the GitHub trophies, stats and language cards shown on the profile README."""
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
      nodes { stargazerCount languages(first: 20, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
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


def longest_streak(days):
    best = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        best = max(best, run)
    return best


def card(theme, title, body):
    t = THEMES[theme]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 410 210" role="img" aria-label="{escape(title)}">'
        f'<rect x="0.5" y="0.5" width="409" height="209" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>'
        f'<g font-family="{FONT}"><text x="24" y="38" font-size="17" font-weight="600" fill="{t["accent"]}">{escape(title)}</text>'
        f"{body}</g></svg>\n"
    )


def stats_card(theme, user):
    t = THEMES[theme]
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    items = [
        (cal["totalContributions"], "Contributions, past year"),
        (f"{longest_streak(days)} days", "Longest streak, past year"),
        (user["repositories"]["totalCount"], "Public repositories"),
        (user["pullRequests"]["totalCount"], "Pull requests"),
    ]
    body = ""
    for i, (value, label) in enumerate(items):
        x, y = 24 + (i % 2) * 190, 86 + (i // 2) * 68
        value = f"{value:,}" if isinstance(value, int) else value
        body += (
            f'<text x="{x}" y="{y}" font-size="28" font-weight="700" fill="{t["text"]}">{value}</text>'
            f'<text x="{x}" y="{y + 22}" font-size="14" fill="{t["muted"]}">{label}</text>'
        )
    return card(theme, "GitHub activity", body)


def languages_card(theme, langs):
    t = THEMES[theme]
    total = sum(size for size, _ in langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]
    body, x = '<clipPath id="bar"><rect x="24" y="58" width="362" height="12" rx="6"/></clipPath>', 24.0
    body += f'<g clip-path="url(#bar)"><rect x="24" y="58" width="362" height="12" fill="{t["line"]}"/>'
    for _, (size, color) in top:
        width = 362 * size / total
        body += f'<rect x="{x:.2f}" y="58" width="{width:.2f}" height="12" fill="{color}"/>'
        x += width
    body += "</g>"
    for i, (name, (size, color)) in enumerate(top):
        cx, y = 24 + (i % 2) * 190, 106 + (i // 2) * 34
        body += (
            f'<circle cx="{cx + 6}" cy="{y - 5}" r="6" fill="{color}"/>'
            f'<text x="{cx + 20}" y="{y}" font-size="14" font-weight="600" fill="{t["text"]}">{escape(name)}'
            f'<tspan font-weight="400" fill="{t["muted"]}" dx="6">{100 * size / total:.1f}%</tspan></text>'
        )
    return card(theme, "Most used languages", body)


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


def trophy_panel(theme, trophies):
    t = THEMES[theme]
    label = "; ".join(f"{name}: {score:,}, rank {RANKS[level]}" for level, _, name, score, _ in trophies)
    out = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 410 236" role="img" aria-label="{escape(label)}">'
        f'<g font-family="{FONT}">'
    )
    for i, (level, progress, name, score, goal) in enumerate(trophies):
        rank = RANKS[level]
        c = MEDALS[theme][rank]
        x, y = (i % 2) * 208, (i // 2) * 121
        hint = f"Rank {RANKS[level + 1]} at {goal:,}" if goal else "Top rank"
        out += (
            f'<g transform="translate({x} {y})">'
            f'<rect x="0.5" y="0.5" width="201" height="114" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>'
            f'<g transform="translate(42 44)" fill="none" stroke="{c}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M-17-25H17V-6A17 17 0 0 1-17-6Z" fill="{c}" fill-opacity="0.16"/>'
            f'<path d="M-17-19H-26C-26-7-22-1-15 1M17-19H26C26-7 22-1 15 1M0 11V21M-11 23H11"/></g>'
            f'<text x="42" y="43" font-size="19" font-weight="700" text-anchor="middle" fill="{c}">{rank}</text>'
            f'<text x="82" y="42" font-size="24" font-weight="700" fill="{t["text"]}">{score:,}</text>'
            f'<text x="82" y="62" font-size="13.5" fill="{t["muted"]}">{escape(name)}</text>'
            f'<rect x="16" y="78" width="170" height="5" rx="2.5" fill="{t["line"]}"/>'
            f'<rect x="16" y="78" width="{max(5, 170 * progress):.1f}" height="5" rx="2.5" fill="{c}"/>'
            f'<text x="16" y="101" font-size="12.5" fill="{t["muted"]}">{hint}</text></g>'
        )
    return out + "</g></svg>\n"


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    user, langs = fetch()
    scores = fetch_scores(user, langs)
    print(scores)
    trophies = pick_trophies(scores)
    # two panels side by side, so each row reads in rank order across both
    left, right = trophies[0:2] + trophies[4:6], trophies[2:4] + trophies[6:8]
    for theme in THEMES:
        (out / f"trophies-1-{theme}.svg").write_text(trophy_panel(theme, left))
        (out / f"trophies-2-{theme}.svg").write_text(trophy_panel(theme, right))
        (out / f"stats-{theme}.svg").write_text(stats_card(theme, user))
        (out / f"languages-{theme}.svg").write_text(languages_card(theme, langs))
    print("Updated", dt.date.today())


if __name__ == "__main__":
    main()
