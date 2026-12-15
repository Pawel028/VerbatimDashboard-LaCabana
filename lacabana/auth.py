"""Session login in front of the whole Dash app.

Every request except the login page and its static files needs a signed-in
session. Passwords are stored only as hashes (see set_password.py).
"""
from __future__ import annotations

import hmac
import os
import secrets
import time
from datetime import timedelta
from html import escape

from flask import Flask, jsonify, redirect, request, session
from werkzeug.security import check_password_hash

from . import config

# Failed attempts per client address: 5 tries, then a 5-minute pause.
_MAX_TRIES, _LOCK_SECONDS = 5, 300
_failures: dict[str, list[float]] = {}

PUBLIC_PATHS = ("/login", "/assets/", "/favicon.ico")

# A dummy hash so unknown user names take as long to check as known ones.
_DUMMY_HASH = "pbkdf2:sha256:600000$x$" + "0" * 64


def _client() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()


def _locked(client: str) -> bool:
    now = time.time()
    recent = [t for t in _failures.get(client, []) if now - t < _LOCK_SECONDS]
    _failures[client] = recent
    return len(recent) >= _MAX_TRIES


def _login_page(error: str = "", user: str = "") -> str:
    token = secrets.token_urlsafe(24)
    session["csrf"] = token
    err = f'<div class="login-error" role="alert">{escape(error)}</div>' if error else ""
    return LOGIN_HTML.format(error=err, csrf=token, user=escape(user))


def init_auth(server: Flask) -> None:
    secret = config.SECRET_KEY
    if not secret:
        secret = secrets.token_hex(32)
        print("WARNING: SECRET_KEY is not set; sessions end when the app restarts. "
              "Run `python set_password.py` to create one.")
    server.secret_key = secret
    server.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),   # HTTPS only when hosted
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=config.SESSION_MINUTES),
    )
    if not config.users():
        print("WARNING: no DASHBOARD_USERS configured, nobody can sign in. "
              "Run `python set_password.py` first.")

    @server.before_request
    def _require_login():
        path = request.path
        if path.startswith(PUBLIC_PATHS):
            return None
        if session.get("user"):
            session.permanent = True
            return None
        if path.startswith("/_dash") or request.method != "GET":
            return jsonify(error="Signed out. Reload the page to sign in."), 401
        return redirect("/login")

    @server.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            if session.get("user"):
                return redirect("/")
            return _login_page()

        client = _client()
        user = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "")):
            return _login_page("Your sign-in form expired. Please try again.", user), 400
        if _locked(client):
            return _login_page("Too many attempts. Please wait a few minutes and try again.", user), 429

        stored = config.users().get(user)
        ok = check_password_hash(stored or _DUMMY_HASH, password) and stored is not None
        if not ok:
            _failures.setdefault(client, []).append(time.time())
            return _login_page("That user name and password don't match.", user), 401

        _failures.pop(client, None)
        session.clear()
        session["user"] = user
        session.permanent = True
        return redirect("/")

    @server.route("/logout")
    def logout():
        session.clear()
        return redirect("/login")


LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · La Cabana Guest Insights</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/style.css">
<link rel="icon" href="/assets/favicon.svg">
</head>
<body class="login-body">
<main class="login-wrap">
  <section class="login-hero" aria-hidden="true">
    <div class="login-hero-inner">
      <img src="/assets/logo-light.svg" alt="" class="login-logo">
      <h1>Every guest has a story.<br>Here is what they are saying.</h1>
      <p>Google reviews, Instagram and Facebook conversations about
         La Cabana Beach &amp; Spa, Ashwem, North Goa, in one place.</p>
    </div>
    <svg class="login-waves" viewBox="0 0 1200 160" preserveAspectRatio="none">
      <path d="M0,80 C200,140 400,20 600,70 C800,120 1000,40 1200,90 L1200,160 L0,160 Z" fill="rgba(255,255,255,0.10)"/>
      <path d="M0,110 C250,60 450,150 700,105 C900,70 1050,130 1200,110 L1200,160 L0,160 Z" fill="rgba(255,255,255,0.16)"/>
    </svg>
  </section>
  <section class="login-panel">
    <form method="post" action="/login" class="login-form" autocomplete="on">
      <img src="/assets/logo.svg" alt="La Cabana Beach &amp; Spa" class="login-logo-dark">
      <h2>Guest Insights</h2>
      <p class="login-sub">Sign in to your dashboard</p>
      {error}
      <input type="hidden" name="csrf" value="{csrf}">
      <label for="username">User name</label>
      <input id="username" name="username" type="text" value="{user}" required autofocus autocomplete="username">
      <label for="password">Password</label>
      <input id="password" name="password" type="password" required autocomplete="current-password">
      <button type="submit">Sign in</button>
      <p class="login-foot">Confidential. For La Cabana management only.</p>
    </form>
  </section>
</main>
</body>
</html>
"""
