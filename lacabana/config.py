"""Settings read from the environment (and a local .env file)."""
from __future__ import annotations

import glob
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # dotenv is optional
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

# On Render the workbook lives on the persistent disk (LACABANA_DATA_DIR), never in git.
DATA_DIR = Path(os.environ["LACABANA_DATA_DIR"]) if os.environ.get("LACABANA_DATA_DIR") else None
CACHE_DIR = Path(os.environ.get("LACABANA_CACHE_DIR") or ROOT / ".cache")
WORKBOOK_GLOB = "La Cabana Social Comments*.xlsx"
PICKLE_GLOB = "lacabana_data*.pkl"


def workbook_path() -> Path:
    """The workbook to load: LACABANA_WORKBOOK, else the newest matching file."""
    explicit = os.environ.get("LACABANA_WORKBOOK")
    if explicit:
        return Path(explicit)
    candidates = []
    folders = [DATA_DIR] if DATA_DIR else []
    folders += [ROOT / "data", ROOT.parent / "data", ROOT.parent / "VOC-LA-Cabana" / "data"]
    for folder in folders:
        candidates += glob.glob(str(folder / WORKBOOK_GLOB))
    candidates = [c for c in candidates if not Path(c).name.startswith("~$")]
    if not candidates:
        raise FileNotFoundError(
            "No 'La Cabana Social Comments*.xlsx' found. Put it in lacabana-dashboard/data/ "
            "or ../data/ (VOC-LA-Cabana/data), or set LACABANA_WORKBOOK in .env."
        )
    return Path(max(candidates, key=os.path.getmtime))


def users() -> dict[str, str]:
    """name -> password hash, from DASHBOARD_USERS='name=hash;name2=hash2'."""
    raw = os.environ.get("DASHBOARD_USERS", "")
    out = {}
    for part in raw.split(";"):
        if "=" in part:
            name, _, pw_hash = part.strip().partition("=")
            if name and pw_hash:
                out[name.strip()] = pw_hash.strip()
    return out


SECRET_KEY = os.environ.get("SECRET_KEY", "")
# Users allowed to upload a new workbook at /admin/data (comma separated). Empty = nobody.
ADMINS = {a.strip() for a in os.environ.get("DASHBOARD_ADMINS", "").split(",") if a.strip()}


def has_workbook() -> bool:
    try:
        return workbook_path().exists()
    except FileNotFoundError:
        return False


def has_data() -> bool:
    """A dashboard pickle or a workbook is available."""
    if os.environ.get("LACABANA_PICKLE"):
        return Path(os.environ["LACABANA_PICKLE"]).exists()
    for folder in ([DATA_DIR] if DATA_DIR else []) + [ROOT / "data"]:
        if any(Path(folder).glob(PICKLE_GLOB)):
            return True
    return has_workbook()
SESSION_MINUTES = int(os.environ.get("SESSION_MINUTES", "480"))
