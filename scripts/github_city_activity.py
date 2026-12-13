"""Pilot: estimate the number of active GitHub developers per city for one year.

Source: GitHub's GraphQL API only.

Method, per city and spelling in queries/city_queries.csv:
  1. Count the user accounts whose profile location matches the spelling and that
     were created before the end of the target year.
  2. Split the creation dates into windows of at most 1,000 accounts (the most a
     search can list) and draw a uniform random sample across all windows.
  3. Drop sampled accounts whose location is a namesake (exclude terms) or was
     already covered by an earlier spelling. They count as "not valid".
  4. Ask for each valid account's public contributions in the target year.
  5. Active developers = accounts found x share of the sample valid and active.

Logins and profile locations are held in memory only. The output files contain
totals, plus rejected location texts seen at least MIN_REJECTED times.

Run from the project root:
    python scripts/github_city_activity.py --sample 50 --cities Nairobi
    python scripts/github_city_activity.py

With --ai, each account's repositories are also checked (see ai_repos.py).

The token is read from the GITHUB_TOKEN environment variable or from the
GITHUB_TOKEN line of .env in the project root. It is never printed.
"""
import argparse
import collections
import csv
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ai_repos

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
API = "https://api.github.com/graphql"

FIRST_ACCOUNT = datetime(2007, 10, 1, tzinfo=timezone.utc)
SEARCH_CAP = 1000        # most results one search can list
PAGE = 100
BATCH = 20               # users per contributions request; halved on trouble
THRESHOLDS = (1, 10, 50)  # "active" = at least this many public contributions
MAIN_THRESHOLD = 10
MIN_REJECTED = 5
PAUSE = 0.75             # seconds between requests (secondary rate limit)

RATE = "rateLimit { cost remaining resetAt }"
COUNT_QUERY = "query($q: String!) { search(query: $q, type: USER) { userCount } %s }" % RATE
LIST_QUERY = """query($q: String!, $after: String) {
  search(query: $q, type: USER, first: %d, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on User { login location } }
  }
  %s
}""" % (PAGE, RATE)


class QueryTooLarge(Exception):
    """GitHub timed out or ran out of resources; ask for less."""


def read_token():
    token = os.environ.get("GITHUB_TOKEN")
    env = ROOT / ".env"
    if not token and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.replace("export ", "").strip() == "GITHUB_TOKEN":
                token = value.strip().strip("'\"")
    if not token:
        sys.exit("No GITHUB_TOKEN in the environment or in .env")
    return token


