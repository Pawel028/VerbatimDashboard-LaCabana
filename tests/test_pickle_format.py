"""The dashboard data file (pickle): format checks, saving, safe loading.

Run from the lacabana-dashboard folder:  python -m pytest -q tests
"""
from __future__ import annotations

import os
import pickle

import pandas as pd
import pytest

from lacabana import schema
from lacabana.data import Data


# --------------------------------------------------------------- a valid file
def test_tiny_bundle_is_valid(bundle):
    rep = schema.validate(bundle)
    assert rep.ok, rep
    assert rep.summary["voices per platform"]["Google"] == 1


def test_make_bundle_fills_derived_columns(bundle):
    v = bundle["verbatims"]
    assert list(v["channel"]) == ["Google", "Travel sites", "Travel sites", "Instagram"]
    assert list(v["has_text"]) == [True, True, False, True]
    assert v["year"].tolist() == [2026, 2026, 2025, 2026]
    assert bundle["format"] == schema.FORMAT and bundle["version"] == schema.VERSION


def test_every_required_column_is_in_the_contract(bundle):
    for name, spec in schema.TABLES.items():
        if bundle.get(name) is None:
            continue
        assert set(spec) <= set(bundle[name].columns), name


# ------------------------------------------------------------- invalid files
@pytest.mark.parametrize("change, message", [
    (lambda b: b.__setitem__("verbatims", b["verbatims"].drop(columns=["sentiment"])), "missing column"),
    (lambda b: b["verbatims"].loc.__setitem__((0, "platform"), "Yelp"), "unexpected value"),
    (lambda b: b["verbatims"].loc.__setitem__((0, "rating"), 7.0), "outside 1..5"),
    (lambda b: b["verbatims"].loc.__setitem__((1, "id"), "GR-1"), "duplicate id"),
    (lambda b: b["verbatims"].__setitem__("themes", ["x", [], [], []]), "not lists"),
    (lambda b: b["mentions"].loc.__setitem__((0, "id"), "NOPE"), "ids not in verbatims"),
    (lambda b: b["mentions"].loc.__setitem__((0, "tone"), "Happy"), "unexpected value"),
    (lambda b: b["verbatims"].__setitem__("date", b["verbatims"]["date"].astype(str)), "should be datetime"),
    (lambda b: b.__setitem__("posts", None), "posts: table missing"),
    (lambda b: b.__setitem__("format", "other"), "format should be"),
])
def test_invalid_bundles_are_reported(bundle, change, message):
    change(bundle)
    rep = schema.validate(bundle)
    assert not rep.ok
    assert any(message in e for e in rep.errors), rep.errors


def test_extra_columns_only_warn(bundle):
    bundle["verbatims"]["my_model_score"] = 0.5
    rep = schema.validate(bundle)
    assert rep.ok and any("my_model_score" in w for w in rep.warnings)


def test_staff_table_is_optional(bundle):
    assert bundle["staff"] is None
    rep = schema.validate(bundle)
    assert rep.ok and any("staff" in w for w in rep.warnings)


# ------------------------------------------------------------ save and load
def test_save_refuses_an_invalid_bundle(bundle, tmp_path):
    bundle["verbatims"].loc[0, "rating"] = 9.0
    with pytest.raises(ValueError):
        schema.save_pickle(bundle, tmp_path / "lacabana_data.pkl")
    assert not (tmp_path / "lacabana_data.pkl").exists()


def test_round_trip(bundle, tmp_path):
    path = tmp_path / "lacabana_data.pkl"
    schema.save_pickle(bundle, path)
    back = schema.load_pickle(path)
    pd.testing.assert_frame_equal(back["verbatims"], bundle["verbatims"])
    pd.testing.assert_frame_equal(back["mentions"], bundle["mentions"])
    assert schema.verify_pickle(path, quiet=True).ok


def test_loads_old_style_data_objects(bundle, tmp_path):
    data = Data(bundle["verbatims"], bundle["mentions"], bundle["posts"], source="s", built="b")
    for obj in (data, ("stamp", data)):
        path = tmp_path / "old.pkl"
        path.write_bytes(pickle.dumps(obj))
        assert schema.validate(schema.load_pickle(path)).ok


# -------------------------------------------------------------- safety
class _Evil:
    def __reduce__(self):
        return (os.system, ("echo hacked > /tmp/lacabana_test_hacked",))


def test_code_in_a_pickle_is_refused_and_not_run(tmp_path):
    marker = "/tmp/lacabana_test_hacked"
    if os.path.exists(marker):
        os.remove(marker)
    path = tmp_path / "lacabana_data_evil.pkl"
    path.write_bytes(pickle.dumps({"format": schema.FORMAT, "x": _Evil()}))
    with pytest.raises(schema.UnsafePickle):
        schema.load_pickle(path)
    assert not os.path.exists(marker)
    assert not schema.verify_pickle(path, quiet=True).ok


@pytest.mark.parametrize("module, name", [("builtins", "eval"), ("pandas", "read_pickle"),
                                          ("pandas.io.pickle", "read_pickle"), ("numpy", "load"),
                                          ("subprocess", "Popen"), ("pandas.core.computation.eval", "eval")])
def test_dangerous_globals_are_not_allowed(module, name):
    assert not schema._allowed(module, name)
