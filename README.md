# github-city-activity

Estimate how many people are active on GitHub in a place (city or country) in a given year, from GitHub's
public GraphQL API alone. Built as a possible indicator of software-development skills for city indices.

## Method

1. Count the user accounts whose profile location matches a search spelling (e.g. `berlin`) and that were
   created before the end of the year. GitHub lists at most 1,000 results per search, so the creation
   dates are split into windows of at most 1,000 accounts.
2. Draw a uniform random sample across all windows.
3. Drop sampled accounts whose location is a namesake (e.g. "New Berlin") or was already covered by an
   earlier spelling.
4. Ask for each valid account's public contributions in the year (commits, issues, pull requests, reviews,
   new repositories).
5. **Active developers** = accounts found x share of the sample that is valid and has 10+ public
   contributions. Margins are binomial sampling error (95%).

Optional: `--ai` counts active developers who commit to repositories about AI (topic labels from
Gonzalez et al. 2020, CC BY 4.0, plus our additions, and repository descriptions); `--private` adds the
private contributions people choose to show on their profile as a sensitivity check.

Logins and profile locations are held in memory only. Output files contain totals.

## Use

```
python scripts/github_city_activity.py --queries queries/example_queries.csv --sample 200 --cities Nairobi
```

Put a GitHub token (no scopes needed) as `GITHUB_TOKEN=...` in a `.env` file in the project root (see
`.env.example`). Query files have the columns `city,order,term,exclude`; `exclude` is a `|`-separated list
of namesake texts. See `queries/example_queries.csv`. Python 3.9+, standard library only.

## Results so far (pilot, 2025)

Checked on eight countries of 5-6 million people (Uruguay, Costa Rica, Croatia, New Zealand, Ireland,
Norway, Denmark, Finland), against GitHub Innovation Graph pushes and OECD.AI:

- Ranking agrees with Innovation Graph pushes (Spearman 0.95 for IP-based, 1.00 for profile-based
  pushes); pushes per developer vary 1.3 times across the eight. Margins are about ±12-15%, so close
  neighbours (Norway, Denmark, Finland) cannot be told apart.
- Sampling did better than a plain count of profiles (Spearman 0.81, mean share error 14%).
- Public work only: private contributions people show on their profiles raise active developers by 25-47%
  in every country, but country shares move by at most 0.9 points. Public counts suffice for a ranking.
- AI developers: 2.4-6.5% of active developers by topic labels, 5-17% when descriptions count too. A manual
  read of 201 matches found about 5-6% clear false matches and 11-15% vague ones.
- Commit totals are noisy (about ±30% with 1,000 accounts; one account can hold 25%); counting people is
  steadier than counting commits.

Limits: only users who state a location are found; namesakes can slip through; work in private
repositories and on other platforms is not seen. Read it as a comparison between places, not a full
count. City-level validation is still to do. See `docs/methodology_note.md`.

## Licence

Code: MIT. Documentation and results: CC BY 4.0. See `LICENSE`.
