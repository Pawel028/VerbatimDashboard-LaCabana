"""Production entry point: gunicorn wsgi:app

Starts even when no workbook is on the server yet (first deploy on Render): then only
the sign-in page and /admin/data work, and the dashboard loads as soon as a workbook
has been uploaded.
"""
from __future__ import annotations

import threading

from flask import Flask, redirect

from lacabana import config
from lacabana.auth import init_auth
from lacabana.upload import init_upload


def _setup_app() -> Flask:
    setup = Flask(__name__, static_folder=str(config.ROOT / "assets"), static_url_path="/assets")
    init_auth(setup)
    init_upload(setup)

    @setup.route("/")
    @setup.route("/<path:_any>")
    def to_upload(_any=None):
        return redirect("/admin/data")
    return setup


class _Dispatcher:
    def __init__(self):
        self._real = None
        self._setup = None
        self._lock = threading.Lock()

    def _app(self):
        if self._real is None and config.has_workbook():
            with self._lock:
                if self._real is None:
                    import app as dashboard   # builds the data on import
                    self._real = dashboard.server
        if self._real is not None:
            return self._real
        if self._setup is None:
            self._setup = _setup_app()
        return self._setup

    def __call__(self, environ, start_response):
        return self._app()(environ, start_response)


app = _Dispatcher()
