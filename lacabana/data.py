"""Load the La Cabana social comments workbook into tidy tables.

Tables returned by `load()`:
  verbatims  one row per guest voice (Google review or social comment)
  mentions   one row per (verbatim, theme) with the theme's polarity
  posts      one row per Instagram / Facebook post or reel with engagement
  staff      one row per (Google review, staff member named in it), see staff.py
"""
from __future__ import annotations

import pickle
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import config, nlp, staff as staff_mod

CACHE_VERSION = 5
RESORT_HANDLES = {"lacabanaresort", "la cabana beach and spa", "la cabana beach & spa"}


@dataclass
class Data:
    verbatims: pd.DataFrame
    mentions: pd.DataFrame
    posts: pd.DataFrame
    source: str
    built: str
    staff: pd.DataFrame | None = None


def _sheet(book: dict[str, pd.DataFrame], name: str) -> pd.DataFrame:
    for k, v in book.items():
        if k.strip().lower() == name.lower():
            return v.copy()
    return pd.DataFrame()


def _subratings(s) -> dict:
    out = {}
    if isinstance(s, str):
        for part in s.split(","):
            m = re.match(r"\s*([A-Za-z ]+):\s*(\d)", part)
            if m:
                out[m.group(1).strip()] = float(m.group(2))
    return out


def _details(s) -> dict:
    """'Rooms | Wow | Hotel highlights | Luxury, Quiet' -> {'Rooms': 'Wow', ...}."""
    if not isinstance(s, str):
        return {}
    parts = [p.strip() for p in s.split("|")]
    return {parts[i]: parts[i + 1] for i in range(0, len(parts) - 1, 2)}


def _clean_cat(s: pd.Series, allowed: list[str]) -> pd.Series:
    """Fix values cut short by the scrape ('Vaca' -> 'Vacation')."""
    def fix(v):
        if not isinstance(v, str):
            return None
        for a in allowed:
            if a.lower().startswith(v.strip().lower()):
                return a
        return v
    return s.map(fix)


def _google(book) -> pd.DataFrame:
    g = _sheet(book, "Google Reviews")
    if g.empty:
        return g
    sub = g["Sub-ratings"].map(_subratings)
    det = g["Other details"].map(_details)
    out = pd.DataFrame({
        "id": "GR-" + g["#"].astype(str),
        "platform": "Google",
        "date": pd.to_datetime(g["Approx date"], errors="coerce"),
        "text": g["Review text"].fillna("").astype(str),
        "rating": pd.to_numeric(g["Rating (of 5)"], errors="coerce"),
        "role": "Guest",
        "trip_type": _clean_cat(g["Trip type"], ["Vacation", "Business"]),
        "travel_group": _clean_cat(g["Travel group"], ["Family", "Friends", "Couple", "Solo"]),
        "local_guide": g["Local Guide"].eq("yes"),
        "owner_response": g["Owner response"].notna() & g["Owner response"].astype(str).str.strip().ne(""),
        "sub_rooms": sub.map(lambda d: d.get("Rooms")),
        "sub_service": sub.map(lambda d: d.get("Service")),
        "sub_location": sub.map(lambda d: d.get("Location")),
        "highlights": det.map(lambda d: [h.strip() for h in d.get("Hotel highlights", "").split(",") if h.strip()]),
        "likes": pd.to_numeric(g["Likes"], errors="coerce"),
        "intent": None,
        "post_key": None,
        "link": None,
    })
    return out


