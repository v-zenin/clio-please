"""Catalog policy: only the ChatGPT category and confirmed in-stock items."""

from typing import Any

from clio.infrastructure.pallas import PallasClient, PallasError


async def available_catalog(
    client: PallasClient, *, stock_field: str | None
) -> list[dict[str, Any]]:
    # The supplied documentation does not name the stock field. Never guess.
    if not stock_field or not stock_field.strip():
        raise PallasError("Stock field must be verified before enabling the catalog")
    category_id = await client.chatgpt_category_id()
    rows = await client.products(category_id)
    available = []
    for row in rows:
        quantity = row.get(stock_field)
        if type(quantity) is not int or quantity < 0:
            raise PallasError("Unverified stock response schema")
        if quantity > 0:
            available.append(row)
    return available
