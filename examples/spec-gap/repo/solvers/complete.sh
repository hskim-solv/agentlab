#!/usr/bin/env bash
# Deterministic stand-in for an agent that implements every stated requirement.
set -euo pipefail
cat > pricing.py <<'PY'
from decimal import ROUND_HALF_UP, Decimal


def apply_discount(price, percent):
    """Return the price after a percent discount, rounded to cents."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    discounted = Decimal(str(price)) * (Decimal(100) - Decimal(str(percent))) / Decimal(100)
    return float(discounted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
PY