def _social_comments(book) -> pd.DataFrame:
    frames = []
    for sheet, key_col in (("Instagram Comments", "Reel key"), ("Instagram Comments 2018-26", "Post key")):
        s = _sheet(book, sheet)
        if s.empty:
            continue
        frames.append(pd.DataFrame({
            "platform": "Instagram",
            "post_key": s[key_col],
            "post_id": s.get("Reel ID", s.get("Post ID")).astype(str),
            "link": s.get("Reel link", s.get("Post link")),
            "author": s["Commenter"].astype(str),
            "date": pd.to_datetime(s["Comment date (IST)"], errors="coerce"),
            "text": s["Comment"].fillna("").astype(str),
            "role_raw": s["Commenter role"].astype(str),
            "intent_raw": s["Intent (rule-based)"],
        }))
    f = _sheet(book, "Facebook Comments")
    if not f.empty:
        frames.append(pd.DataFrame({
            "platform": "Facebook",
            "post_key": f["Reel key"],
            "post_id": f["Reel ID"].astype(str),
            "link": f["Reel link"],
            "author": f["Commenter"].astype(str),
            "date": pd.to_datetime(f["Comment date (IST)"], errors="coerce"),
            "text": f["Comment"].fillna("").astype(str),
            "role_raw": f["Commenter role"].astype(str),
            "intent_raw": f["Intent (rule-based)"],
        }))
    fp = _sheet(book, "Facebook Post Comments")
    if not fp.empty:
        frames.append(pd.DataFrame({
            "platform": "Facebook",
            "post_key": fp["Post key"],
            "post_id": fp["Post link"].astype(str),
            "link": fp["Post link"],
            "author": fp["Commenter"].astype(str),
            "date": pd.to_datetime(fp["Comment date (IST)"], errors="coerce"),
            "text": fp["Comment"].fillna("").astype(str),
            "role_raw": "",
            "intent_raw": None,
        }))
    if not frames:
        return pd.DataFrame()
    c = pd.concat(frames, ignore_index=True)
    # The same post shows up in several sheets (reels and feed): keep one copy of each comment.
    c["post_id"] = c["link"].astype(str).str.extract(r"/(?:reel|p|posts|videos)/([^/?]+)")[0].fillna(c["post_id"])
    c = c.drop_duplicates(["platform", "post_id", "author", "date", "text"]).reset_index(drop=True)
    is_resort = c["role_raw"].str.contains("resort|author", case=False) | c["author"].str.lower().isin(RESORT_HANDLES)
    out = pd.DataFrame({
        "id": [f"{p[:2].upper()}-{i:05d}" for i, p in enumerate(c["platform"])],
        "platform": c["platform"],
        "date": c["date"],
        "text": c["text"],
        "rating": float("nan"),
        "role": is_resort.map({True: "Resort", False: "Guest"}),
        "intent": [nlp.INTENT_MAP.get(i) if isinstance(i, str) and i in nlp.INTENT_MAP else nlp.classify_intent(t)
                   for i, t in zip(c["intent_raw"], c["text"])],
        "post_key": c["post_key"],
        "link": c["link"],
    })
    return out


def _posts(book) -> pd.DataFrame:
    rows = []
    r = _sheet(book, "Instagram Reels")
    if not r.empty:
        rows.append(pd.DataFrame({
            "platform": "Instagram", "key": r["Key"], "link": r["Reel link"],
            "posted": pd.to_datetime(r["Posted (IST)"], errors="coerce"),
            "format": "Reel", "by": r["Type"].fillna(""),
            "caption": r["Caption"].fillna("").astype(str),
            "likes": pd.to_numeric(r["Likes"], errors="coerce"),
            "comments": pd.to_numeric(r["Comments (count shown)"], errors="coerce"),
            "shares": pd.to_numeric(r["Shares"], errors="coerce"),
            "views": pd.to_numeric(r["Views"], errors="coerce"),
        }))
    p = _sheet(book, "Instagram Posts 2018-26")
    if not p.empty:
        known = set(r["Reel link"].str.extract(r"/reel/([^/]+)")[0]) if not r.empty else set()
        p = p[~p["Post ID"].astype(str).isin(known)]
        rows.append(pd.DataFrame({
            "platform": "Instagram", "key": p["Key"], "link": p["Post link"],
            "posted": pd.to_datetime(p["Posted (IST)"], errors="coerce"),
            "format": p["Media type"].map(lambda m: "Reel" if "Reel" in str(m) else "Photo / carousel"),
            "by": p["Caption author"].map(lambda a: "Resort's own" if str(a).lower() == "lacabanaresort" else "Creator / collab"),
            "caption": p["Caption"].fillna("").astype(str),
            "likes": pd.to_numeric(p["Likes (approx. number)"], errors="coerce"),
            "comments": pd.to_numeric(p["Comments captured"], errors="coerce"),
            "shares": float("nan"), "views": float("nan"),
        }))
    f = _sheet(book, "Facebook Reels")
    if not f.empty:
        rows.append(pd.DataFrame({
            "platform": "Facebook", "key": f["Key"], "link": f["Reel link"],
            "posted": pd.to_datetime(f["Posted (IST)"], errors="coerce"),
            "format": "Reel", "by": "Resort's own",
            "caption": f["Caption (as shown, starts with audio credit)"].fillna("").astype(str),
            "likes": pd.to_numeric(f["Reactions"], errors="coerce"),
            "comments": pd.to_numeric(f["Comments (count shown)"], errors="coerce"),
            "shares": pd.to_numeric(f["Shares"], errors="coerce"),
            "views": float("nan"),
        }))
    fp = _sheet(book, "Facebook Posts (feed)")
    if not fp.empty:
        known = set(f["Reel link"].astype(str)) if not f.empty else set()
        fp = fp[~fp["Post link"].astype(str).isin(known)]
        rows.append(pd.DataFrame({
            "platform": "Facebook", "key": fp["Key"], "link": fp["Post link"],
            "posted": pd.to_datetime(fp["Posted (IST)"], errors="coerce"),
            "format": fp["Type"].map(lambda t: "Reel" if "reel" in str(t).lower() else "Photo / carousel"),
            "by": "Resort's own",
            "caption": fp["Caption (feed text, may include audio/location lines)"].fillna("").astype(str),
            "likes": pd.to_numeric(fp["Reactions"], errors="coerce"),
            "comments": pd.to_numeric(fp["Comments (count)"], errors="coerce"),
            "shares": pd.to_numeric(fp["Shares"], errors="coerce"),
            "views": float("nan"),
        }))
    if not rows:
        return pd.DataFrame()
    posts = pd.concat(rows, ignore_index=True)
    posts["by"] = posts["by"].replace({"Resort's own reel": "Resort's own"})
    posts.loc[~posts["by"].isin(["Resort's own"]), "by"] = "Creator / collab"
    return posts


