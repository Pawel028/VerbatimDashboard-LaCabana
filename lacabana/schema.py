"""The dashboard's data file: what a pickle must contain, how to save it, how to check it.

A dashboard pickle is a dict ("bundle"):

    {"format": "lacabana-dashboard", "version": 1,
     "source": "La Cabana Social Comments v6.xlsx", "built": "21 Dec 2026 18:30",
     "pandas_version": "3.1.2", "notes": "free text, e.g. which models made the labels",
     "verbatims": DataFrame, "mentions": DataFrame, "posts": DataFrame, "staff": DataFrame or None}

Build one with your own analysis, then:

    from lacabana.schema import make_bundle, save_pickle, verify_pickle
    bundle = make_bundle(verbatims, mentions, posts, source="v6 + my model")
    save_pickle(bundle, "lacabana_data.pkl")        # refuses to write an invalid file
    verify_pickle("lacabana_data.pkl")              # loads it exactly as the server does

The column tables below are the contract. docs/pickle-format.md describes each column.
"""
from __future__ import annotations

import io
import pickle
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

FORMAT, VERSION = "lacabana-dashboard", 1

REVIEW_SITES = ["Google", "TripAdvisor", "MakeMyTrip", "Booking.com", "Agoda", "Goibibo"]
SOCIAL_SITES = ["Instagram", "Facebook"]
PLATFORMS = REVIEW_SITES + SOCIAL_SITES
CHANNELS = ["Google", "Travel sites", "Facebook", "Instagram"]   # this order keeps neighbouring colours apart (validated)
SENTIMENTS = ["Positive", "Neutral", "Negative"]


def channel_of(platform: str) -> str:
    return platform if platform in ("Google", "Instagram", "Facebook") else "Travel sites"

STAFF_TONES = ["Praised", "Neutral", "Criticised"]

# column -> (kind, nullable, allowed values or range, description)
# kinds: str, float, int, bool, datetime, list (a Python list of str per row)
VERBATIM_COLUMNS = {
    "id":             ("str", False, None, "Unique id of the review or comment, e.g. GR-12, TA-5, IN-00012"),
    "platform":       ("str", False, PLATFORMS, "Site it came from"),
    "channel":        ("str", False, CHANNELS, "Google, Travel sites (the other review sites), Instagram or Facebook"),
    "date":           ("datetime", True, None, "When it was written (approximate for Google)"),
    "year":           ("int", True, None, "Year of date (pandas Int64)"),
    "text":           ("str", False, None, "The words, '' when the guest left only a rating"),
    "rating":         ("float", True, (1, 5), "Stars on a 1-5 scale (sites out of 10 divided by 2); empty for social comments"),
    "role":           ("str", False, ["Guest", "Resort"], "Resort = the resort's own replies on social media"),
    "score":          ("float", False, (-1, 1), "Text sentiment score, -1 (negative) to 1 (positive)"),
    "sentiment":      ("str", True, SENTIMENTS, "Final label shown on the dashboard"),
    "has_text":       ("bool", False, None, "text is not empty"),
    "words":          ("int", False, None, "Number of words in text"),
    "themes":         ("list", False, None, "Themes found in the text, e.g. ['Food & Dining', 'Staff & Service']"),
    "intent":         ("str", True, None, "Social comments only: Booking enquiry, Price enquiry, Praise, ..."),
    "trip_type":      ("str", True, ["Vacation", "Business"], "From the review site, if given"),
    "travel_group":   ("str", True, ["Family", "Couple", "Friends", "Solo"], "From the review site, if given"),
    "local_guide":    ("bool", False, None, "Google Local Guide (False elsewhere)"),
    "owner_response": ("bool", False, None, "The resort replied to the review"),
    "sub_rooms":      ("float", True, (1, 5), "Sub-rating for rooms, if the site gives one"),
    "sub_service":    ("float", True, (1, 5), "Sub-rating for service"),
    "sub_location":   ("float", True, (1, 5), "Sub-rating for location"),
    "highlights":     ("list", False, None, "Google 'Hotel highlights' tags ([] elsewhere)"),
    "likes":          ("float", True, None, "Likes on the review, if shown"),
    "post_key":       ("str", True, None, "Social comments: key of the post or reel commented on"),
    "link":           ("str", True, None, "Social comments: link to the post"),
}
MENTION_COLUMNS = {
    "id":       ("str", False, None, "id of the verbatim the theme was found in"),
    "platform": ("str", False, PLATFORMS, "Same as the verbatim"),
    "year":     ("int", True, None, "Same as the verbatim"),
    "theme":    ("str", False, None, "Theme name"),
    "polarity": ("float", False, (-1, 1), "Tone of the sentence mentioning the theme, -1 to 1"),
    "rating":   ("float", True, (1, 5), "Same as the verbatim"),
    "tone":     ("str", False, SENTIMENTS, "Positive / Neutral / Negative from polarity"),
}
POST_COLUMNS = {
    "platform": ("str", False, SOCIAL_SITES, "Instagram or Facebook"),
    "key":      ("str", False, None, "Post key from the workbook"),
    "link":     ("str", True, None, "Link to the post"),
    "posted":   ("datetime", True, None, "When it was posted"),
    "format":   ("str", False, None, "Reel or Photo / carousel"),
    "by":       ("str", False, ["Resort's own", "Creator / collab"], "Who posted it"),
    "caption":  ("str", False, None, "Caption text"),
    "likes":    ("float", True, None, "Likes or reactions"),
    "comments": ("float", True, None, "Comment count"),
    "shares":   ("float", True, None, "Shares"),
    "views":    ("float", True, None, "Views (Instagram reels)"),
}
STAFF_COLUMNS = {
    "id":       ("str", False, None, "id of the review"),
    "platform": ("str", False, REVIEW_SITES, "Review site"),
    "staff":    ("str", False, None, "Name from staff_roster.csv"),
    "team":     ("str", False, None, "Team from staff_roster.csv"),
    "date":     ("datetime", True, None, "Review date"),
    "year":     ("int", True, None, "Review year"),
    "rating":   ("float", True, (1, 5), "Review stars"),
    "tone":     ("str", False, STAFF_TONES, "Praised / Neutral / Criticised"),
    "snippet":  ("str", False, None, "Sentences naming the person"),
    "others":   ("int", False, None, "How many other staff the same review names"),
}
TABLES = {"verbatims": VERBATIM_COLUMNS, "mentions": MENTION_COLUMNS, "posts": POST_COLUMNS,
          "staff": STAFF_COLUMNS}
