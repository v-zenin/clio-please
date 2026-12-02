import asyncio

from aiohttp import BasicAuth
from aiohttp.test_utils import TestClient, TestServer

from clio.admin.web import CSRF, app
from clio.config import Settings
from clio.infrastructure.store import Store


def test_auth_and_csrf(tmp_path):
    password = "test-only-password-123"
    db = Store(tmp_path / "admin.sqlite3")
    application = app(Settings(admin_password=password), db)

    async def run():
        async with TestClient(TestServer(application)) as client:
            assert (await client.get("/")).status == 401
            headers = {"Authorization": BasicAuth("admin", password).encode()}
            assert (await client.get("/", headers=headers)).status == 200
            response = await client.post(
                "/settings", data={"key": "paused", "value": "1"},
                headers=headers, allow_redirects=False,
            )
            assert response.status == 403
            response = await client.post(
                "/settings", data={
                    "csrf": application[CSRF], "key": "paused", "value": "1"
                }, headers=headers, allow_redirects=False,
            )
            assert response.status == 303
            assert db.get("paused") == "1"

    asyncio.run(run())
