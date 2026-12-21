"""Load the La Cabana social comments workbook into tidy tables.

Tables returned by `load()`:
  verbatims  one row per guest voice (Google review or social comment)
  mentions   one row per (verbatim, theme) with the theme's polarity
  posts      one row per Instagram / Facebook post or reel with engagement
  staff      one row per (Google review, staff member named in it), see staff.py
"""
from __future__ import annotations

import os
import pickle
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import config, nlp, schema, staff as staff_mod
from .schema import CHANNELS, PLATFORMS, REVIEW_SITES, SOCIAL_SITES, channel_of  # noqa: F401

CACHE_VERSION = 6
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


# ------------------------------------------------------------- other review sites
# Rated review sites, in REVIEW_SITES order, decide which copy of a cross-posted review is kept.


def _traveller(raw) -> tuple[str | None, str | None]:
    """Site traveller type -> (trip_type, travel_group) on the Google scale."""
    t = str(raw or "").lower()
    if not t or t in ("nan", "all"):
        return None, None
    trip = "Business" if "business" in t else "Vacation"
    if "famil" in t or "kid" in t or "child" in t:
        group = "Family"
    elif "couple" in t:
        group = "Couple"
    elif "solo" in t:
        group = "Solo"
    elif "friend" in t or "group" in t:
        group = "Friends"
    else:
        group = None
    return trip, group


def _join_text(title, body) -> str:
    title = "" if title is None or title != title else str(title).strip()
    body = "" if body is None or body != body else str(body).strip()
    if title and body and not body.lower().startswith(title.lower()[:30]):
        return f"{title}. {body}"
    return body or title


def _month(s: pd.Series) -> pd.Series:
    """'Dec 2026', 'December 2026', '13 Dec, 2026' -> dates."""
    return pd.to_datetime(s.astype(str).str.replace(",", "", regex=False), errors="coerce", format="mixed")


def _site_frame(platform, g, *, rating, title, text, date, traveller=None, reply=None, sub=None, prefix):
    trav = (traveller.map(_traveller) if traveller is not None else pd.Series([(None, None)] * len(g), index=g.index))
    sub = sub.map(_subratings) if sub is not None else pd.Series([{}] * len(g), index=g.index)
    out = pd.DataFrame({
        "id": prefix + g["#"].astype(str),
        "platform": platform,
        "date": date,
        "text": [_join_text(a, b) for a, b in zip(title if title is not None else [None] * len(g), text)],
        "rating": pd.to_numeric(rating, errors="coerce"),
        "role": "Guest",
        "trip_type": [t[0] for t in trav],
        "travel_group": [t[1] for t in trav],
        "local_guide": False,
        "owner_response": reply.notna() & reply.astype(str).str.strip().ne("") if reply is not None else False,
        "sub_rooms": sub.map(lambda d: d.get("Rooms")),
        "sub_service": sub.map(lambda d: d.get("Service")),
        "sub_location": sub.map(lambda d: d.get("Location")),
        "highlights": [[] for _ in range(len(g))],
        "likes": float("nan"),
        "intent": None, "post_key": None, "link": None,
    })
    if "Duplicate check" in g:
        note = g["Duplicate check"].fillna("").astype(str)
        # exact repeat within the sheet, or the same review on a site that ranks higher (kept there)
        repeat = note.str.startswith("DUPLICATE")
        rank = {p.lower(): i for i, p in enumerate(REVIEW_SITES)}
        other = note.str.extract(r"same review text on ([A-Za-z.]+)", expand=False).str.lower().map(rank)
        higher = other.notna() & (other < rank[platform.lower()])
        out = out[~(repeat | higher).values]
    return out


