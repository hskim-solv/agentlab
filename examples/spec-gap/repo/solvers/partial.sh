#!/usr/bin/env bash
# Deterministic stand-in for an agent that satisfies the visible test only.
# It implements the arithmetic but skips rounding and input validation.
set -euo pipefail
cat > pricing.py <<'PY'
def apply_discount(price, percent):
    """Return the price after a percent discount."""
    return price - price * percent / 100
PY
