import asyncio
import json
from decimal import Decimal

import httpx

from clio.application.shop import Shop
from clio.config import Settings
from clio.infrastructure.pallas import PallasClient
from clio.infrastructure.store import Store


def test_cart_quotes_not_purchases(tmp_path):
    settings = Settings(
        pallas_api_key="test", pallas_stock_field="example_stock", pallas_price_currency="USD",
        usd_rub_rate=Decimal("90"), markup_usd=Decimal("2"),
    )
    shop = Shop(settings, Store(tmp_path / "test.sqlite3"))
    product = {
        "id": 7, "name": "ChatGPT demo", "price": "3.01", "example_stock": 5,
        "is_variable_pricing": True, "min_quantity": 2, "max_quantity": 4,
    }

    def respond(request):
        path = request.url.path
        if request.method == "POST":
            assert path == "/v1/orders/quote"
            assert json.loads(request.content) == {"product_id": 7, "quantity": 2}
            return httpx.Response(200, json={"data": {"total": "5.50"}})
        if path == "/v1/categories":
            return httpx.Response(200, json={"data": [{"id": 12, "name": "ChatGPT"}]})
        if path == "/v1/products":
            return httpx.Response(
                200, json={"data": [product], "pagination": {"has_more": False}}
            )
        assert path == "/v1/products/7"
        return httpx.Response(200, json={"data": product})

    async def run():
        async with PallasClient("test", transport=httpx.MockTransport(respond)) as client:
            lines, usd, rub = await shop.quote_cart(client, {7: 2})
            assert lines[0]["supplier_total"] == "5.50"
            assert usd == Decimal("9.50")
            assert rub == Decimal("855")

    asyncio.run(run())
