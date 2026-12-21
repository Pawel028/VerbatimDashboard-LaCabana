"""Find staff members named in Google reviews.

Names come from staff_roster.csv (one row per person: spelling variants in `aliases`,
separated by |). Edit that file to add new staff or spellings; the dashboard picks the
change up on its next start. `python -m lacabana.staff` lists capitalised words that
look like names near staff words and are not in the roster yet.
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass

import pandas as pd

from . import config, nlp

ROSTER_PATH = config.ROOT / "staff_roster.csv"
_SENTENCE_RE = re.compile(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bMrs\.)\s+|\n+|\s*\|\s*")


@dataclass
class Person:
    name: str
    team: str
    pattern: re.Pattern
    ignore: re.Pattern | None


def roster() -> list[Person]:
    if not ROSTER_PATH.exists():
        return []
    people = []
    with open(ROSTER_PATH, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            aliases = [a.strip() for a in (row.get("aliases") or row["name"]).split("|") if a.strip()]
            if not aliases:
                continue
            alt = "|".join(r"\s+".join(map(re.escape, a.split())) for a in sorted(aliases, key=len, reverse=True))
            flags = 0 if (row.get("match_case") or "").strip().lower() in ("yes", "y", "true", "1") else re.I
            ign = (row.get("ignore") or "").strip()
            people.append(Person(row["name"].strip(), (row.get("team") or "Other").strip() or "Other",
                                 re.compile(rf"\b(?:{alt})\b", flags), re.compile(ign, re.I) if ign else None))
    return people


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(text) if s and s.strip()]


_EXCEPT_RE = re.compile(r"\b(?:except|excluding|other than|apart from|besides)\s+(?:(?:mr|ms|mrs|miss|chef)\.?\s+)?$", re.I)


def tone(text: str, pattern: re.Pattern, rating) -> str:
    """Praised / Neutral / Criticised, from the clauses that name the person.
    "everyone except X" counts as criticism of X. In a 1-2 star review any critical clause
    about them counts as criticism; when the clauses carry no opinion words, the star rating decides."""
    low = rating == rating and rating is not None and rating <= 2
    scores = []
    for c in nlp.clauses(text):
        m = pattern.search(c)
        if not m:
            continue
        if _EXCEPT_RE.search(c[:m.start()]):
            return "Criticised"
        scores.append(nlp.sentiment(c))
    scores = scores or [0.0]
    if low and min(scores) <= -0.15:
        return "Criticised"
    s = sum(scores) / len(scores)
    if s >= 0.15:
        return "Praised"
    if s <= -0.15:
        return "Criticised"
    if rating == rating and rating is not None:
        return "Praised" if rating >= 4 else ("Criticised" if low else "Neutral")
    return "Neutral"


def find_mentions(reviews: pd.DataFrame) -> pd.DataFrame:
    """One row per (review, staff member) for reviews that name someone from the roster."""
    people = roster()
    cols = ["id", "platform", "staff", "team", "date", "year", "rating", "tone", "snippet", "others"]
    rows = []
    for r in reviews[["id", "platform", "date", "year", "rating", "text"]].itertuples(index=False):
        found = []
        for p in people:
            text = p.ignore.sub(" ", r.text) if p.ignore else r.text
            if not p.pattern.search(text):
                continue
            sents = [s for s in _sentences(text) if p.pattern.search(s)] or [text]
            found.append((p, sents))
        for p, sents in found:
            rows.append((r.id, r.platform, p.name, p.team, r.date, r.year, r.rating, tone(text, p.pattern, r.rating), " … ".join(sents),
                         len(found) - 1))
    return pd.DataFrame(rows, columns=cols)


_STAFF_WORDS = re.compile(r"staff|service|thank|chef|manager|captain|waiter|bartender|reception|front|"
                          r"special|mention|kudos|shout|helpful|polite|team|mr\b|ms\b|sir\b|mam\b", re.I)


def candidates(texts, min_count: int = 2) -> list[tuple[str, int, str]]:
    """Capitalised words near staff words that the roster doesn't cover (for review by a person).
    Ordinary words are dropped when they appear in lower case at least as often."""
    people = roster()
    texts = list(texts)
    lower = Counter(w for t in texts for w in re.findall(r"\b[a-z]{3,}\b", t))
    seen, example = Counter(), {}
    for t in texts:
        for m in re.finditer(r"(?<=[a-z,.] )([A-Z][a-z]{2,})\b", t):
            w = m.group(1)
            win = t[max(0, m.start() - 60):m.end() + 60]
            if not _STAFF_WORDS.search(win) or any(p.pattern.search(w) for p in people):
                continue
            seen[w] += 1
            example.setdefault(w, win.replace("\n", " "))
    return [(w, n, example[w]) for w, n in seen.most_common() if n >= min_count and lower[w.lower()] < n]


if __name__ == "__main__":
    from .data import load
    v = load().verbatims
    g = v[(v.platform == "Google") & v.has_text]
    print("Words that may be staff names (not in staff_roster.csv). Many are just ordinary words:\n")
    for w, n, ex in candidates(g.text)[:80]:
        print(f"{n:>3}  {w:<14} …{ex}…")
