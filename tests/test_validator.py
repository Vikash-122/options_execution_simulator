"""
tests/test_validator.py — Unit tests for order validation and state transitions.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from engine import Order, Leg, OptionType, Side, StrategyType, OrderStatus
from validator import validate_order, validate_leg
from broker import BrokerSimulator


# ── Helpers ────────────────────────────────────────────────────────────────────

def spy_call(strike=480.0, expiry="2026-09-18", qty=5, side=Side.BUY):
    return Leg(ticker="SPY", option_type=OptionType.CALL, side=side,
               strike=strike, expiry=expiry, quantity=qty, limit_price=3.50)

def spy_put(strike=480.0, expiry="2026-09-18", qty=5):
    return Leg(ticker="SPY", option_type=OptionType.PUT, side=Side.BUY,
               strike=strike, expiry=expiry, quantity=qty, limit_price=3.00)


# ── Leg validation ─────────────────────────────────────────────────────────────

class TestLegValidation:

    def test_valid_leg(self):
        ok, reason = validate_leg(spy_call())
        assert ok, reason

    def test_invalid_ticker(self):
        leg = spy_call()
        leg.ticker = "FAKESTOCK"
        ok, reason = validate_leg(leg)
        assert not ok
        assert "not in allowed list" in reason

    def test_invalid_expiry_format(self):
        leg = spy_call()
        leg.expiry = "19-09-2025"
        ok, reason = validate_leg(leg)
        assert not ok
        assert "YYYY-MM-DD" in reason

    def test_expired_contract(self):
        leg = spy_call()
        leg.expiry = "2020-01-01"
        ok, reason = validate_leg(leg)
        assert not ok
        assert "minimum is" in reason

    def test_negative_strike(self):
        leg = spy_call()
        leg.strike = -10.0
        ok, reason = validate_leg(leg)
        assert not ok
        assert "minimum allowed" in reason

    def test_zero_quantity(self):
        leg = spy_call()
        leg.quantity = 0
        ok, reason = validate_leg(leg)
        assert not ok
        assert "positive" in reason

    def test_quantity_exceeds_max(self):
        leg = spy_call()
        leg.quantity = 999
        ok, reason = validate_leg(leg)
        assert not ok
        assert "exceeds max" in reason


# ── Strategy validation ────────────────────────────────────────────────────────

class TestStrategyValidation:

    def test_valid_single(self):
        order = Order(strategy=StrategyType.SINGLE, legs=[spy_call()])
        ok, reason = validate_order(order)
        assert ok, reason

    def test_single_wrong_leg_count(self):
        order = Order(strategy=StrategyType.SINGLE, legs=[spy_call(), spy_put()])
        ok, reason = validate_order(order)
        assert not ok
        assert "requires 1 leg" in reason

    def test_valid_straddle(self):
        order = Order(strategy=StrategyType.STRADDLE, legs=[spy_call(), spy_put()])
        ok, reason = validate_order(order)
        assert ok, reason

    def test_straddle_mismatched_strikes(self):
        order = Order(
            strategy=StrategyType.STRADDLE,
            legs=[spy_call(strike=480), spy_put(strike=490)],
        )
        ok, reason = validate_order(order)
        assert not ok
        assert "same strike" in reason

    def test_straddle_two_calls(self):
        order = Order(
            strategy=StrategyType.STRADDLE,
            legs=[spy_call(), spy_call()],
        )
        ok, reason = validate_order(order)
        # duplicate legs check fires first
        assert not ok

    def test_duplicate_legs_rejected(self):
        order = Order(strategy=StrategyType.VERTICAL, legs=[spy_call(), spy_call()])
        ok, reason = validate_order(order)
        assert not ok
        assert "Duplicate" in reason

    def test_valid_iron_condor(self):
        order = Order(
            strategy=StrategyType.IRON_CONDOR,
            legs=[
                Leg("SPY", OptionType.PUT,  Side.BUY,  440.0, "2026-09-18", 2, 1.20),
                Leg("SPY", OptionType.PUT,  Side.SELL, 450.0, "2026-09-18", 2, 2.50),
                Leg("SPY", OptionType.CALL, Side.SELL, 510.0, "2026-09-18", 2, 2.30),
                Leg("SPY", OptionType.CALL, Side.BUY,  520.0, "2026-09-18", 2, 1.10),
            ],
        )
        ok, reason = validate_order(order)
        assert ok, reason

    def test_iron_condor_strikes_overlap(self):
        order = Order(
            strategy=StrategyType.IRON_CONDOR,
            legs=[
                Leg("SPY", OptionType.PUT,  Side.BUY,  510.0, "2026-09-18", 2, 1.20),
                Leg("SPY", OptionType.PUT,  Side.SELL, 500.0, "2026-09-18", 2, 2.50),
                Leg("SPY", OptionType.CALL, Side.SELL, 490.0, "2026-09-18", 2, 2.30),
                Leg("SPY", OptionType.CALL, Side.BUY,  480.0, "2026-09-18", 2, 1.10),
            ],
        )
        ok, reason = validate_order(order)
        assert not ok
        assert "below call strikes" in reason


# ── Broker state transitions ───────────────────────────────────────────────────

class TestBrokerStateTransitions:

    def setup_method(self):
        self.broker = BrokerSimulator()

    def test_submitted_order_reaches_terminal_state(self):
        order = Order(strategy=StrategyType.SINGLE, legs=[spy_call()])
        result = self.broker.submit(order)
        assert result.status in (
            OrderStatus.FILLED,
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.REJECTED,
        )

    def test_cancel_before_fill(self):
        # Create and immediately cancel before broker processes
        order = Order(strategy=StrategyType.SINGLE, legs=[spy_call()])
        self.broker._orders[order.order_id] = order  # register without filling
        cancelled = self.broker.cancel(order.order_id)
        assert cancelled.status == OrderStatus.CANCELLED

    def test_cancel_nonexistent_order(self):
        result = self.broker.cancel("DOESNOTEXIST")
        assert result is None

    def test_invalid_order_rejected_before_broker(self):
        from main import submit_order
        order = Order(
            strategy=StrategyType.SINGLE,
            legs=[Leg("FAKESTOCK", OptionType.CALL, Side.BUY, 100.0, "2026-09-18", 1)],
        )
        result = submit_order(self.broker, order)
        assert result.status == OrderStatus.REJECTED
        assert result.reject_reason is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