OPTIONAL_TABLES = {"staff"}   # missing staff is computed on the server from staff_roster.csv


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def __str__(self) -> str:
        lines = ["OK: the file matches the dashboard format." if self.ok else f"NOT VALID: {len(self.errors)} problem(s)."]
        lines += [f"  error: {e}" for e in self.errors]
        lines += [f"  warning: {w}" for w in self.warnings]
        for k, v in self.summary.items():
            lines.append(f"  {k}: {v}")
        return "\n".join(lines)


# ------------------------------------------------------------------ checking
def _kind_ok(s: pd.Series, kind: str) -> bool:
    nn = s.dropna()
    if kind == "datetime":
        return pd.api.types.is_datetime64_any_dtype(s)
    if kind == "float":
        return pd.api.types.is_numeric_dtype(s) or nn.map(lambda x: isinstance(x, (int, float))).all()
    if kind == "int":
        return pd.api.types.is_integer_dtype(s) or (pd.api.types.is_numeric_dtype(s) and (nn % 1 == 0).all())
    if kind == "bool":
        return pd.api.types.is_bool_dtype(s) or nn.map(lambda x: isinstance(x, bool) or str(type(x)) == "<class 'numpy.bool'>").all()
    if kind == "str":
        return nn.map(lambda x: isinstance(x, str)).all()
    if kind == "list":
        return nn.map(lambda x: isinstance(x, list) and all(isinstance(i, str) for i in x)).all()
    return True


def check_table(name: str, df, spec: dict, rep: Report) -> None:
    if not isinstance(df, pd.DataFrame):
        rep.errors.append(f"{name}: expected a pandas DataFrame, got {type(df).__name__}")
        return
    missing = [c for c in spec if c not in df.columns]
    if missing:
        rep.errors.append(f"{name}: missing column(s) {', '.join(missing)}")
    extra = [c for c in df.columns if c not in spec]
    if extra:
        rep.warnings.append(f"{name}: extra column(s) {', '.join(map(str, extra))} (kept, not used by the dashboard)")
    for col, (kind, nullable, allowed, _) in spec.items():
        if col not in df.columns:
            continue
        s = df[col]
        if kind == "list":
            bad_null = s.map(lambda x: not isinstance(x, list)).sum()
            if bad_null:
                rep.errors.append(f"{name}.{col}: {bad_null} row(s) are not lists (use [] for none)")
                continue
        if not nullable and s.isna().any():
            rep.errors.append(f"{name}.{col}: {int(s.isna().sum())} empty value(s), but empty is not allowed")
        if not _kind_ok(s, kind):
            rep.errors.append(f"{name}.{col}: should be {kind}, found {s.dtype}")
            continue
        if isinstance(allowed, list):
            bad = sorted(set(s.dropna().astype(str)) - set(allowed))
            if bad:
                rep.errors.append(f"{name}.{col}: unexpected value(s) {bad[:5]}; allowed: {allowed}")
        elif isinstance(allowed, tuple):
            nn = pd.to_numeric(s, errors="coerce").dropna()
            lo, hi = allowed
            out = ((nn < lo - 1e-9) | (nn > hi + 1e-9)).sum()
            if out:
                rep.errors.append(f"{name}.{col}: {int(out)} value(s) outside {lo}..{hi}")


