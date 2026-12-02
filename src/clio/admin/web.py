"""Private, server-rendered administration interface. No public payment endpoints."""

import hmac
import secrets
from html import escape

from aiohttp import BasicAuth, web

from clio.config import Settings
from clio.infrastructure.store import STATUSES, TRANSITIONS, Store, StoreError

STORE = web.AppKey("store", Store)
CSRF = web.AppKey("csrf", str)


def e(value: object) -> str:
    return escape(str(value), quote=True)


def page(title: str, content: str) -> web.Response:
    return web.Response(
        text=f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<title>{e(title)}</title><body><nav><a href="/">Главная</a> ·
<a href="/orders">Заявки</a> · <a href="/audit">Журнал</a></nav>
<h1>{e(title)}</h1>{content}</body></html>""",
        content_type="text/html",
    )


def hidden(request: web.Request) -> str:
    return f'<input type="hidden" name="csrf" value="{e(request.app[CSRF])}">'


async def form(request: web.Request):
    data = await request.post()
    if not hmac.compare_digest(str(data.get("csrf", "")).encode(), request.app[CSRF].encode()):
        raise web.HTTPForbidden(text="Недействительный запрос")
    return data


def app(settings: Settings, store: Store) -> web.Application:
    if not settings.admin_password:
        raise ValueError("Set ADMIN_PASSWORD")
    password = settings.admin_password.get_secret_value()
    if len(password) < 16:
        raise ValueError("ADMIN_PASSWORD must be at least 16 characters")

    @web.middleware
    async def auth(request, handler):
        try:
            credentials = BasicAuth.decode(request.headers.get("Authorization", ""))
        except (ValueError, UnicodeError):
            credentials = None
        if (
            credentials is None
            or not hmac.compare_digest(credentials.login.encode(), b"admin")
            or not hmac.compare_digest(credentials.password.encode(), password.encode())
        ):
            return web.Response(status=401, headers={
                "WWW-Authenticate": 'Basic realm="Clio admin", charset="UTF-8"',
                "Cache-Control": "no-store",
            })
        response = await handler(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    application = web.Application(middlewares=[auth], client_max_size=8192)
    application[STORE] = store
    application[CSRF] = secrets.token_urlsafe(32)
    application.add_routes([
        web.get("/", dashboard), web.get("/orders", orders),
        web.get("/orders/{id}", order), web.post("/orders/{id}/status", status),
        web.post("/settings", change_settings), web.get("/audit", audit),
    ])
    return application


async def dashboard(request: web.Request):
    store = request.app[STORE]
    stats = store.stats()
    paused = store.get("paused", "0") == "1"
    counts = "".join(f"<li>{e(STATUSES[k])}: {v}</li>" for k, v in stats["requests"].items())
    rate = store.get("rate", "")
    return page("Clio, Please — управление", f"""
<p>Пользователи: {stats['users']}</p><ul>{counts}</ul>
<p>Это заявки, а не подтверждённые продажи или выручка.</p>
<p>Магазин: {'закрыт' if paused else 'открыт'}</p>
<form action="/settings" method="post">{hidden(request)}
<input type="hidden" name="key" value="paused">
<button name="value" value="{'0' if paused else '1'}">{'Открыть' if paused else 'Закрыть'}</button>
</form>
<form action="/settings" method="post">{hidden(request)}
<input type="hidden" name="key" value="rate">
<label>Курс USD/RUB <input name="value" value="{e(rate)}" required></label>
<button>Сохранить</button></form>
<p>Наценка и параметры поставщика задаются в конфигурации сервера.</p>""")


async def orders(request: web.Request):
    try:
        p = min(max(0, int(request.query.get("page", "0"))), 100000)
    except ValueError:
        raise web.HTTPBadRequest(text="Неверная страница") from None
    rows = request.app[STORE].requests(limit=51, offset=p * 50)
    body = "".join(
        f"<tr><td><a href='/orders/{r['id']}'>№{r['id']}</a></td>"
        f"<td>{e(r['created_at'])}</td><td>{e(r['user_id'])}</td>"
        f"<td>{e(r['username'] or '—')}</td><td>{e(STATUSES[r['status']])}</td>"
        f"<td>{e(r['rub'])} ₽ (${e(r['usd'])})</td></tr>" for r in rows[:50]
    )
    links = (f'<a href="/orders?page={p-1}">Назад</a> ' if p else "")
    if len(rows) > 50:
        links += f'<a href="/orders?page={p+1}">Далее</a>'
    return page("Заявки", f"""<table><thead><tr><th>ID</th><th>Дата UTC</th>
<th>Telegram ID</th><th>Username</th><th>Статус</th><th>Сумма</th></tr></thead>
<tbody>{body}</tbody></table><p>{links}</p>""")


def get_id(request):
    try:
        value = int(request.match_info["id"])
        if not 0 < value < 2**63:
            raise ValueError
        return value
    except ValueError:
        raise web.HTTPNotFound() from None


async def order(request: web.Request):
    r = request.app[STORE].get_request(get_id(request))
    if not r:
        raise web.HTTPNotFound()
    lines = "".join(
        f"<li>{e(item['name'])} × {e(item['quantity'])} — ${e(item['usd'])}</li>"
        for item in r["items"]
    )
    buttons = "".join(
        f'<button name="status" value="{e(s)}">{e(STATUSES[s])}</button> '
        for s in sorted(TRANSITIONS.get(r["status"], set()))
    )
    return page(f"Заявка №{r['id']}", f"""
<p>Telegram ID: {e(r['user_id'])}; @{e(r['username'] or '—')}</p>
<p>Статус: {e(STATUSES[r['status']])}</p><ul>{lines}</ul>
<p>Итого: {e(r['rub'])} ₽ (${e(r['usd'])})</p>
<form action="/orders/{r['id']}/status" method="post">{hidden(request)}{buttons}</form>""")


async def status(request: web.Request):
    rid = get_id(request)
    data = await form(request)
    try:
        request.app[STORE].set_status(rid, str(data.get("status", "")), "web:admin")
    except StoreError as exc:
        raise web.HTTPBadRequest(text=str(exc)) from None
    return web.HTTPSeeOther(location=f"/orders/{rid}")


async def change_settings(request: web.Request):
    data = await form(request)
    try:
        request.app[STORE].set(str(data.get("key", "")), str(data.get("value", "")), "web:admin")
    except StoreError as exc:
        raise web.HTTPBadRequest(text=str(exc)) from None
    return web.HTTPSeeOther(location="/")


async def audit(request: web.Request):
    rows = request.app[STORE].audit()
    body = "".join(
        f"<li>{e(r['created_at'])} UTC — {e(r['actor'])}: {e(r['action'])}</li>" for r in rows
    )
    return page("Последние действия", f"<ul>{body}</ul>")


def main():
    settings = Settings()
    web.run_app(app(settings, Store(settings.database_path)),
                host=settings.admin_bind, port=settings.admin_port, access_log=None)


if __name__ == "__main__":
    main()
