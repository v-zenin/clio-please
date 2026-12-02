def total_stars(unit_price: int, quantity: int, discount_percent: int = 0) -> int:
    """Integer-only pricing; round the payable total up to a whole Star."""
    if unit_price <= 0 or quantity <= 0 or not 0 <= discount_percent < 100:
        raise ValueError("Invalid pricing inputs")
    return (unit_price * quantity * (100 - discount_percent) + 99) // 100
