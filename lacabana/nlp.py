"""Rule-based text analysis tuned for resort feedback (English, Hinglish, emoji).

Transparent on purpose: every score can be traced to the words that made it.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- sentiment
POSITIVE = {
    # English
    "good": 0.5, "great": 0.7, "nice": 0.5, "best": 0.8, "awesome": 0.8, "amazing": 0.8,
    "excellent": 0.9, "beautiful": 0.7, "lovely": 0.7, "wonderful": 0.8, "perfect": 0.9,
    "fantastic": 0.9, "superb": 0.9, "outstanding": 0.9, "brilliant": 0.8, "love": 0.8,
    "loved": 0.8, "lovelyy": 0.7, "enjoy": 0.5, "enjoyed": 0.6, "clean": 0.5, "cleanliness": 0.3,
    "friendly": 0.6, "helpful": 0.6, "polite": 0.6, "courteous": 0.6, "warm": 0.4,
    "delicious": 0.8, "tasty": 0.7, "yummy": 0.7, "peaceful": 0.6, "relaxing": 0.6,
    "serene": 0.6, "calm": 0.4, "comfortable": 0.5, "cozy": 0.5, "cosy": 0.5, "spacious": 0.5,
    "recommend": 0.6, "recommended": 0.6, "worth": 0.5, "value": 0.2, "pleasant": 0.5,
    "memorable": 0.7, "stunning": 0.8, "gorgeous": 0.8, "magical": 0.8, "paradise": 0.8,
    "heaven": 0.8, "happy": 0.6, "satisfied": 0.5, "well": 0.2, "decent": 0.3, "fine": 0.2,
    "superb": 0.9, "prompt": 0.4, "attentive": 0.6, "hospitable": 0.7, "hospitality": 0.3,
    "maintained": 0.4, "romantic": 0.5, "luxurious": 0.6, "luxury": 0.4, "fabulous": 0.8,
    "impressive": 0.6, "thanks": 0.3, "thank": 0.3, "cute": 0.5, "wow": 0.7, "fresh": 0.4,
    # Hinglish / Hindi in Latin letters
    "accha": 0.5, "acha": 0.5, "achha": 0.5, "badhiya": 0.7, "badiya": 0.7, "mast": 0.7,
    "sundar": 0.7, "zabardast": 0.8, "shandar": 0.8, "shaandaar": 0.8, "pyara": 0.7, "khoobsurat": 0.8,
    "mazedaar": 0.7, "jhakaas": 0.8, "osm": 0.7, "awsm": 0.7,
}
NEGATIVE = {
    "bad": -0.6, "poor": -0.6, "worst": -0.9, "terrible": -0.9, "horrible": -0.9, "awful": -0.9,
    "pathetic": -0.9, "disappointing": -0.7, "disappointed": -0.7, "disappointment": -0.7,
    "dirty": -0.7, "unclean": -0.7, "smelly": -0.7, "smell": -0.4, "stink": -0.7, "rude": -0.8,
    "slow": -0.4, "late": -0.3, "delay": -0.4, "delayed": -0.4, "cold": -0.2, "noisy": -0.6,
    "noise": -0.4, "loud": -0.4, "overpriced": -0.7, "expensive": -0.4, "costly": -0.4,
    "average": -0.2, "mediocre": -0.5, "below": -0.2, "small": -0.2, "tiny": -0.4,
    "old": -0.2, "dated": -0.4, "broken": -0.6, "damaged": -0.5, "leaking": -0.6, "leak": -0.5,
    "mosquito": -0.5, "mosquitoes": -0.5, "mosquitos": -0.5, "insects": -0.5, "flies": -0.5,
    "cockroach": -0.8, "rats": -0.8, "bedbugs": -0.9, "unhygienic": -0.8, "hygiene": -0.1,
    "unprofessional": -0.7, "careless": -0.6, "worse": -0.7, "waste": -0.7, "never": -0.3,
    "avoid": -0.7, "problem": -0.4, "issue": -0.4, "issues": -0.4, "complaint": -0.5,
    "uncomfortable": -0.6, "cramped": -0.5, "overrated": -0.6, "useless": -0.7, "sad": -0.5,
    "unfortunately": -0.4, "lacking": -0.4, "lack": -0.4, "rocky": -0.3, "crowded": -0.4,
    "scam": -0.9, "cheated": -0.9, "fraud": -0.9, "nightmare": -0.9, "hate": -0.8,
    # Hinglish
    "bekar": -0.7, "bekaar": -0.7, "bakwas": -0.9, "bakwaas": -0.9, "ghatiya": -0.9,
    "kharab": -0.7, "bura": -0.6, "ganda": -0.7, "mehenga": -0.4, "mehnga": -0.4,
}
LEXICON = {**POSITIVE, **NEGATIVE}
NEGATORS = {"not", "no", "never", "dont", "don't", "didn't", "didnt", "wasn't", "wasnt", "isn't",
            "isnt", "aren't", "werent", "weren't", "nahi", "nahin", "nai", "na", "without", "hardly"}
BOOSTERS = {"very": 1.3, "really": 1.2, "so": 1.2, "extremely": 1.5, "too": 1.2, "super": 1.3,
            "highly": 1.3, "absolutely": 1.4, "bahut": 1.3, "bohot": 1.3, "most": 1.2}

EMOJI = {
    "😍": 0.9, "🥰": 0.9, "❤": 0.8, "❤️": 0.8, "💖": 0.8, "💕": 0.8, "💗": 0.8, "💞": 0.8, "😘": 0.7,
    "😙": 0.5, "😊": 0.6, "🙂": 0.3, "😀": 0.6, "😃": 0.6, "😄": 0.6, "😁": 0.6, "🤩": 0.9, "👌": 0.6,
    "👍": 0.6, "👏": 0.6, "🙌": 0.6, "🔥": 0.7, "✨": 0.4, "💯": 0.7, "🌟": 0.6, "⭐": 0.5, "😇": 0.5,
    "🥳": 0.7, "💙": 0.7, "💚": 0.7, "💛": 0.7, "🧡": 0.7, "💜": 0.7, "🤍": 0.7, "♥": 0.8, "🌴": 0.3,
    "😡": -0.9, "😠": -0.8, "🤬": -0.9, "😞": -0.6, "😔": -0.5, "😢": -0.6, "😭": -0.5, "👎": -0.7,
    "🤮": -0.9, "🤢": -0.8, "😤": -0.6, "💔": -0.7, "😒": -0.5,
}
_EMOJI_RE = re.compile("|".join(sorted(map(re.escape, EMOJI), key=len, reverse=True)))
_TOKEN_RE = re.compile(r"[a-z']+")
_CLAUSE_RE = re.compile(r"[.!?;\n]+|\bbut\b|\blekin\b|\bhowever\b|\bthough\b", re.I)


def tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def clauses(text: str) -> list[str]:
    return [c.strip() for c in _CLAUSE_RE.split(text or "") if c and c.strip()]


def clause_score(clause: str) -> tuple[float, int]:
    """Sum of word scores in one clause (negation within 3 words flips), and hit count."""
    toks = tokens(clause)
    total, hits = 0.0, 0
    for i, w in enumerate(toks):
        s = LEXICON.get(w)
        if s is None:
            continue
        window = toks[max(0, i - 3):i] + toks[i + 1:i + 3]   # "not good", "accha nahi"
        if any(t in NEGATORS for t in window) and w not in NEGATORS:
            s = -s * 0.8
        if i and toks[i - 1] in BOOSTERS:
            s *= BOOSTERS[toks[i - 1]]
        total += s
        hits += 1
    return total, hits


def emoji_score(text: str) -> tuple[float, int]:
    found = _EMOJI_RE.findall(text or "")
    if not found:
        return 0.0, 0
    return sum(EMOJI[e] for e in found) / len(found), len(found)


def sentiment(text: str) -> float:
    """Score in [-1, 1]. 0 means no opinion words or emoji were found."""
    if not isinstance(text, str) or not text.strip():
        return 0.0
    total, hits = 0.0, 0
    for c in clauses(text):
        s, h = clause_score(c)
        total, hits = total + s, hits + h
    e, n_e = emoji_score(text)
    if hits == 0 and n_e == 0:
        return 0.0
    word_part = total / max(hits, 1)
    if hits and n_e:
        score = 0.75 * word_part + 0.25 * e
    elif hits:
        score = word_part
    else:
        score = e
    return max(-1.0, min(1.0, score))


def label(score: float, rating: float | None = None) -> str:
    """Positive / Neutral / Negative. Google star ratings win where present,
    because guests chose them deliberately; text decides for social comments."""
    if rating is not None and rating == rating:  # not NaN
        return "Positive" if rating >= 4 else ("Negative" if rating <= 2 else "Neutral")
    if score >= 0.15:
        return "Positive"
    if score <= -0.15:
        return "Negative"
    return "Neutral"


# ------------------------------------------------------------------- themes
# Guest-experience themes for a beach resort. Keys are shown in the dashboard.
THEMES: dict[str, list[str]] = {
    "Rooms & Cottages": ["room", "rooms", "cottage", "cottages", "villa", "villas", "chalet", "chalets",
                         "suite", "bed", "beds", "mattress", "bathroom", "washroom", "toilet", "shower",
                         "ac", "a/c", "air conditioning", "wooden", "balcony", "linen", "towel", "towels"],
    "Food & Dining": ["food", "breakfast", "lunch", "dinner", "buffet", "restaurant", "meal", "meals",
                      "menu", "dish", "dishes", "cuisine", "chef", "seafood", "fish", "drinks", "cocktail",
                      "cocktails", "bar", "coffee", "tea", "khana", "dosa", "thali", "taste"],
    "Staff & Service": ["staff", "service", "services", "hospitality", "team", "manager", "waiter",
                        "waiters", "reception", "receptionist", "housekeeping", "management", "host",
                        "behaviour", "behavior", "courteous", "helpful", "polite", "rude"],
    "Beach & Location": ["beach", "sea", "ocean", "location", "located", "sunset", "shore", "waves",
                         "sand", "ashwem", "morjim", "mandrem", "beachfront", "seaside", "sea facing",
                         "sea view", "rocks", "shack", "shacks"],
    "Views & Ambience": ["view", "views", "ambience", "ambiance", "vibe", "vibes", "atmosphere",
                         "peaceful", "serene", "scenic", "decor", "greenery", "garden", "property"],
    "Pool & Spa": ["pool", "pools", "swimming", "spa", "massage", "jacuzzi", "sauna", "wellness"],
    "Cleanliness & Upkeep": ["clean", "cleanliness", "dirty", "hygiene", "unhygienic", "maintained",
                             "maintenance", "upkeep", "smell", "smelly", "mosquito", "mosquitoes",
                             "mosquitos", "insects", "flies", "cockroach", "dust", "dusty", "renovation"],
    "Price & Value": ["price", "prices", "pricing", "cost", "costly", "expensive", "overpriced", "value",
                      "money", "worth", "rate", "rates", "tariff", "charges", "charged", "budget",
                      "cheap", "affordable", "package", "packages"],
    "Weddings & Events": ["wedding", "weddings", "event", "events", "party", "celebration", "function",
                          "reception party", "sangeet", "mehendi", "haldi", "anniversary", "birthday",
                          "conference", "banquet", "venue", "destination wedding"],
    "Family & Kids": ["kids", "kid", "children", "child", "family", "families", "baby", "babies",
                      "toddler", "play area"],
    "Noise & Music": ["noise", "noisy", "loud", "music", "dj", "bass", "disturb", "disturbed",
                      "disturbing", "sleep"],
    "Check-in & Booking": ["check in", "check-in", "checkin", "checkout", "check out", "check-out",
                           "booking", "booked", "reservation", "refund", "advance", "upgrade", "parking"],
}
_THEME_RES = {
    theme: re.compile(r"(?<![a-z])(" + "|".join(sorted(map(re.escape, words), key=len, reverse=True)) + r")(?![a-z])", re.I)
    for theme, words in THEMES.items()
}


def theme_mentions(text: str, rating: float | None = None) -> list[tuple[str, float]]:
    """(theme, polarity) per theme mentioned. Polarity comes from the clauses that
    mention the theme; with no opinion words there, a Google rating breaks the tie."""
    if not isinstance(text, str) or not text.strip():
        return []
    cls = clauses(text)
    out = []
    for theme, rx in _THEME_RES.items():
        hit = [c for c in cls if rx.search(c)]
        if not hit:
            continue
        total, n = 0.0, 0
        for c in hit:
            s, h = clause_score(c)
            total, n = total + s, n + h
        pol = total / n if n else 0.0
        if abs(pol) < 0.1 and rating is not None and rating == rating:
            pol = 0.5 if rating >= 4 else (-0.5 if rating <= 2 else 0.0)
        out.append((theme, max(-1.0, min(1.0, pol))))
    return out


# ------------------------------------------------------------------- intent
INTENT_MAP = {   # the workbook's rule-based tags -> dashboard labels
    "Text feedback / praise": "Praise / feedback",
    "Emoji-only reaction": "Emoji reaction",
    "Tag / emoji reply": "Tag a friend",
    "Booking / contact request": "Booking enquiry",
    "Price / package enquiry": "Price enquiry",
    "Location / name enquiry": "Location enquiry",
    "Question": "Other question",
    "Mixed / negative feedback": "Complaint",
}
DEMAND_INTENTS = ["Booking enquiry", "Price enquiry", "Location enquiry", "Other question"]

_INTENT_RULES = [
    ("Price enquiry", r"\b(price|prices|pricing|rate|rates|cost|charges?|tariff|package|packages|pkg|per night|kitna|kitne|how much|rs\.?|inr|budget)\b"),
    ("Booking enquiry", r"\b(book|booking|availability|available|vacancy|reserve|reservation|contact|number|whats ?app|dm|inbox|call me|details?|process|how to|enquiry|inquiry|please share)\b"),
    ("Location enquiry", r"\b(where|location|address|which place|kaha|kahan|name of|place name|kidhar)\b"),
]


def classify_intent(text: str) -> str:
    """Rule-based intent for social comments that have no tag in the workbook."""
    if not isinstance(text, str) or not text.strip():
        return "Emoji reaction"
    t = text.lower()
    letters = re.sub(r"[^a-zऀ-ॿ]", "", t)
    if not letters:
        return "Emoji reaction"
    if re.fullmatch(r"(@[\w.]+\s*)+", t.strip()):
        return "Tag a friend"
    for intent, rx in _INTENT_RULES:
        if re.search(rx, t):
            return intent
    if "?" in t:
        return "Other question"
    if sentiment(text) <= -0.3:
        return "Complaint"
    return "Praise / feedback"
