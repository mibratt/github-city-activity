# Results

## economies_2025.csv

Estimates at **country level** for 17 economies, calendar year 2025: the United States, China (mainland,
without Hong Kong, Macau and Taiwan), Singapore, Finland, Norway, Denmark, Ireland, New Zealand, Hong Kong,
Costa Rica, Uruguay, Croatia, Luxembourg, Iceland, Qatar, Malta and Kuwait. Made with
`python scripts/github_city_activity.py --ai`. Every number is an estimate from a random sample of accounts,
rounded to whole people. The settings differ between rows (see `sample_setting` and `min_per_spelling`), so
compare the margins, not only the estimates.

| Column | Meaning |
|---|---|
| `country` | Place searched (by the location in account profiles). |
| `year` | Calendar year of the contributions. |
| `sampled` | Accounts drawn at random and looked up. Larger than `sample_setting` when a place has many search spellings (see `min_per_spelling`). |
| `sample_setting` | The `--sample` setting of the run: accounts to sample, divided between the search spellings in proportion to the accounts each one lists. |
| `min_per_spelling` | The `--min-sample` setting of the run: fewest accounts drawn for any one spelling (default 50). With many spellings this, not `sample_setting`, decides `sampled`. |
| `active_10` | Estimated **active developers**: accounts in the place with 10 or more public contributions (commits, pull requests, reviews, issues, new repositories) in the year. |
| `active_10_margin` | 95% margin of error for `active_10` (plus or minus, in people). Sampling error only. |
| `active_ai_published` | Active developers who committed to at least one repository carrying a topic label from the published list of AI labels (Gonzalez et al. 2020). The narrowest AI measure. |
| `active_ai_updated` | Same, with our additional AI labels added to the published list. |
| `active_ai_text` | Same as `active_ai_updated`, and also counts repositories whose **description** mentions AI (e.g. "machine learning", "LLM", "neural network", "AI"). The widest AI measure; a manual read found about 5-6% clear false matches and 11-15% vague ones. |

The three AI columns count people already in `active_10`, so they are not additive. Divide by `active_10`
for the AI share. Their margins are wider than `active_10_margin` (see `docs/methodology_note.md` and the
README for limits). The margins cover sampling error only, not namesakes, people without a stated location or
private work. Read the numbers as a comparison between places, not a full count.

## shares_2025.csv

Each economy's **share of the total of the 17 economies**, in percent, for our estimates and for two outside
sources. The same table is below. The shares add up to 100% in every column, so a column compares places
within the 17 and says nothing about the world.

| Column | Meaning |
|---|---|
| `active_developers_total_pct` | Share of `active_10` in `economies_2025.csv`. |
| `github_innovation_graph_ip_pct` | Share of git pushes in 2025, located by IP address, from the [GitHub Innovation Graph](https://innovationgraph.github.com/). |
| `active_developers_ai_pct` | Share of `active_ai_text` in `economies_2025.csv` (the widest AI measure). |
| `oecd_ai_pct` | Share of the "projects" value (fractional count of public AI projects by contributor country, all impact levels, 2025) from [OECD.AI](https://oecd.ai/). |

| Country | Active developers (total) | GitHub Innovation Graph (IP) | Active developers (AI) | OECD.AI |
|---|---:|---:|---:|---:|
| United States | 65.9% | 72.8% | 72.9% | 73.0% |
| China | 17.5% | 4.4% | 14.2% | 15.1% |
| Singapore | 2.8% | 5.1% | 3.3% | 3.0% |
| Finland | 2.3% | 1.9% | 1.4% | 1.3% |
| Norway | 2.2% | 2.0% | 1.2% | 1.2% |
| Denmark | 2.1% | 1.8% | 1.3% | 1.1% |
| Ireland | 2.0% | 1.4% | 2.0% | 1.8% |
| New Zealand | 1.4% | 1.1% | 0.9% | 0.9% |
| Hong Kong | 1.2% | 7.2% | 1.4% | 1.3% |
| Costa Rica | 0.7% | 0.6% | 0.4% | 0.4% |
| Uruguay | 0.6% | 0.4% | 0.2% | 0.2% |
| Croatia | 0.6% | 0.5% | 0.4% | 0.3% |
| Luxembourg | 0.2% | 0.2% | 0.2% | 0.2% |
| Iceland | 0.1% | 0.1% | 0.1% | 0.1% |
| Qatar | 0.1% | 0.1% | 0.1% | 0.2% |
| Malta | 0.1% | 0.1% | 0.1% | 0.1% |
| Kuwait | 0.1% | 0.1% | 0.1% | 0.1% |

How to read it:

- The AI column of ours and OECD.AI agree closely. Both place people by the location on their profile, so
  they are not fully independent checks.
- Innovation Graph pushes located by IP address are distorted for China (too low) and Hong Kong (too high),
  because of VPNs and unreliable access to GitHub. GitHub's own profile-based version of the pushes cuts Hong
  Kong by about 80% (see `supplementary_data/` in the Innovation Graph repository).
- Ours are estimates from samples (see the margins in `economies_2025.csv`); the two outside sources are
  complete counts by their own definitions. Small shares (0.1-0.2%) are not distinguishable from each other.
- Years and definitions differ: our people with 10+ public contributions in 2025, pushes in 2025, and
  OECD.AI's fractional project counts for 2025.
