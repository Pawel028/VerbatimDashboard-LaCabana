"""The dashboard reading a pickle, the admin upload page, and (if the workbook is on
this computer) the built-in build from the real workbook.

Run from the lacabana-dashboard folder:  python -m pytest -q tests
Check a specific file too:              LACABANA_TEST_PICKLE=path/to/lacabana_data.pkl python -m pytest -q tests
"""
from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from lacabana import config, schema, upload
from lacabana import data as data_mod


# ------------------------------------------------------- the dashboard loads it
def test_dashboard_prefers_the_newest_pickle(bundle, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.delenv("LACABANA_PICKLE", raising=False)
    schema.save_pickle(bundle, tmp_path / "lacabana_data old.pkl")
    newest = tmp_path / "lacabana_data new.pkl"
    schema.save_pickle(bundle, newest)
    os.utime(tmp_path / "lacabana_data old.pkl", (1, 1))
    assert data_mod.find_pickle() == newest
    d = data_mod.load()
    assert len(d.verbatims) == 4
    assert d.staff is not None   # found on load because the bundle has no staff table


def test_dashboard_rejects_an_invalid_pickle(bundle, tmp_path, monkeypatch):
    bundle["verbatims"].loc[0, "rating"] = 9.0
    path = tmp_path / "lacabana_data.pkl"
    schema.save_pickle(bundle, path, allow_invalid=True)
    monkeypatch.setenv("LACABANA_PICKLE", str(path))
    with pytest.raises(ValueError):
        data_mod.load()


# ------------------------------------------------------------ the upload page
@pytest.fixture
def client(tmp_path, monkeypatch):
    from flask import Flask
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "ADMINS", {"pawel"})
    app = Flask(__name__)
    app.secret_key = "test"
    upload.init_upload(app)
    return app.test_client()


def _post(client, user, payload: bytes, name="lacabana_data.pkl"):
    with client.session_transaction() as s:
        s["user"] = user
        s["upload_csrf"] = "t"
    return client.post("/admin/data", data={"csrf": "t", "datafile": (io.BytesIO(payload), name)},
                       content_type="multipart/form-data")


def _bytes(bundle, tmp_path):
    p = tmp_path / "in.pkl"
    schema.save_pickle(bundle, p, allow_invalid=True)
    return p.read_bytes()


def test_admin_can_upload_a_valid_file(client, bundle, tmp_path):
    r = _post(client, "pawel", _bytes(bundle, tmp_path))
    assert r.status_code == 200 and b"Uploaded" in r.data
    assert len(list(tmp_path.glob("lacabana_data *.pkl"))) == 1


def test_invalid_file_is_refused_with_reasons(client, bundle, tmp_path):
    bundle["verbatims"] = bundle["verbatims"].drop(columns=["sentiment"])
    r = _post(client, "pawel", _bytes(bundle, tmp_path))
    assert r.status_code == 400 and b"missing column" in r.data
    assert not list(tmp_path.glob("lacabana_data *.pkl"))


def test_unsafe_file_is_refused(client, tmp_path):
    import pickle

    class Evil:
        def __reduce__(self):
            return (os.system, ("echo hacked",))
    r = _post(client, "pawel", pickle.dumps(Evil()))
    assert r.status_code == 400 and b"Rejected for safety" in r.data


def test_non_admin_cannot_upload(client, bundle, tmp_path):
    (tmp_path / "lacabana_data x.pkl").write_bytes(b"")   # some data exists
    r = _post(client, "client", _bytes(bundle, tmp_path))
    assert r.status_code == 403


def test_only_pkl_files(client, tmp_path):
    r = _post(client, "pawel", b"x", name="La Cabana.xlsx")
    assert r.status_code == 400


# --------------------------------------------- the real workbook (if present)
def _workbook():
    try:
        return config.workbook_path()
    except FileNotFoundError:
        return None


@pytest.mark.skipif(_workbook() is None, reason="workbook not on this computer")
def test_built_in_build_from_the_real_workbook_is_valid():
    d = data_mod.build(_workbook())
    b = schema.to_bundle(d)
    rep = schema.validate(b)
    assert rep.ok, rep
    v = d.verbatims
    assert v["id"].is_unique
    assert v["rating"].dropna().between(1, 5).all()
    assert v.loc[v.platform.isin(schema.SOCIAL_SITES), "rating"].isna().all()
    # a review posted on two sites is kept once
    key = v.loc[v.platform.isin(schema.REVIEW_SITES) & (v.text.str.len() >= 40), "text"].str.lower()
    assert key.duplicated().sum() <= 5
    for site in ("Google", "Instagram", "Facebook"):
        assert (v.platform == site).any()


@pytest.mark.skipif(not os.environ.get("LACABANA_TEST_PICKLE"), reason="set LACABANA_TEST_PICKLE to check a file")
def test_given_pickle_file_is_valid():
    rep = schema.verify_pickle(Path(os.environ["LACABANA_TEST_PICKLE"]), quiet=True)
    assert rep.ok, rep
