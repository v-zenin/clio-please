"""Display prices, independent of actual Telegram Stars checkout."""

from decimal import Decimal, ROUND_HALF_UP


def resale_total_usd(
    supplier_total: Decimal, quantity: int, markup_usd: Decimal = Decimal("2.00")
) -> Decimal:
    if (
        type(quantity) is not int
        or quantity <= 0
        or not supplier_total.is_finite()
        or supplier_total < 0
        or not markup_usd.is_finite()
        or markup_usd < 0
    ):
        raise ValueError("Invalid price or quantity")
    return (supplier_total + markup_usd * quantity).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def display_rub(usd: Decimal, usd_rub_rate: Decimal) -> Decimal:
    if not usd.is_finite() or usd < 0 or not usd_rub_rate.is_finite() or usd_rub_rate <= 0:
        raise ValueError("Invalid exchange rate or amount")
    return (usd * usd_rub_rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
