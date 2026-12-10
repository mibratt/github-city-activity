"""Do the top accounts (by repositories or followers) stand in for all accounts?

For each city and year: a random sample of the accounts that existed at the end of
that year (same method as github_city_activity.py), with each account's public
commit contributions in the year. Repository and follower counts are today's
values, which is also what a search would rank by. Only summaries are saved.

    python scripts/check_top_accounts.py
"""
import argparse
import json
import random
import statistics
from datetime import datetime, timezone

import github_city_activity as g

BATCH = 10
TOPS = (0.01, 0.05, 0.10)
RULES = ("repos", "repos_with_forks", "followers")
BOOTSTRAP = 1000
FOLDER = g.ROOT / "data" / "pilot"


def details_query(n):
    args = ", ".join(f"$l{i}: String!" for i in range(n))
    repos = "repositories(ownerAffiliations: OWNER, privacy: PUBLIC"
    fields = "\n".join(
        f"""u{i}: user(login: $l{i}) {{ followers {{ totalCount }}
          own: {repos}, isFork: false) {{ totalCount }}
          all: {repos}) {{ totalCount }}
          contributionsCollection(from: $from, to: $to) {{ totalCommitContributions }} }}"""
        for i in range(n))
    return f"query({args}, $from: DateTime!, $to: DateTime!) {{ {fields} {g.RATE} }}"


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
                print(f"  one account skipped: {e}", flush=True)
                i += 1
            else:
                size = max(size // 2, 1)
                print(f"  request too large; batch size now {size}", flush=True)
            continue
        for j in range(len(batch)):
            u = data.get(f"u{j}")
            if u:
                out.append({"commits": u["contributionsCollection"]["totalCommitContributions"],
                            "repos": u["own"]["totalCount"],
                            "repos_with_forks": u["all"]["totalCount"],
                            "followers": u["followers"]["totalCount"]})
        i += len(batch)
    return out


def ranks(values):
    """Average ranks, ties shared."""
    order = sorted(range(len(values)), key=values.__getitem__)
    out, i = [0.0] * len(values), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            out[k] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(x, y):
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return round(statistics.correlation(ranks(x), ranks(y)), 3)


def top_commits(rows, rule, share):
    """Commits of the top `share` of accounts; a tie at the cut counts pro rata."""
    wanted = max(round(share * len(rows)), 1)
    ordered = sorted(rows, key=lambda r: r[rule], reverse=True)
    cut = ordered[wanted - 1][rule]
    above = [r["commits"] for r in ordered if r[rule] > cut]
    tied = [r["commits"] for r in ordered if r[rule] == cut]
    return sum(above) + sum(tied) * (wanted - len(above)) / len(tied)


def totals(rows):
    """Sample commit sums: all accounts, and each top group."""
    out = {"all": sum(r["commits"] for r in rows)}
    for rule in RULES + ("commits",):
        for share in TOPS:
            out[f"{rule}_{share}"] = top_commits(rows, rule, share)
    return out


def summarise(rows, found, sampled, seed):
    """`sampled` includes namesake accounts, which add nothing to the city."""
    point = totals(rows)
    scale = found / sampled
    rng = random.Random(seed)
    padded = rows + [dict.fromkeys(("commits",) + RULES, 0)] * (sampled - len(rows))
    boot = []
    for _ in range(BOOTSTRAP):
        draw = rng.choices(padded, k=sampled)
        boot.append({k: round(v * scale) for k, v in totals(draw).items()})
    committing = [r for r in rows if r["commits"] > 0]
    return {
        "accounts_found": found, "sampled": sampled, "valid": len(rows),
        "share_with_commits": round(len(committing) / sampled, 4),
        "sample_commits": point["all"],
        "largest_account_share": round(max(r["commits"] for r in rows) / point["all"], 4),
        "spearman_all": {rule: spearman([r[rule] for r in rows],
                                        [r["commits"] for r in rows]) for rule in RULES},
        "spearman_committing": {rule: spearman([r[rule] for r in committing],
                                               [r["commits"] for r in committing])
                                for rule in RULES},
        "city_commits": {k: round(v * scale) for k, v in point.items()},
        "bootstrap": {k: [b[k] for b in boot] for k in point},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cities", nargs="+", default=["Nairobi", "Berlin"])
    parser.add_argument("--years", nargs="+", type=int, default=[2018, 2025])
    parser.add_argument("--sample", type=int, default=1000)
    parser.add_argument("--seed", default="top")
    parser.add_argument("--queries", default="city_queries.csv", help="file in queries/")
    args = parser.parse_args()
    queries = g.load_queries(g.ROOT / "queries" / args.queries)
    FOLDER.mkdir(parents=True, exist_ok=True)
    gh = g.GitHub(g.read_token())
    for year in args.years:
        end = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        for city in args.cities:
            if len(queries[city]) != 1:
                raise SystemExit(f"{city}: only cities with one spelling are supported")
            path = FOLDER / f"top_accounts_{city}_{year}_n{args.sample}_{args.seed}.json"
            if path.exists():
                print(f"{city} {year}: already done", flush=True)
                continue
            term, excludes = queries[city][0]
            print(city, year, flush=True)
            wins = g.windows(gh, term, g.FIRST_ACCOUNT, end)
            found = sum(w[2] for w in wins)
            seed = f"{args.seed}-{city}-{year}"
            accounts = g.sample_accounts(gh, term, wins, args.sample, random.Random(seed))
            logins = [a for a, loc in accounts if g.is_valid(loc, term, [], excludes)]
            print(f"  {found:,} accounts; {len(logins)} sampled; fetching details", flush=True)
            rows = details(gh, logins, year)
            sampled = len(accounts) - (len(logins) - len(rows))
            result = summarise(rows, found, sampled, seed)
            path.write_text(json.dumps(result), encoding="utf-8")
            print(json.dumps({k: v for k, v in result.items() if k != "bootstrap"}),
                  flush=True)
    print("Done", flush=True)


if __name__ == "__main__":
    main()