def validate(bundle) -> Report:
    """Check a bundle (dict) against the format. Returns a Report; report.ok is True when valid."""
    rep = Report()
    if not isinstance(bundle, dict):
        rep.errors.append(f"expected a dict bundle, got {type(bundle).__name__} (use make_bundle / to_bundle)")
        return rep
    if bundle.get("format") != FORMAT:
        rep.errors.append(f"format should be '{FORMAT}', found {bundle.get('format')!r}")
    if bundle.get("version") != VERSION:
        rep.errors.append(f"version should be {VERSION}, found {bundle.get('version')!r}")
    for name, spec in TABLES.items():
        df = bundle.get(name)
        if df is None and name in OPTIONAL_TABLES:
            rep.warnings.append(f"{name}: not included; the server will find staff names itself")
            continue
        if df is None:
            rep.errors.append(f"{name}: table missing")
            continue
        check_table(name, df, spec, rep)
    if rep.errors:
        return rep

    v, m = bundle["verbatims"], bundle["mentions"]
    if v.empty:
        rep.errors.append("verbatims: no rows")
    dup = v["id"].duplicated().sum()
    if dup:
        rep.errors.append(f"verbatims.id: {int(dup)} duplicate id(s), e.g. {v.loc[v.id.duplicated(), 'id'].iloc[0]}")
    orphans = ~m["id"].isin(v["id"])
    if orphans.any():
        rep.errors.append(f"mentions.id: {int(orphans.sum())} row(s) point to ids not in verbatims")
    if (v["has_text"] != (v["text"].str.strip().str.len() > 0)).any():
        rep.errors.append("verbatims.has_text does not match text")
    yr = v["date"].dt.year.astype("Int64")
    if (v["year"].astype("Int64").fillna(-1) != yr.fillna(-1)).any():
        rep.errors.append("verbatims.year does not match date")
    social_rated = v["platform"].isin(SOCIAL_SITES) & v["rating"].notna()
    if social_rated.any():
        rep.warnings.append(f"verbatims: {int(social_rated.sum())} social comment(s) carry a rating")
    unlabelled = (v["role"].eq("Guest") & v["sentiment"].isna()).sum()
    if unlabelled:
        rep.warnings.append(f"verbatims.sentiment: {int(unlabelled)} guest voice(s) have no label; they count as unlabelled")
    staff = bundle.get("staff")
    if isinstance(staff, pd.DataFrame) and (~staff["id"].isin(v["id"])).any():
        rep.errors.append("staff.id: rows point to ids not in verbatims")

    rep.summary = {
        "voices per platform": v["platform"].value_counts().to_dict(),
        "dates": f"{v['date'].min():%d %b %Y} to {v['date'].max():%d %b %Y}" if v["date"].notna().any() else "none",
        "theme mentions": len(m), "posts": len(bundle["posts"]),
        "staff mentions": "computed on the server" if staff is None else len(staff),
        "source": bundle.get("source"), "built": bundle.get("built"),
    }
    return rep


# ------------------------------------------------------------- making a bundle
def make_bundle(verbatims, mentions, posts, staff=None, *, source="", built=None, notes="") -> dict:
    """Wrap your tables as a bundle. Fills the columns that follow from others if you
    left them out: channel, year, has_text, words."""
    v = verbatims.copy()
    if "channel" not in v:
        v["channel"] = v["platform"].map(channel_of)
    if "year" not in v:
        v["year"] = pd.to_datetime(v["date"]).dt.year.astype("Int64")
    if "has_text" not in v:
        v["has_text"] = v["text"].fillna("").str.strip().str.len() > 0
    if "words" not in v:
        v["words"] = v["text"].fillna("").str.split().str.len().fillna(0).astype(int)
    return {"format": FORMAT, "version": VERSION, "source": source,
            "built": built or pd.Timestamp.now().strftime("%d %b %Y %H:%M"),
            "pandas_version": pd.__version__, "notes": notes,
            "verbatims": v, "mentions": mentions, "posts": posts, "staff": staff}