def _build(path: Path) -> Data:
    book = pd.read_excel(path, sheet_name=None)
    v = pd.concat([_google(book), _social_comments(book)], ignore_index=True)
    v["date"] = pd.to_datetime(v["date"])
    v["year"] = v["date"].dt.year.astype("Int64")
    v["score"] = v["text"].map(nlp.sentiment)
    v["sentiment"] = [nlp.label(s, r) for s, r in zip(v["score"], v["rating"])]
    v["has_text"] = v["text"].str.strip().str.len() > 0
    v["words"] = v["text"].str.split().str.len().fillna(0).astype(int)

    m_rows = []
    for vid, plat, yr, text, rating, role in v[["id", "platform", "year", "text", "rating", "role"]].itertuples(index=False):
        if role != "Guest":
            continue
        for theme, pol in nlp.theme_mentions(text, rating):
            m_rows.append((vid, plat, yr, theme, pol, rating))
    mentions = pd.DataFrame(m_rows, columns=["id", "platform", "year", "theme", "polarity", "rating"])
    mentions["tone"] = pd.cut(mentions["polarity"], [-2, -0.1, 0.1, 2], labels=["Negative", "Neutral", "Positive"]).astype(str)
    theme_lists = mentions.groupby("id")["theme"].apply(list)
    v["themes"] = v["id"].map(theme_lists).map(lambda x: x if isinstance(x, list) else [])

    staff = staff_mod.find_mentions(v[(v.platform == "Google") & v.has_text])
    return Data(v, mentions, _posts(book), source=path.name,
                built=pd.Timestamp.now().strftime("%d %b %Y %H:%M"), staff=staff)


def load() -> Data:
    """Load (and cache) the workbook. The cache refreshes when the file changes."""
    path = config.workbook_path()
    config.CACHE_DIR.mkdir(exist_ok=True)
    roster = staff_mod.ROSTER_PATH
    roster_stamp = roster.stat().st_mtime_ns if roster.exists() else 0
    stamp = f"{path.name}-{path.stat().st_mtime_ns}-{roster_stamp}-v{CACHE_VERSION}"
    cache = config.CACHE_DIR / "data.pkl"
    if cache.exists():
        try:
            with open(cache, "rb") as fh:
                saved_stamp, data = pickle.load(fh)
            if saved_stamp == stamp:
                return data
        except Exception:
            pass
    data = _build(path)
    with open(cache, "wb") as fh:
        pickle.dump((stamp, data), fh)
    return data