class GitHub:
    def __init__(self, token):
        self._token = token
        self.requests = 0
        self.points = 0

    def _post(self, body):
        """Send one request. Returns (status, headers, text). Replaced in tests."""
        req = urllib.request.Request(API, data=body, headers={
            "Authorization": f"bearer {self._token}",
            "Content-Type": "application/json",
            "User-Agent": "city-activity-pilot",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.headers, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode("utf-8", "replace")

    def query(self, query, variables):
        body = json.dumps({"query": query, "variables": variables}).encode()
        for attempt in range(8):
            time.sleep(PAUSE)
            self.requests += 1
            try:
                status, headers, text = self._post(body)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                print(f"  connection problem ({e}); retrying")
                time.sleep(2 ** attempt)
                continue
            if status == 401:
                sys.exit("GitHub rejected the token (401)")
            if status in (502, 504):
                raise QueryTooLarge(f"HTTP {status}")
            limited = status in (403, 429)
            payload = None
            if status == 200:
                payload = json.loads(text)
                errors = payload.get("errors") or []
                kinds = {e.get("type") for e in errors}
                limited = "RATE_LIMITED" in kinds
            if limited:
                self._wait(headers, attempt)
                continue
            if status != 200:
                print(f"  HTTP {status}; retrying")
                time.sleep(2 ** attempt)
                continue
            if kinds & {"RESOURCE_LIMITS_EXCEEDED", "MAX_NODE_LIMIT_EXCEEDED"} or any(
                    "timeout" in e.get("message", "").lower() for e in errors):
                raise QueryTooLarge(errors[0].get("message", "resource limit"))
            # NOT_FOUND: an account removed since the search; its entry is null.
            other = [e for e in errors if e.get("type") != "NOT_FOUND"]
            if other or not payload.get("data"):
                message = (other or errors or [{}])[0].get("message", "no data")
                print(f"  GraphQL error: {message}; retrying")
                time.sleep(2 ** attempt)
                continue
            data = payload["data"]
            rate = data.get("rateLimit") or {}
            self.points += rate.get("cost", 0)
            if rate.get("remaining", 100) < 20:
                reset = datetime.fromisoformat(rate["resetAt"].replace("Z", "+00:00"))
                wait = max((reset - datetime.now(timezone.utc)).total_seconds(), 0) + 5
                print(f"  hourly limit nearly used; sleeping {wait:.0f}s")
                time.sleep(wait)
            return data
        raise RuntimeError("GitHub request failed 8 times")

    def query_retrying(self, query, variables, tries=6):
        """Like query, for searches: a 502/504 on a search is a timeout, not a size problem,
        so wait and try again instead of giving up."""
        for attempt in range(tries):
            try:
                return self.query(query, variables)
            except QueryTooLarge as e:
                if attempt == tries - 1:
                    raise
                print(f"  search timed out ({e}); retrying")
                time.sleep(30 * (attempt + 1))

    def _wait(self, headers, attempt):
        retry = headers.get("retry-after")
        if retry:
            wait = int(retry) + 1
        elif headers.get("x-ratelimit-remaining") == "0":
            wait = max(int(headers.get("x-ratelimit-reset", 0)) - time.time(), 0) + 5
        else:
            wait = 60 * 2 ** min(attempt, 4)
        print(f"  rate limited; sleeping {wait:.0f}s")
        time.sleep(wait)


def normalise(text):
    """Lower case, accents removed, single spaces."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.lower().split())


def contains(text, term):
    """Is term in text? Whole words only for short plain terms ("us", "tx", "usa"),
    so that "us" does not match "russia"; longer or non-Latin terms match anywhere."""
    if len(term) <= 3 and term.isascii() and term.isalnum():
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) is not None
    return term in text


def is_valid(location, term, earlier, excludes):
    """Does this account belong to this spelling, counted only once per city?"""
    loc = normalise(location)
    if not contains(loc, normalise(term)):
        return False
    if any(contains(loc, normalise(t)) for t in excludes):
        return False
    # GitHub search is accent-sensitive ("reykjavik" does not find "Reykjavík"),
    # so an earlier spelling only covers this account if it matches with accents.
    exact = unicodedata.normalize("NFC", location or "").lower()
    return not any(contains(exact, unicodedata.normalize("NFC", t).lower()) for t in earlier)


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def search_text(term, start, end):
    return (f'location:"{term}" type:user created:{stamp(start)}..{stamp(end)} '
            "sort:joined-asc")


def windows(gh, term, start, end, count=None):
    """Split [start, end] into windows of at most SEARCH_CAP accounts."""
    if count is None:
        count = gh.query_retrying(COUNT_QUERY,
                                  {"q": search_text(term, start, end)})["search"]["userCount"]
    if count == 0:
        return []
    if count <= SEARCH_CAP:
        return [(start, end, count)]
    if end - start < timedelta(seconds=2):
        print(f"  warning: {count} accounts within a second; only {SEARCH_CAP} reachable")
        return [(start, end, SEARCH_CAP)]
    middle = start + timedelta(seconds=int((end - start).total_seconds() // 2))
    return (windows(gh, term, start, middle)
            + windows(gh, term, middle + timedelta(seconds=1), end))


def sample_accounts(gh, term, wins, n, rng):
    """Uniform random sample of (login, location) across all windows."""
    total = sum(w[2] for w in wins)
    picks = sorted(rng.sample(range(total), min(n, total)))
    out, offset, i = [], 0, 0
    for start, end, count in wins:
        wanted = set()
        while i < len(picks) and picks[i] < offset + count:
            wanted.add(picks[i] - offset)
            i += 1
        offset += count
        if not wanted:
            continue
        position, after, last = 0, None, max(wanted)
        while position <= last:
            page = gh.query_retrying(LIST_QUERY, {"q": search_text(term, start, end),
                                                  "after": after})["search"]
            for node in page["nodes"]:
                if position in wanted and node and node.get("login"):
                    out.append((node["login"], node.get("location")))
                position += 1
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
    return out


def contributions_query(n, ai=False, private=False):
    args = ", ".join(f"$l{i}: String!" for i in range(n))
    fields = "\n".join(
        f"""u{i}: user(login: $l{i}) {{ contributionsCollection(from: $from, to: $to) {{
          totalCommitContributions totalIssueContributions totalPullRequestContributions
          totalPullRequestReviewContributions totalRepositoryContributions
          {ai_repos.FIELDS if ai else ""}
          {"restrictedContributionsCount" if private else ""} }} }}"""
        for i in range(n))
    return f"query({args}, $from: DateTime!, $to: DateTime!) {{ {fields} {RATE} }}"


def contributions(gh, logins, year, repos=None, hidden=None):
    """Public contributions in the year, one number per account still existing.

    Pass a list as repos to also collect each account's commits by repository,
    and a list as hidden to collect its private contribution count (shown only
    by people who chose to), in the same order as the numbers returned.
    """
    out, i, size = [], 0, BATCH
    while i < len(logins):
        batch = logins[i:i + size]
        variables = {f"l{j}": login for j, login in enumerate(batch)}
        variables["from"] = f"{year}-01-01T00:00:00Z"
        variables["to"] = f"{year}-12-31T23:59:59Z"
        try:
            data = gh.query(contributions_query(len(batch), repos is not None,
                                                      hidden is not None), variables)
        except QueryTooLarge as e:
            if size == 1:
                print(f"  one account skipped: {e}")
                i += 1
            else:
                size = max(size // 2, 1)
                print(f"  request too large; batch size now {size}")
            continue
        for j in range(len(batch)):
            user = data.get(f"u{j}")
            if user:
                totals = dict(user["contributionsCollection"])
                by_repo = totals.pop("commitContributionsByRepository", None)
                private = totals.pop("restrictedContributionsCount", 0)
                if repos is not None:
                    repos.append(by_repo)
                if hidden is not None:
                    hidden.append(private or 0)
                out.append(sum(totals.values()))
        i += len(batch)
    return out


class TimeUp(Exception):
    """--max-minutes reached: stop between steps; a rerun carries on from the checkpoint."""


class Checkpoint:
    """Saves each finished step (window counts, one spelling's sample) as it completes,
    so a run that stops can be repeated without redoing finished work. One JSON line
    per step. Totals only: no logins, locations of single accounts are never written.
    A saved spelling is reused only if its settings (excludes, sample size, earlier
    spellings) are unchanged. Rejected locations are saved only when a spelling rejects
    them at least MIN_REJECTED times, as in the results files (so single profiles
    never reach the disk)."""

    def __init__(self, path):
        self.path, self.saved = path, {}
        if path is not None and path.exists():
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue  # half-written last line from an interrupted run
                    self.saved[(row["city"], row["stage"], row["term"])] = row

    def get(self, city, stage, term, sig=None):
        row = self.saved.get((city, stage, term))
        return row if row and row.get("sig") == sig else None

    def put(self, city, stage, term, sig=None, **data):
        row = {"city": city, "stage": stage, "term": term, "sig": sig, **data}
        self.saved[(city, stage, term)] = row
        if self.path is not None:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _when(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def run_city(gh, city, spellings, year, sample, seed, ai=False, private=False, review=None,
             ckpt=None, deadline=None, min_sample=50):
    ckpt = ckpt or Checkpoint(None)

    def check_time():
        if deadline and time.time() > deadline:
            raise TimeUp
    t0, req0, pts0 = time.time(), gh.requests, gh.points
    end = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    parts = []
    for term, excludes in spellings:
        row = ckpt.get(city, "windows", term)
        if row:
            wins = [(_when(a), _when(b), n) for a, b, n in row["windows"]]
            print(f"  {term}: {sum(w[2] for w in wins):,} accounts in {len(wins)} windows (saved)")
        else:
            check_time()
            wins = windows(gh, term, FIRST_ACCOUNT, end)
            ckpt.put(city, "windows", term,
                     windows=[[stamp(a), stamp(b), n] for a, b, n in wins])
            print(f"  {term}: {sum(w[2] for w in wins):,} accounts in {len(wins)} windows")
        parts.append({"term": term, "excludes": excludes, "windows": wins,
                      "found": sum(w[2] for w in wins)})
    all_found = sum(p["found"] for p in parts)
    rejected = collections.Counter()
    earlier = []
    topics = collections.Counter()  # active developers per AI topic label
    for p in parts:
        # Sample in proportion to size, but give every spelling at least min_sample (default 50).
        n = max(round(sample * p["found"] / all_found), min_sample) if p["found"] else 0
        sig = [p["excludes"], n, list(earlier), seed, bool(ai), bool(private)]
        row = ckpt.get(city, "spelling", p["term"], sig)
        if row:
            p.update(sampled=row["sampled"], valid=row["valid"],
                     active={k: v for k, v in row["active"]})
            rejected.update(row["rejected"])
            topics.update(row["topics"])
            if review is not None:
                review.extend(row["review"])
            earlier.append(p["term"])
            print(f"  {p['term']}: sampled {p['sampled']}, valid {p['valid']}, "
                  f"active ({MAIN_THRESHOLD}+) {p['active'][MAIN_THRESHOLD]} (saved)")
            continue
        check_time()
        rej0, top0, rev0 = collections.Counter(rejected), collections.Counter(topics), \
            len(review) if review is not None else 0
        rng = random.Random(f"{seed}-{city}-{p['term']}-{year}")
        accounts = sample_accounts(gh, p["term"], p["windows"], n, rng) if n else []
        valid = []
        for login, location in accounts:
            if is_valid(location, p["term"], earlier, p["excludes"]):
                valid.append(login)
            else:
                rejected[normalise(location)] += 1
        repos = [] if ai else None
        hidden = [] if private else None
        values = contributions(gh, valid, year, repos, hidden)
        gone = len(valid) - len(values)
        # Accounts that vanished between search and lookup are left out of the sample.
        p.update(sampled=len(accounts) - gone, valid=len(values),
                 active={t: sum(v >= t for v in values) for t in THRESHOLDS})
        if ai:
            # AI developers are counted among active developers only.
            p["active"].update(dict.fromkeys(ai_repos.MEASURES, 0))
            for total, by_repo in zip(values, repos):
                if total >= MAIN_THRESHOLD:
                    flags, seen, examples = ai_repos.classify(by_repo)
                    kind = "label" if flags["ai_updated"] else "text_only"
                    if review is not None and flags["ai_text"] and kind in examples:
                        text, found = examples[kind]
                        review.append({"city": city, "found_by": kind, "topics": found,
                                       "description": (text or "")[:300]})
                    for measure, yes in flags.items():
                        p["active"][measure] += yes
                    topics.update(seen)
        if private:
            # People who show private work on their profile; their total includes it.
            for t in THRESHOLDS:
                p["active"][f"priv_{t}"] = sum(v + h >= t for v, h in zip(values, hidden))
            p["active"]["shows_private"] = sum(h > 0 for h in hidden)
        ckpt.put(city, "spelling", p["term"], sig, sampled=p["sampled"], valid=p["valid"],
                 active=[[k, v] for k, v in p["active"].items()],
                 rejected={k: v for k, v in (rejected - rej0).items() if v >= MIN_REJECTED},
                 topics=dict(topics - top0), review=[])
        earlier.append(p["term"])
        print(f"  {p['term']}: sampled {p['sampled']}, valid {p['valid']}, "
              f"active ({MAIN_THRESHOLD}+) {p['active'][MAIN_THRESHOLD]}")
    result = {"city": city, "year": year, **summarise(parts),
              "requests": gh.requests - req0, "points": gh.points - pts0,
              "minutes": round((time.time() - t0) / 60, 1)}
    variants = [{"city": city, "year": year, "term": p["term"], "found": p["found"],
                 "sampled": p["sampled"], "valid": p["valid"],
                 **{f"active_{t}": n for t, n in p["active"].items()}} for p in parts]
    common = [{"city": city, "location": loc, "times": k}
              for loc, k in rejected.most_common() if k >= MIN_REJECTED]
    labels = [{"city": city, "topic": t, "developers": k}
              for t, k in topics.most_common() if k >= MIN_REJECTED]
    return result, variants, common, labels, review


def summarise(parts):
    """City totals. Margins are approximate 95% sampling intervals."""
    used = [p for p in parts if p["sampled"]]
    out = {"accounts_found": sum(p["found"] for p in parts),
           "sampled": sum(p["sampled"] for p in used),
           "located_est": round(sum(p["found"] * p["valid"] / p["sampled"] for p in used))}
    for t in parts[0]["active"]:
        estimate, variance = 0.0, 0.0
        for p in used:
            n, found = p["sampled"], p["found"]
            share = p["active"][t] / n
            estimate += found * share
            if n > 1:
                correction = max(1 - n / found, 0)  # nothing to add if all were sampled
                variance += found ** 2 * share * (1 - share) / (n - 1) * correction
        out[f"active_{t}"] = round(estimate)
        out[f"active_{t}_margin"] = round(1.96 * math.sqrt(variance))
    return out


def append_csv(path, rows):
    if not rows:
        return
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        if new:
            writer.writeheader()
        writer.writerows(rows)


def load_queries(path):
    cities = collections.defaultdict(list)
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in sorted(csv.DictReader(f), key=lambda r: (r["city"], int(r["order"]))):
            excludes = [x for x in (r["exclude"] or "").split("|") if x]
            cities[r["city"]].append((r["term"], excludes))
    return cities


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--sample", type=int, default=2000, help="accounts per city")
    parser.add_argument("--cities", nargs="*", help="default: all in the query file")
    parser.add_argument("--queries", type=Path, default=ROOT / "queries" / "city_queries.csv")
    parser.add_argument("--seed", default="1")
    parser.add_argument("--min-sample", type=int, default=50,
                        help="fewest accounts sampled per spelling (default 50; with many spellings "
                             "this, not --sample, decides the total)")
    parser.add_argument("--private", action="store_true",
                        help="also count the private contributions people show on their profile")
    parser.add_argument("--review", action="store_true",
                        help="with --ai: write matched repository descriptions for a manual check "
                             "(public text only, no names; delete the file afterwards)")
    parser.add_argument("--max-minutes", type=float,
                        help="stop cleanly after this many minutes (between steps); rerun the same "
                             "command to continue from the checkpoint")
    parser.add_argument("--ai", action="store_true",
                        help="also count active developers committing to AI repositories")
    args = parser.parse_args()

    queries = load_queries(args.queries)
    wanted = args.cities or list(queries)
    unknown = [c for c in wanted if c not in queries]
    if unknown:
        sys.exit(f"Not in {args.queries.name}: {', '.join(unknown)}")

    # Output is data: it belongs under data/, which git ignores.
    folder = ROOT / "data" / "pilot"
    folder.mkdir(parents=True, exist_ok=True)
    tag = f"{args.year}_n{args.sample}_seed{args.seed}" + ("_ai" if args.ai else "") + ("_private" if args.private else "") \
        + (f"_min{args.min_sample}" if args.min_sample != 50 else "")
    results = folder / f"city_activity_{tag}.csv"
    done = set()
    if results.exists():
        with open(results, encoding="utf-8-sig", newline="") as f:
            done = {r["city"] for r in csv.DictReader(f)}

    # No checkpoint with --review: it would keep repository descriptions on disk.
    ckpt = Checkpoint(None if args.review else folder / f"checkpoint_{tag}.jsonl")
    deadline = time.time() + args.max_minutes * 60 if args.max_minutes else None
    gh = GitHub(read_token())
    for city in wanted:
        if city in done:
            print(f"{city}: already in {results.name}, skipped")
            continue
        print(city)
        try:
            result, variants, rejected, labels, review = run_city(
                gh, city, queries[city], args.year, args.sample, args.seed, args.ai,
                args.private, [] if args.review else None, ckpt, deadline, args.min_sample)
        except TimeUp:
            print(f"Stopped after {args.max_minutes:g} minutes at {city}; progress is saved. "
                  "Run the same command again to continue.")
            return
        run = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        append_csv(folder / f"variants_{tag}.csv", [{**v, "run_date": run} for v in variants])
        append_csv(folder / f"rejected_locations_{tag}.csv", rejected)
        append_csv(folder / f"ai_topic_counts_{tag}.csv", labels)
        append_csv(folder / f"ai_description_review_{tag}.csv", review)
        append_csv(results, [{**result, "run_date": run}])  # last: marks the city done
        print(f"  active developers ({MAIN_THRESHOLD}+): "
              f"{result[f'active_{MAIN_THRESHOLD}']:,} "
              f"± {result[f'active_{MAIN_THRESHOLD}_margin']:,}; "
              f"{result['minutes']} min, {result['points']} points")
        if args.private:
            for k in ("priv_10", "shows_private"):
                print(f"    {k}: {result[f'active_{k}']:,} ± {result[f'active_{k}_margin']:,}")
        if args.ai:
            for m in ai_repos.MEASURES:
                print(f"    {m}: {result[f'active_{m}']:,} ± {result[f'active_{m}_margin']:,}")
    print(f"Results in {folder}")


if __name__ == "__main__":
    main()
