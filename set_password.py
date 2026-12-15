"""Create or update a dashboard login and write it to .env.

Usage:  python set_password.py            (asks for user name and password)
"""
import getpass
import secrets
from pathlib import Path

from werkzeug.security import generate_password_hash

ENV = Path(__file__).resolve().parent / ".env"


def read_env() -> list[str]:
    return ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []


def main() -> None:
    user = input("User name [lacabana]: ").strip() or "lacabana"
    while True:
        pw = getpass.getpass("Password (min 10 characters): ")
        if len(pw) < 10:
            print("Too short, try again.")
            continue
        if pw != getpass.getpass("Repeat password: "):
            print("Passwords differ, try again.")
            continue
        break
    pw_hash = generate_password_hash(pw)

    lines = read_env()
    keys = {l.split("=", 1)[0]: i for i, l in enumerate(lines) if "=" in l and not l.startswith("#")}
    users = {}
    if "DASHBOARD_USERS" in keys:
        raw = lines[keys["DASHBOARD_USERS"]].split("=", 1)[1]
        for part in raw.split(";"):
            if "=" in part:
                n, _, h = part.partition("=")
                users[n.strip()] = h.strip()
    users[user] = pw_hash
    entry = "DASHBOARD_USERS=" + ";".join(f"{n}={h}" for n, h in users.items())
    if "DASHBOARD_USERS" in keys:
        lines[keys["DASHBOARD_USERS"]] = entry
    else:
        lines.append(entry)
    if "SECRET_KEY" not in keys:
        lines.append(f"SECRET_KEY={secrets.token_hex(32)}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved login '{user}' to {ENV}")


if __name__ == "__main__":
    main()
