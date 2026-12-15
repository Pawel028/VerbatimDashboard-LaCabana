"""/admin/data: signed-in admins upload a new workbook straight to the server's data folder.

The workbook never goes into git. On Render it is saved on the persistent disk
(LACABANA_DATA_DIR). Only user names listed in DASHBOARD_ADMINS may upload.
"""
from __future__ import annotations

import hmac
import os
import secrets
import signal
from datetime import datetime
from html import escape
from pathlib import Path

import pandas as pd
from flask import Flask, request, session

from . import config

REQUIRED_SHEETS = {"google reviews"}
MAX_MB = 50


def _target_dir() -> Path:
    return config.DATA_DIR or (config.ROOT / "data")


def _page(body: str) -> str:
    return PAGE_HTML.format(body=body)


def _form(message: str = "", ok: bool = False) -> str:
    token = secrets.token_urlsafe(24)
    session["upload_csrf"] = token
    try:
        current = config.workbook_path()
        cur = (f"<p class='login-sub'>In use now: <b>{escape(current.name)}</b><br>"
               f"uploaded {datetime.fromtimestamp(current.stat().st_mtime):%d %b %Y %H:%M}</p>")
    except FileNotFoundError:
        cur = "<p class='login-sub'>No workbook on the server yet. Upload one to start the dashboard.</p>"
    note = ""
    if message:
        note = f'<div class="{"login-ok" if ok else "login-error"}" role="alert">{message}</div>'
    return _page(f"""
      <h2>Dashboard data</h2>{cur}{note}
      <form method="post" enctype="multipart/form-data" class="upload-form">
        <input type="hidden" name="csrf" value="{token}">
        <label for="workbook">La Cabana Social Comments workbook (.xlsx)</label>
        <input id="workbook" name="workbook" type="file" accept=".xlsx" required>
        <button type="submit">Upload and refresh</button>
      </form>
      <p class="login-foot"><a href="/">Back to the dashboard</a> · <a href="/logout">Sign out</a></p>""")


def _reload_workers() -> bool:
    """Under gunicorn, ask the master to restart its workers so they load the new file."""
    if "gunicorn" not in request.environ.get("SERVER_SOFTWARE", ""):
        return False
    try:
        os.kill(os.getppid(), signal.SIGHUP)
        return True
    except Exception:
        return False


def init_upload(server: Flask) -> None:
    server.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024

    @server.route("/admin/data", methods=["GET", "POST"])
    def admin_data():
        user = session.get("user")
        if not user:                      # the login guard normally catches this first
            return _page("<h2>Please sign in</h2><p><a href='/login'>Sign in</a></p>"), 401
        if user not in config.ADMINS:
            if not config.has_workbook():
                return _page("<h2>Almost ready</h2><p class='login-sub'>The dashboard data has not been loaded yet. "
                             "Please try again later.</p><p class='login-foot'><a href='/logout'>Sign out</a></p>"), 503
            return _page("<h2>Not allowed</h2><p class='login-sub'>Your account can view the dashboard "
                         "but cannot change its data.</p><p class='login-foot'><a href='/'>Back</a></p>"), 403
        if request.method == "GET":
            return _form()

        if not hmac.compare_digest(request.form.get("csrf", ""), session.get("upload_csrf", "")):
            return _form("The form expired. Please try again."), 400
        f = request.files.get("workbook")
        if not f or not f.filename.lower().endswith(".xlsx"):
            return _form("Please choose an .xlsx file."), 400
        folder = _target_dir()
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
        tmp = folder / f".upload-{secrets.token_hex(6)}.tmp"
        f.save(tmp)
        try:
            sheets = {s.strip().lower() for s in pd.ExcelFile(tmp).sheet_names}
        except Exception:
            tmp.unlink(missing_ok=True)
            return _form("That file could not be read as an Excel workbook."), 400
        missing = REQUIRED_SHEETS - sheets
        if missing:
            tmp.unlink(missing_ok=True)
            return _form(f"That workbook has no {', '.join(sorted(missing))} sheet."), 400
        final = folder / f"La Cabana Social Comments {stamp}.xlsx"
        tmp.replace(final)
        # keep the three newest uploads, remove older ones
        old = sorted(folder.glob(config.WORKBOOK_GLOB), key=lambda p: p.stat().st_mtime, reverse=True)[3:]
        for p in old:
            p.unlink(missing_ok=True)
        reloaded = _reload_workers()
        msg = (f"Uploaded <b>{escape(f.filename)}</b>. "
               + ("The dashboard is reloading with the new data; give it half a minute."
                  if reloaded else "Restart the app to load the new data."))
        return _form(msg, ok=True)


PAGE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data · La Cabana Guest Insights</title>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/style.css"><link rel="icon" href="/assets/favicon.svg">
</head><body class="login-body"><main class="login-wrap admin-wrap">
<section class="login-panel"><div class="login-form">
<img src="/assets/logo.svg" alt="La Cabana Beach &amp; Spa" class="login-logo-dark">
{body}
</div></section></main></body></html>"""
