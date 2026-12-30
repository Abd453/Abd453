"""Draws the GitHub stats and language cards shown on the profile README."""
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
    pullRequests { totalCount }
    contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { languages(first: 20, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
    }
  }
}"""


def fetch():
    after, langs, user = None, {}, None
    while True:
        body = json.dumps({"query": QUERY, "variables": {"login": USER, "after": after}}).encode()
        req = urllib.request.Request(
            "https://api.github.com/graphql", body,
            {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as res:
            data = json.load(res)
        if data.get("errors"):
            sys.exit(f"GitHub API error: {data['errors']}")
        page = data["data"]["user"]
        user = user or page
        for repo in page["repositories"]["nodes"]:
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                size, color = langs.get(name, (0, edge["node"]["color"] or "#8899A6"))
                langs[name] = (size + edge["size"], color)
        info = page["repositories"]["pageInfo"]
        if not info["hasNextPage"]:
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


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    user, langs = fetch()
    for theme in THEMES:
        (out / f"stats-{theme}.svg").write_text(stats_card(theme, user))
        (out / f"languages-{theme}.svg").write_text(languages_card(theme, langs))
    print("Updated", dt.date.today())


if __name__ == "__main__":
    main()
