"""Public Telegram contact links. Never create payment requests here."""

import re

_USERNAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{4,31}", re.ASCII)


def admin_contact_url(username: str | None) -> str | None:
    if username is None:
        return None
    name = username.strip().removeprefix("@")
    if not _USERNAME.fullmatch(name):
        return None
    return f"https://t.me/{name}"
