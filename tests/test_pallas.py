import asyncio
from decimal import Decimal

import httpx
import pytest

from clio.application.catalog import available_catalog
from clio.domain.resale_pricing import display_rub, resale_total_usd
from clio.infrastructure.pallas import PallasClient, PallasError


def test_catalog_filters_and_paginates():
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.headers["authorization"] == "Bearer test-only"
        if request.url.path == "/v1/categories":
            return httpx.Response(200, json={"data": [{"id": 27, "name": "ChatGPT"}]})
        assert request.url.path == "/v1/products"
        assert request.url.params["category_id"] == "27"
        offset = request.url.params["offset"]
        return httpx.Response(200, json={
            "data": [{"id": 1, "example_stock": 0}] if offset == "0"
            else [{"id": 2, "example_stock": 3}],
            "pagination": {"has_more": offset == "0"},
        })

    async def run():
        async with PallasClient("test-only", transport=httpx.MockTransport(respond)) as client:
            assert await available_catalog(client, stock_field="example_stock") == [
                {"id": 2, "example_stock": 3}
            ]

    asyncio.run(run())


def test_missing_stock_configuration_fails_closed():
    def respond(request: httpx.Request) -> httpx.Response:
        pytest.fail("Unconfigured catalog must not call API")

    async def run():
        async with PallasClient("test-only", transport=httpx.MockTransport(respond)) as client:
            with pytest.raises(PallasError):
                await available_catalog(client, stock_field=None)

    asyncio.run(run())


def test_markup():
    assert resale_total_usd(Decimal("8.14"), 2) == Decimal("12.14")
    assert display_rub(Decimal("6.07"), Decimal("90")) == Decimal("546")