def _review_sites(book) -> pd.DataFrame:
    frames = []
    t = _sheet(book, "TripAdvisor Reviews 2024+")
    if not t.empty:
        frames.append(_site_frame("TripAdvisor", t, rating=t["Rating (normalized /5)"], title=t["Title"],
                                  text=t["Review text"], date=pd.to_datetime(t["Written (approx date)"], errors="coerce"),
                                  traveller=t["Trip type"], reply=t["Owner response"], sub=t["Sub-ratings (of 5)"],
                                  prefix="TA-"))
    m = _sheet(book, "MakeMyTrip Reviews 2024+")
    if not m.empty:
        frames.append(_site_frame("MakeMyTrip", m, rating=m["Rating (normalized /5)"], title=m["Title"],
                                  text=m["Review text"], date=_month(m["Travel month"]), traveller=m["Traveller type"],
                                  reply=m["Hotel reply"], prefix="MMT-"))
    a = _sheet(book, "Agoda Reviews 2024+")
    if not a.empty:
        frames.append(_site_frame("Agoda", a, rating=a["Rating (normalized /5)"], title=a["Title"], text=a["Review text"],
                                  date=pd.to_datetime(a["Review date"], errors="coerce"), traveller=a["Traveller type"],
                                  reply=a["Hotel response / extra text"], prefix="AG-"))
    gb = _sheet(book, "Goibibo Reviews 2024+")
    if not gb.empty:
        frames.append(_site_frame("Goibibo", gb, rating=gb["Rating (normalized /5)"], title=None, text=gb["Review text"],
                                  date=_month(gb["Stay date (as shown)"]), traveller=gb["Traveller type"],
                                  reply=gb.filter(like="Management response").iloc[:, 0], prefix="GI-"))
    bk = _sheet(book, "Booking.com Reviews 2024+")
    if not bk.empty:
        frames.append(_site_frame("Booking.com", bk, rating=bk["Rating (normalized /5)"],
                                  title=bk["Review title / score label"], text=bk["Review text (liked / disliked)"],
                                  date=pd.to_datetime(bk["Reviewed date"], errors="coerce"), traveller=bk["Traveller type"],
                                  reply=bk["Property response"], prefix="BK-"))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _drop_cross_site_duplicates(v: pd.DataFrame) -> pd.DataFrame:
    """The same guest often posts one review on several sites: keep the copy on the
    first site in REVIEW_SITES order (Google, then TripAdvisor, ...). Matched on text of 40+ characters."""
    key = v["text"].str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
    rank = v["platform"].map({p: i for i, p in enumerate(REVIEW_SITES)})
    rated = rank.notna() & (key.str.len() >= 40)
    order = v.assign(_k=key, _r=rank)[rated].sort_values("_r")
    dup_ids = order[order.duplicated("_k")]["id"]
    return v[~v["id"].isin(dup_ids)].reset_index(drop=True)


def build(path: Path) -> Data:
    """Read the workbook and run the dashboard's default analysis (rule-based NLP)."""
    book = pd.read_excel(path, sheet_name=None)
    v = pd.concat([_google(book), _review_sites(book), _social_comments(book)], ignore_index=True)
    v = _drop_cross_site_duplicates(v)
    v["channel"] = v["platform"].map(channel_of)
    # 1-5 star scale everywhere: Booking.com's 1/10 becomes 0.5 after halving, count it as 1 star.
    v["rating"] = v["rating"].clip(lower=1, upper=5)
    for col in ("sub_rooms", "sub_service", "sub_location"):
        v[col] = pd.to_numeric(v[col], errors="coerce").where(lambda x: x.between(1, 5))
    # columns only review sites fill: give social comments the same empty values
    v["local_guide"] = v["local_guide"].fillna(False).astype(bool)
    v["owner_response"] = v["owner_response"].fillna(False).astype(bool)
    v["highlights"] = v["highlights"].map(lambda h: h if isinstance(h, list) else [])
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

    staff = staff_mod.find_mentions(v[v.platform.isin(REVIEW_SITES) & v.has_text])
    return Data(v, mentions, _posts(book), source=path.name,
                built=pd.Timestamp.now().strftime("%d %b %Y %H:%M"), staff=staff)


def from_bundle(bundle: dict, name: str = "") -> Data:
    """Data object from a validated pickle bundle. Staff mentions are found here if the bundle has none."""
    v = bundle["verbatims"]
    staff = bundle.get("staff")
    if staff is None:
        staff = staff_mod.find_mentions(v[v.platform.isin(REVIEW_SITES) & v.has_text])
    src = bundle.get("source") or ""
    return Data(v, bundle["mentions"], bundle["posts"], source=f"{name} ({src})" if name and src else (name or src),
                built=bundle.get("built") or "", staff=staff)


def find_pickle() -> Path | None:
    """LACABANA_PICKLE, else the newest lacabana_data*.pkl in the data folder(s)."""
    explicit = os.environ.get("LACABANA_PICKLE")
    if explicit:
        return Path(explicit)
    files = []
    for folder in ([config.DATA_DIR] if config.DATA_DIR else []) + [config.ROOT / "data"]:
        files += [f for f in Path(folder).glob(config.PICKLE_GLOB) if f.is_file()]
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def load() -> Data:
    """The dashboard's data: a dashboard pickle if there is one, else built from the newest workbook."""
    pk = find_pickle()
    if pk is not None:
        bundle = schema.load_pickle(pk)
        rep = schema.validate(bundle)
        if not rep.ok:
            raise ValueError(f"{pk.name} does not match the dashboard format:\n{rep}")
        print(f"Dashboard data: {pk}")
        return from_bundle(bundle, pk.name)
    return load_workbook()


def load_workbook() -> Data:
    """Build from the workbook (cached in .cache/data.pkl until the file or staff_roster.csv changes)."""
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
    data = build(path)
    with open(cache, "wb") as fh:
        pickle.dump((stamp, data), fh)
    return data
