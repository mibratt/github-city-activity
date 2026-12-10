"""Compare estimated active developers with GitHub Innovation Graph git pushes.

Reads the 2025 n=1000 results and the Innovation Graph CSVs under
data/. No requests to GitHub.

IP pushes: calendar 2025. Profile pushes: GitHub's VPN-adjusted figures for
Q3 2025 to Q2 2026, published only for leading economies.
"""
import csv
import statistics

import github_city_activity as g

DATA = g.ROOT / "data"
GROUPS = {
    "small economies": {"Singapore": "SG", "Hong Kong": "HK", "Luxembourg": "LU",
                        "Iceland": "IS", "Malta": "MT", "Qatar": "QA", "Kuwait": "KW"},
    "5-6 million": {"New Zealand": "NZ", "Ireland": "IE", "Uruguay": "UY", "Norway": "NO",
                    "Finland": "FI", "Costa Rica": "CR", "Denmark": "DK", "Croatia": "HR"},
}


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def spearman(x, y):
    rank = lambda v: [sorted(v).index(a) + 1 for a in v]
    return statistics.correlation(rank(x), rank(y))


def report(title, ours, bench):
    names = [c for c in ours if c in bench]
    if len(names) < 3:
        return
    x, y = [ours[c] for c in names], [bench[c] for c in names]
    ratio = [b / a for a, b in zip(x, y)]
    print(f"\n{title}: {len(names)} economies, Spearman {spearman(x, y):.2f}, "
          f"pushes per developer vary {max(ratio) / min(ratio):.1f} times")
    for c, a, b, r in sorted(zip(names, x, y, ratio), key=lambda t: -t[1]):
        print(f"  {c:<12} developers {a:>7,}  share {a / sum(x):6.1%}  "
              f"push share {b / sum(y):6.1%}  per developer {r:,.0f}")


def main():
    ours = {r["city"]: int(r["active_10"])
            for r in read(DATA / "pilot" / "city_activity_2025_n1000_seed1.csv")}
    ig = DATA / "innovationgraph"
    pushes = read(ig / "git_pushes.csv")
    by_profile = {r["classified_iso2_code"]: int(r["git_pushes"])
                  for r in read(ig / "pushes_by_profile_pc.csv")}
    by_profile.update({r["classified_iso2_code"]: int(r["pushes"])
                       for r in read(ig / "pushes_by_profile.csv")})
    for group, codes in GROUPS.items():
        mine = {c: ours[c] for c in codes if c in ours}
        ip = {c: sum(int(r["git_pushes"]) for r in pushes
                     if r["iso2_code"] == i and r["year"] == "2025")
              for c, i in codes.items()}
        profile = {c: by_profile[i] for c, i in codes.items() if i in by_profile}
        report(f"{group}, IP-based pushes", mine, ip)
        report(f"{group}, profile-based pushes", mine, profile)


if __name__ == "__main__":
    main()
