#!/usr/bin/env python3
"""Rewrite the README 90-day activity block from live GitHub contribution data.

Fills <!-- DASH:START --> ... <!-- DASH:END --> in a restrained monochrome layout.
Stdlib only. Env: GH_TOKEN (required), GH_USER (default: repo owner), README (default: README.md).
"""
import datetime as dt
import json
import os
import re
import sys
import unicodedata
import urllib.request

TOKEN = os.environ["GH_TOKEN"]
USER = os.environ.get("GH_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "Echo-Smith"
README = os.environ.get("README", "README.md")
OUT = os.environ.get("OUT", README)

QUERY = """
query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){
    contributionsCollection(from:$from,to:$to){
      totalCommitContributions
      totalPullRequestContributions
      restrictedContributionsCount
      contributionCalendar{ weeks{ contributionDays{ date weekday contributionCount } } }
      commitContributionsByRepository(maxRepositories:100){
        repository{ name url isPrivate }
        contributions{ totalCount }
      }
    }
  }
}"""


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        sys.exit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]["contributionsCollection"]


def display_width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def pad(text, width):
    """Left-justify by terminal display width."""
    return text + " " * max(1, width - display_width(text))


def bar(n, peak, width=22):
    if not n or not peak:
        return ""
    return "━" * max(1, round(n / peak * width))


def main():
    now = dt.datetime.now(dt.timezone.utc)
    start = (now - dt.timedelta(days=89)).replace(hour=0, minute=0, second=0, microsecond=0)
    cc = gql({"login": USER, "from": start.isoformat(), "to": now.isoformat()})

    weeks = cc["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    total = len(days)
    active = sum(1 for d in days if d["contributionCount"] > 0)

    best = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        best = max(best, run)

    commits = cc["totalCommitContributions"]
    prs = cc["totalPullRequestContributions"]
    repos = cc["commitContributionsByRepository"]

    public_code = [
        r for r in repos
        if not r["repository"]["isPrivate"]
        and r["repository"]["name"].lower() != USER.lower()
    ]
    profile_commits = sum(
        r["contributions"]["totalCount"]
        for r in repos
        if not r["repository"]["isPrivate"]
        and r["repository"]["name"].lower() == USER.lower()
    )
    private_commits = sum(
        r["contributions"]["totalCount"] for r in repos if r["repository"]["isPrivate"]
    )
    public_code.sort(key=lambda r: -r["contributions"]["totalCount"])

    top = public_code[:4]
    other_public = profile_commits + sum(
        r["contributions"]["totalCount"] for r in public_code[4:]
    )

    rows = [(r["repository"]["name"], r["contributions"]["totalCount"]) for r in top]
    if other_public:
        rows.append(("other public", other_public))
    if private_commits:
        rows.append(("private", private_commits))

    stamp = now.strftime("%Y-%m-%d")
    summary = (
        f"<sub>{commits} commits · {prs} PRs · {active}/{total} active days"
        f" · {best}-day streak · updated {stamp} UTC</sub>"
    )
    lines = [summary]

    if rows:
        peak = max(n for _, n in rows)
        label_w = max(22, max(display_width(label) for label, _ in rows) + 2)
        num_w = max(len(str(n)) for _, n in rows)
        lines += ["", "```text"]
        for label, n in rows:
            lines.append(f"{pad(label, label_w)}{bar(n, peak):<24}{n:>{num_w}}")
        lines.append("```")

    full = "\n".join(lines)
    with open(README, encoding="utf-8") as fh:
        text = fh.read()
    pat = re.compile(r"(<!-- DASH:START -->)(.*?)(<!-- DASH:END -->)", re.S)
    updated, count = pat.subn(lambda m: f"{m.group(1)}\n{full}\n{m.group(3)}", text, count=1)
    if count != 1:
        sys.exit("Could not locate <!-- DASH:START --> ... <!-- DASH:END --> in README")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(updated)


if __name__ == "__main__":
    main()
