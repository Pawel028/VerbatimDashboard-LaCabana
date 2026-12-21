"""Shared test data: a tiny dashboard bundle that matches the format, built by hand."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lacabana import schema  # noqa: E402


def tiny_tables():
    d = pd.to_datetime(["2026-12-01", "2026-11-15", "2025-06-10", "2026-12-05"])
    v = pd.DataFrame({
        "id": ["GR-1", "TA-1", "BK-1", "IN-00001"],
        "platform": ["Google", "TripAdvisor", "Booking.com", "Instagram"],
        "date": d,
        "text": ["Lovely stay, thanks Philip", "Great food", "", "Price for 2 nights?"],
        "rating": [5.0, 4.0, 3.5, float("nan")],
        "role": ["Guest"] * 4,
        "trip_type": ["Vacation", None, "Vacation", None],
        "travel_group": ["Couple", None, "Family", None],
        "local_guide": [True, False, False, False],
        "owner_response": [False, True, False, False],
        "sub_rooms": [5.0, None, None, None],
        "sub_service": [5.0, None, None, None],
        "sub_location": [5.0, None, None, None],
        "highlights": [["Luxury"], [], [], []],
        "likes": [1.0, None, None, None],
        "intent": [None, None, None, "Price enquiry"],
        "post_key": [None, None, None, "IG-001"],
        "link": [None, None, None, "https://www.instagram.com/reel/x/"],
        "score": [0.8, 0.7, 0.0, 0.0],
        "sentiment": ["Positive", "Positive", "Neutral", "Neutral"],
        "themes": [["Staff & Service"], ["Food & Dining"], [], ["Price & Value"]],
    })
    m = pd.DataFrame({"id": ["GR-1", "TA-1"], "platform": ["Google", "TripAdvisor"], "year": [2026, 2026],
                      "theme": ["Staff & Service", "Food & Dining"], "polarity": [0.8, 0.7], "rating": [5.0, 4.0],
                      "tone": ["Positive", "Positive"]})
    p = pd.DataFrame({"platform": ["Instagram"], "key": ["IG-001"], "link": ["https://www.instagram.com/reel/x/"],
                      "posted": pd.to_datetime(["2026-11-30"]), "format": ["Reel"], "by": ["Resort's own"],
                      "caption": ["Sunset"], "likes": [120.0], "comments": [3.0], "shares": [None], "views": [5000.0]})
    return v, m, p


@pytest.fixture
def bundle():
    v, m, p = tiny_tables()
    return schema.make_bundle(v, m, p, source="tests")
