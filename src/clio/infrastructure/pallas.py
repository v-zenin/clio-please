"""Read-only Pallas Partner API v1 adapter (including non-mutating quotes).

Only documented endpoints are used. No production order or top-up methods.
"""

from decimal import Decimal
from typing import Any

import httpx


class PallasError(RuntimeError):
    """Safe error without credentials or supplier response bodies."""


class PallasClient:
    def __init__(
        self, api_key: str, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        if not api_key.strip():
            raise ValueError("Pallas API key is required")
        self._http = httpx.AsyncClient(
            base_url="https://api.pallass.store",
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            timeout=httpx.Timeout(10.0, connect=5.0),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    async def __aenter__(self) -> "PallasClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def _get(self, path: str, **params: Any) -> dict[str, Any]:
        try:
            response = await self._http.get(path, params=params)
            response.raise_for_status()
            body = response.json(parse_float=Decimal)
        except httpx.HTTPStatusError as exc:
            raise PallasError(f"Pallas HTTP {exc.response.status_code}") from None
        except (httpx.RequestError, ValueError):
            raise PallasError("Pallas unavailable or invalid response") from None
        if not isinstance(body, dict) or "data" not in body:
            raise PallasError("Unexpected Pallas response")
        return body

    async def categories(self) -> list[dict[str, Any]]:
        return _rows((await self._get("/v1/categories"))["data"])

    async def chatgpt_category_id(self) -> int:
        matches = [
            row for row in await self.categories()
            if isinstance(row.get("name"), str)
            and row["name"].strip().casefold() == "chatgpt"
        ]
        if len(matches) != 1:
            raise PallasError("ChatGPT category missing or ambiguous")
        category_id = matches[0].get("id")
        if type(category_id) is not int or category_id <= 0:
            raise PallasError("Invalid category ID")
        return category_id

    async def products(self, category_id: int) -> list[dict[str, Any]]:
        if type(category_id) is not int or category_id <= 0:
            raise ValueError("Invalid category ID")
        result: list[dict[str, Any]] = []
        offset = 0
        for _ in range(100):
            page = await self._get(
                "/v1/products", category_id=category_id, limit=100, offset=offset
            )
            rows = _rows(page["data"])
            result.extend(rows)
            pagination = page.get("pagination")
            if not isinstance(pagination, dict):
                raise PallasError("Missing pagination")
            if pagination.get("has_more") is False:
                return result
            if pagination.get("has_more") is not True or not rows:
                raise PallasError("Invalid pagination")
            offset += 100
        raise PallasError("Pagination limit exceeded")

    async def product(self, product_id: int) -> dict[str, Any]:
        if type(product_id) is not int or product_id <= 0:
            raise ValueError("Invalid product ID")
        data = (await self._get(f"/v1/products/{product_id}"))["data"]
        if not isinstance(data, dict):
            raise PallasError("Invalid product")
        return data

    async def quote(self, product_id: int, quantity: int) -> dict[str, Any]:
        if type(product_id) is not int or product_id <= 0 or type(quantity) is not int or quantity <= 0:
            raise ValueError("Invalid quote request")
        try:
            response = await self._http.post(
                "/v1/orders/quote", json={"product_id": product_id, "quantity": quantity}
            )
            response.raise_for_status()
            body = response.json(parse_float=Decimal)
        except httpx.HTTPStatusError as exc:
            raise PallasError(f"Pallas HTTP {exc.response.status_code}") from None
        except (httpx.RequestError, ValueError):
            raise PallasError("Pallas quote unavailable") from None
        if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
            raise PallasError("Invalid quote response")
        return body["data"]

    async def balance(self) -> Any:
        return (await self._get("/v1/me/balance"))["data"]

    async def payment_methods(self) -> Any:
        return (await self._get("/v1/balance/payment-methods"))["data"]


def _rows(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise PallasError("Invalid list response")
    return data
