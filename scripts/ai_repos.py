"""Decide which of an account's repositories are about AI.

ai_topics.csv holds the topic labels. Rows marked gonzalez2020 are the list
published with Gonzalez, Zimmermann and Nagappan (MSR 2020), CC BY 4.0,
https://doi.org/10.5281/zenodo.3722449. OECD.AI follows their approach. Rows
marked added2026 are our additions, mostly for work on language models.

Only counts leave this module; repository names are never requested.
"""
import csv
import re
from pathlib import Path

FIELDS = """commitContributionsByRepository(maxRepositories: 100) {
  contributions { totalCount }
  repository { isPrivate description repositoryTopics(first: 20) { nodes { topic { name } } } }
}"""

with open(Path(__file__).with_name("ai_topics.csv"), encoding="utf-8-sig", newline="") as f:
    _rows = list(csv.DictReader(f))
PUBLISHED = {r["topic"] for r in _rows if r["source"] == "gonzalez2020"}
# jupyter-notebook is a tool used far beyond AI, so the updated list leaves it out.
UPDATED = {r["topic"] for r in _rows} - {"jupyter-notebook"}

PHRASES = re.compile(r"\b(machine[- ]learning|deep[- ]learning|artificial intelligence|"
                     r"neural net(work)?s?|large language models?|llms?|generative ai|"
                     r"computer vision|natural language processing)\b", re.IGNORECASE)
SHORT = re.compile(r"\bAI\b")  # capitals only: "ai" is a word in some languages

# labelled: committed to any repository that has topic labels (how much we can see)
MEASURES = ("labelled", "ai_published", "ai_updated", "ai_updated_10", "ai_text")


def classify(repos):
    """One account's commits by repository.

    Returns {measure: bool}, the AI topics seen, and one example repository per
    kind (the one with most commits): found by label, or by description only.
    """
    commits = dict.fromkeys(MEASURES, 0)
    topics_seen = set()
    best = {"label": (0, None, None), "text_only": (0, None, None)}
    for entry in repos or []:
        repo = entry.get("repository")
        if not repo or repo.get("isPrivate"):
            continue
        n = entry["contributions"]["totalCount"]
        topics = {x["topic"]["name"] for x in repo["repositoryTopics"]["nodes"]}
        text = repo.get("description") or ""
        if topics:
            commits["labelled"] += n
        if topics & PUBLISHED:
            commits["ai_published"] += n
        if topics & UPDATED:
            commits["ai_updated"] += n
            commits["ai_updated_10"] += n
            topics_seen |= topics & UPDATED
        by_text = bool(PHRASES.search(text) or SHORT.search(text))
        if topics & UPDATED or by_text:
            commits["ai_text"] += n
        kind = "label" if topics & UPDATED else "text_only" if by_text else None
        if kind and n >= best[kind][0]:
            best[kind] = (n, text, ", ".join(sorted(topics & UPDATED)))
    need = {m: 10 if m == "ai_updated_10" else 1 for m in MEASURES}
    examples = {k: v[1:] for k, v in best.items() if v[1] is not None or v[0]}
    return {m: commits[m] >= need[m] for m in MEASURES}, topics_seen, examples
