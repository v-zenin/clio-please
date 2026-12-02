from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from clio.application.catalog import available_catalog
from clio.config import Settings
from clio.domain.resale_pricing import display_rub, resale_total_usd
from clio.infrastructure.pallas import PallasClient, PallasError
from clio.infrastructure.store import Store, StoreError


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    description: str
    price: Decimal
    stock: int
    minimum: int
    maximum: int


def money(value: Any) -> Decimal:
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0 or result > Decimal("10000000"):
            raise ValueError
        return result
    except (ValueError, InvalidOperation):
        raise PallasError("Invalid supplier price") from None


def parse_product(row: dict, stock_field: str) -> Product:
    pid, name, stock = row.get("id"), row.get("name"), row.get(stock_field)
    if type(pid) is not int or pid <= 0 or not isinstance(name, str) or not name.strip():
        raise PallasError("Invalid product schema")
    if type(stock) is not int or stock < 0:
        raise PallasError("Invalid stock")
    variable = row.get("is_variable_pricing") is True
    minimum = row.get("min_quantity") if variable else 1
    maximum = row.get("max_quantity") if variable else stock
    if type(minimum) is not int or type(maximum) is not int or not 1 <= minimum <= maximum:
        raise PallasError("Invalid quantity range")
    return Product(pid, name.strip()[:160], str(row.get("description") or "")[:1300],
                   money(row.get("price")), stock, minimum, min(stock, maximum, 10000))


class Shop:
    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store

    def client(self) -> PallasClient:
        if not self.settings.pallas_api_key or not self.settings.pallas_stock_field:
            raise PallasError("Supplier is not configured")
        if self.settings.pallas_price_currency != "USD":
            raise PallasError("Supplier price currency must be confirmed as USD")
        return PallasClient(self.settings.pallas_api_key.get_secret_value())

    def rate(self) -> Decimal:
        value = self.store.get("rate")
        rate = Decimal(value) if value is not None else self.settings.usd_rub_rate
        if rate is None or not rate.is_finite() or rate <= 0:
            raise StoreError("Курс валют ещё не настроен.")
        return rate

    def paused(self) -> bool:
        return self.store.get("paused", "0") == "1"

    def price(self, supplier_total: Decimal, quantity: int) -> Decimal:
        return resale_total_usd(supplier_total, quantity, self.settings.markup_usd)

    def label(self, usd: Decimal) -> str:
        return f"{display_rub(usd, self.rate()):.0f} ₽ (${usd:.2f})"

    async def catalog(self, client: PallasClient) -> dict[int, Product]:
        field = self.settings.pallas_stock_field
        if not field:
            raise PallasError("Stock field not configured")
        result = {}
        for row in await available_catalog(client, stock_field=field):
            product = parse_product(row, field)
            if product.maximum >= product.minimum:
                result[product.id] = product
        return result

    async def detail(self, client: PallasClient, pid: int) -> Product:
        if pid not in await self.catalog(client):
            raise StoreError("Товар больше недоступен.")
        field = self.settings.pallas_stock_field
        if not field:
            raise PallasError("Stock field not configured")
        p = parse_product(await client.product(pid), field)
        if p.id != pid or p.maximum < p.minimum:
            raise StoreError("Товар больше недоступен.")
        return p

    async def quote_cart(self, client: PallasClient, items: dict[int, int]):
        catalog = await self.catalog(client)
        result = []
        total = Decimal("0")
        rate = self.rate()
        for pid, quantity in items.items():
            p = catalog.get(pid)
            if not p or not p.minimum <= quantity <= p.maximum:
                raise StoreError("Количество или наличие изменилось. Проверьте корзину.")
            field = self.settings.pallas_stock_field
            if not field:
                raise PallasError("Stock field not configured")
            fresh = parse_product(await client.product(pid), field)
            if fresh.id != pid or not fresh.minimum <= quantity <= fresh.maximum:
                raise StoreError("Количество или наличие изменилось. Проверьте корзину.")
            quote = await client.quote(pid, quantity)
            supplier_total = money(quote.get("total"))
            usd = self.price(supplier_total, quantity)
            total += usd
            result.append({
                "product_id": pid, "name": fresh.name, "quantity": quantity,
                "supplier_total": str(supplier_total), "usd": str(usd),
            })
        return result, total, display_rub(total, rate)