def to_bundle(data, notes: str = "") -> dict:
    """Bundle from the dashboard's Data object (lacabana.data.build / load), a bundle, or (stamp, Data)."""
    if isinstance(data, dict):
        return data
    if isinstance(data, tuple) and len(data) == 2:
        data = data[1]
    b = make_bundle(data.verbatims, data.mentions, data.posts, getattr(data, "staff", None),
                    source=data.source, built=data.built, notes=notes)
    return b


def save_pickle(bundle, path, *, allow_invalid: bool = False) -> Report:
    """Validate, then write. Raises ValueError (and writes nothing) if the bundle is invalid."""
    bundle = to_bundle(bundle)
    rep = validate(bundle)
    if not rep.ok and not allow_invalid:
        raise ValueError("Not saved, the data does not match the dashboard format:\n" + str(rep))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(bundle, fh, protocol=4)
    tmp.replace(path)
    return rep


# ---------------------------------------------------------------- safe loading
# Unpickling can run code, so the server only accepts the classes a pandas DataFrame
# needs. Anything else (os.system, eval, pandas.read_pickle, ...) is refused.
_BUILTINS = {"slice", "list", "dict", "set", "frozenset", "tuple", "complex", "bytearray", "object",
             "int", "float", "str", "bool", "bytes", "range"}
_PANDAS_MODULES = ("pandas._libs.", "pandas.core.arrays", "pandas.core.indexes", "pandas.core.internals",
                   "pandas.core.dtypes", "pandas.core.frame", "pandas.core.series", "pandas.arrays",
                   "pandas.core.sparse", "pandas.core.base")
_PANDAS_TOP = {"DataFrame", "Series", "Index", "RangeIndex", "DatetimeIndex", "MultiIndex", "Int64Dtype",
               "Int32Dtype", "Float64Dtype", "BooleanDtype", "StringDtype", "CategoricalDtype",
               "DatetimeTZDtype", "Categorical", "Timestamp", "Timedelta", "NaT", "ArrowDtype"}
_PANDAS_BLOCKED = ("io", "eval", "read_", "computation", "plotting", "util", "compat", "api", "tseries.holiday")
_NUMPY_NAMES = {"dtype", "ndarray", "_reconstruct", "_frombuffer", "scalar", "bool_", "datetime64",
                "timedelta64", "float64", "int64"}


def _allowed(module: str, name: str) -> bool:
    if module == "builtins":
        return name in _BUILTINS
    if module in ("copyreg",) and name in ("_reconstructor",):
        return True
    if module == "_codecs" and name == "encode":
        return True
    if module == "datetime" and name in ("datetime", "date", "timedelta", "timezone", "time"):
        return True
    if module == "collections" and name == "OrderedDict":
        return True
    if module == "lacabana.data" and name == "Data":
        return True
    if module == "zoneinfo" and name == "ZoneInfo":
        return True
    if module.split(".")[0] == "numpy":
        return name in _NUMPY_NAMES or name.endswith("DType") or module in ("numpy.dtypes",)
    if module == "pandas":
        return name in _PANDAS_TOP
    if module.startswith("pandas."):
        if any(b in module.split(".") or module.startswith(f"pandas.{b}") for b in _PANDAS_BLOCKED):
            return False
        return module.startswith(_PANDAS_MODULES) and not name.startswith(("read_", "eval", "to_"))
    return False


class UnsafePickle(pickle.UnpicklingError):
    pass


class _SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if not _allowed(module, name):
            raise UnsafePickle(f"refused: the file asks for {module}.{name}, which a dashboard data file never needs")
        return super().find_class(module, name)


def load_pickle(path_or_bytes) -> dict:
    """Load a dashboard pickle safely (as the server does) and return it as a bundle."""
    raw = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else Path(path_or_bytes).read_bytes()
    obj = _SafeUnpickler(io.BytesIO(raw)).load()
    return to_bundle(obj)


def verify_pickle(path, *, quiet: bool = False) -> Report:
    """Load the file exactly as the server will, then validate it. Prints and returns a Report."""
    try:
        bundle = load_pickle(path)
    except UnsafePickle as e:
        rep = Report(errors=[str(e)])
    except Exception as e:  # damaged file, or made with an incompatible pandas version
        rep = Report(errors=[f"could not read the file: {type(e).__name__}: {e}. "
                             f"This server has pandas {pd.__version__}; build the pickle with the same version."])
    else:
        rep = validate(bundle)
        made = bundle.get("pandas_version")
        if made and made.split(".")[:2] != pd.__version__.split(".")[:2]:
            rep.warnings.append(f"made with pandas {made}, this machine has {pd.__version__}")
    if not quiet:
        print(rep)
    return rep
