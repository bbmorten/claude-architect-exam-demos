"""Order pricing helpers."""
def subtotal(items: list[dict]) -> float:
    return sum(i["price"] * i["qty"] for i in items)


def with_tax(amount: float, rate: float) -> float:
    return round(amount * (1 + rate), 2)
