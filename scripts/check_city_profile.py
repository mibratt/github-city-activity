"""Diagnostic: what kind of activity lies behind a city's active developers?

Draws a fresh random sample per city (same method as github_city_activity.py)
and summarises account age, active days, contribution types and common
repository name prefixes (a sign of coursework). Only totals are saved; a prefix
is listed only if at least MIN_ACCOUNTS accounts share it.

    python scripts/check_city_profile.py --cities Nairobi Berlin
"""
import argparse
import collections
import json
import random
import re
import statistics
from datetime import datetime, timezone

import github_city_activity as g

BATCH = 10
MIN_ACCOUNTS = 5
KINDS = ("Commit", "Issue", "PullRequest", "PullRequestReview", "Repository")


def details_query(n):
    args = ", ".join(f"$l{i}: String!" for i in range(n))
    totals = " ".join(f"total{k}Contributions" for k in KINDS)
    fields = "\n".join(
        f"""u{i}: user(login: $l{i}) {{ createdAt followers {{ totalCount }}
          contributionsCollection(from: $from, to: $to) {{ {totals}
            contributionCalendar {{ weeks {{ contributionDays {{ contributionCount }} }} }}
            commitContributionsByRepository(maxRepositories: 25) {{
              repository {{ name }} contributions {{ totalCount }} }} }} }}"""
        for i in range(n))
    return f"query({args}, $from: DateTime!, $to: DateTime!) {{ {fields} {g.RATE} }}"


def prefix(name):
    """Text before the first - _ or . in a repository name; None if there is none."""
    parts = re.split(r"[-_.]", name.lower(), maxsplit=1)
    return parts[0] if len(parts) == 2 and len(parts[0]) > 1 else None


def record(user):
    c = user["contributionsCollection"]
    kinds = {k: c[f"total{k}Contributions"] for k in KINDS}
    days = sum(d["contributionCount"] > 0
               for w in c["contributionCalendar"]["weeks"] for d in w["contributionDays"])
    commits = collections.Counter()
    for r in c["commitContributionsByRepository"]:
        commits[prefix(r["repository"]["name"])] += r["contributions"]["totalCount"]
    return {"year": int(user["createdAt"][:4]), "followers": user["followers"]["totalCount"],
            "kinds": kinds, "total": sum(kinds.values()), "days": days, "prefixes": commits}


def details(gh, logins, year):
    out, i, size = [], 0, BATCH
    while i < len(logins):
        batch = logins[i:i + size]
        variables = {f"l{j}": login for j, login in enumerate(batch)}
        variables.update({"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        try:
            data = gh.query(details_query(len(batch)), variables)
        except g.QueryTooLarge as e:
            if size == 1:
                print(f"  one account skipped: {e}")
                i += 1
            else:
                size = max(size // 2, 1)
                print(f"  request too large; batch size now {size}")
            continue
        out += [record(data[f"u{j}"]) for j in range(len(batch)) if data.get(f"u{j}")]
        i += len(batch)
    return out


def share(rows, test):
    return round(sum(map(test, rows)) / len(rows), 4) if rows else None


def summarise(rows, year):
    active = [r for r in rows if r["total"] >= 10]
    cohorts = {}
    for label, low, high in (("before 2020", 0, 2019), ("2020-2022", 2020, 2022),
                             ("2023", 2023, 2023), ("2024", 2024, 2024),
                             (str(year), year, year)):
        group = [r for r in rows if low <= r["year"] <= high]
        cohorts[label] = {"share_of_accounts": share(rows, lambda r: low <= r["year"] <= high),
                          "share_of_active": share(active, lambda r: low <= r["year"] <= high),
                          "active_share": share(group, lambda r: r["total"] >= 10)}
    total = sum(r["total"] for r in active)
    used = collections.Counter()
    mostly = collections.Counter()
    for r in active:
        commits = sum(r["prefixes"].values())
        for p, n in r["prefixes"].items():
            if p:
                used[p] += 1
                mostly[p] += n > commits / 2
    return {
        "sampled": len(rows),
        "active_1": share(rows, lambda r: r["total"] >= 1),
        "active_10": share(rows, lambda r: r["total"] >= 10),
        "active_50": share(rows, lambda r: r["total"] >= 50),
        "active_10_and_10_days": share(rows, lambda r: r["total"] >= 10 and r["days"] >= 10),
        "active_10_and_30_days": share(rows, lambda r: r["total"] >= 10 and r["days"] >= 30),
        "among_active": {
            "median_contributions": statistics.median(r["total"] for r in active),
            "median_days": statistics.median(r["days"] for r in active),
            "under_10_days": share(active, lambda r: r["days"] < 10),
            "no_followers": share(active, lambda r: r["followers"] == 0),
            "any_pull_request": share(active, lambda r: r["kinds"]["PullRequest"] > 0),
            "any_review": share(active, lambda r: r["kinds"]["PullRequestReview"] > 0),
            "mix": {k: round(sum(r["kinds"][k] for r in active) / total, 4) for k in KINDS},
        },
        "cohorts": cohorts,
        "prefixes": [{"prefix": p, "share_of_active_using": round(k / len(active), 4),
                      "share_of_active_mostly": round(mostly[p] / len(active), 4)}
                     for p, k in used.most_common(15) if k >= MIN_ACCOUNTS],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cities", nargs="+", default=["Nairobi", "Berlin"])
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--sample", type=int, default=1000)
    parser.add_argument("--seed", default="check")
    args = parser.parse_args()
    queries = g.load_queries(g.ROOT / "queries" / "city_queries.csv")
    folder = g.ROOT / "data" / "pilot"
    gh = g.GitHub(g.read_token())
    end = datetime(args.year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    for city in args.cities:
        if len(queries[city]) != 1:
            raise SystemExit(f"{city}: only cities with one spelling are supported")
        term, excludes = queries[city][0]
        print(city, flush=True)
        wins = g.windows(gh, term, g.FIRST_ACCOUNT, end)
        accounts = g.sample_accounts(gh, term, wins, args.sample,
                                     random.Random(f"{args.seed}-{city}"))
        logins = [a for a, loc in accounts if g.is_valid(loc, term, [], excludes)]
        print(f"  {len(logins)} accounts sampled; fetching details", flush=True)
        result = summarise(details(gh, logins, args.year), args.year)
        path = folder / f"profile_{city}_{args.year}_n{args.sample}_{args.seed}.json"
        path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=1), flush=True)


if __name__ == "__main__":
    main()
