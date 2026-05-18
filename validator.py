"""
validator.py — Pre-submission validation for options orders.
Each leg is checked for: ticker, strike, expiry, side, quantity.
Strategy-level checks enforce correct leg counts and structure.
"""

import logging
from datetime import date, datetime
from typing import Tuple, List

import yaml

from engine import Leg, Order, OptionType, Side, StrategyType

logger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


CONFIG = load_config()
RISK   = CONFIG["risk_controls"]
TICKERS = set(CONFIG["allowed_tickers"])
STRATEGY_LEG_COUNTS = CONFIG["strategy_leg_counts"]


# ── Leg-level validation ───────────────────────────────────────────────────────

def _validate_ticker(leg: Leg) -> Tuple[bool, str]:
    if leg.ticker.upper() not in TICKERS:
        return False, f"Ticker '{leg.ticker}' not in allowed list: {sorted(TICKERS)}"
    return True, ""


def _validate_expiry(leg: Leg) -> Tuple[bool, str]:
    try:
        expiry_date = datetime.strptime(leg.expiry, "%Y-%m-%d").date()
    except ValueError:
        return False, f"Expiry '{leg.expiry}' is not in YYYY-MM-DD format"

    today = date.today()
    days_to_expiry = (expiry_date - today).days

    if days_to_expiry < RISK["min_days_to_expiry"]:
        return False, (
            f"Expiry '{leg.expiry}' is {days_to_expiry} days away — "
            f"minimum is {RISK['min_days_to_expiry']} day(s)"
        )
    if days_to_expiry > RISK["max_days_to_expiry"]:
        return False, (
            f"Expiry '{leg.expiry}' is {days_to_expiry} days away — "
            f"maximum is {RISK['max_days_to_expiry']} days"
        )
    return True, ""


def _validate_strike(leg: Leg) -> Tuple[bool, str]:
    if leg.strike < RISK["min_strike"]:
        return False, f"Strike {leg.strike} is below minimum allowed ({RISK['min_strike']})"
    return True, ""


def _validate_side(leg: Leg) -> Tuple[bool, str]:
    allowed = RISK["allowed_sides"]
    if leg.side.value not in allowed:
        return False, f"Side '{leg.side.value}' is not in allowed sides: {allowed}"
    return True, ""


def _validate_quantity(leg: Leg) -> Tuple[bool, str]:
    if leg.quantity <= 0:
        return False, f"Quantity must be positive, got {leg.quantity}"
    if leg.quantity > RISK["max_quantity_per_leg"]:
        return False, (
            f"Quantity {leg.quantity} exceeds max per leg ({RISK['max_quantity_per_leg']})"
        )
    return True, ""


def validate_leg(leg: Leg) -> Tuple[bool, str]:
    """Run all leg-level checks. Returns (is_valid, reason)."""
    checks = [
        _validate_ticker,
        _validate_expiry,
        _validate_strike,
        _validate_side,
        _validate_quantity,
    ]
    for check in checks:
        ok, reason = check(leg)
        if not ok:
            return False, reason
    return True, ""


# ── Strategy-level validation ──────────────────────────────────────────────────

def _validate_leg_count(order: Order) -> Tuple[bool, str]:
    expected = STRATEGY_LEG_COUNTS.get(order.strategy.value)
    actual   = len(order.legs)
    if expected and actual != expected:
        return False, (
            f"Strategy '{order.strategy.value}' requires {expected} leg(s), got {actual}"
        )
    if actual > RISK["max_legs"]:
        return False, f"Order has {actual} legs — maximum allowed is {RISK['max_legs']}"
    return True, ""


def _validate_straddle_structure(order: Order) -> Tuple[bool, str]:
    """Straddle: one call + one put, same ticker + strike + expiry."""
    if order.strategy != StrategyType.STRADDLE:
        return True, ""
    legs = order.legs
    if {legs[0].option_type, legs[1].option_type} != {OptionType.CALL, OptionType.PUT}:
        return False, "Straddle must have one CALL and one PUT leg"
    if legs[0].strike != legs[1].strike:
        return False, "Straddle legs must share the same strike"
    if legs[0].expiry != legs[1].expiry:
        return False, "Straddle legs must share the same expiry"
    return True, ""


def _validate_iron_condor_structure(order: Order) -> Tuple[bool, str]:
    """Iron condor: sell put, buy put (lower), sell call, buy call (higher).
    Simplified check: must have 2 puts + 2 calls, all same expiry."""
    if order.strategy != StrategyType.IRON_CONDOR:
        return True, ""
    legs  = order.legs
    puts  = [l for l in legs if l.option_type == OptionType.PUT]
    calls = [l for l in legs if l.option_type == OptionType.CALL]
    if len(puts) != 2 or len(calls) != 2:
        return False, "Iron condor requires exactly 2 PUT legs and 2 CALL legs"
    expiries = {l.expiry for l in legs}
    if len(expiries) != 1:
        return False, f"Iron condor legs must share the same expiry, got: {expiries}"
    # put strikes: one sold (higher) one bought (lower)
    put_strikes = sorted(l.strike for l in puts)
    call_strikes = sorted(l.strike for l in calls)
    if put_strikes[1] >= call_strikes[0]:
        return False, (
            f"Iron condor put strikes {put_strikes} must be entirely below "
            f"call strikes {call_strikes}"
        )
    return True, ""


def _validate_duplicate_legs(order: Order) -> Tuple[bool, str]:
    """Reject orders where two legs are identical (same ticker/type/side/strike/expiry)."""
    seen = set()
    for leg in order.legs:
        key = (leg.ticker, leg.option_type, leg.side, leg.strike, leg.expiry)
        if key in seen:
            return False, f"Duplicate leg detected: {key}"
        seen.add(key)
    return True, ""


def validate_order(order: Order) -> Tuple[bool, str]:
    """Run all leg + strategy checks. Returns (is_valid, reason)."""
    # Leg-level checks
    for i, leg in enumerate(order.legs):
        ok, reason = validate_leg(leg)
        if not ok:
            return False, f"Leg {i+1} invalid — {reason}"

    # Strategy-level checks
    strategy_checks = [
        _validate_leg_count,
        _validate_duplicate_legs,
        _validate_straddle_structure,
        _validate_iron_condor_structure,
    ]
    for check in strategy_checks:
        ok, reason = check(order)
        if not ok:
            return False, reason

    return True, ""
