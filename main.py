"""
main.py — Options Trade Execution Simulator
Demonstrates single, vertical spread, straddle, and iron condor order flows
with full validation, state transitions, and reconciliation reporting.

Usage:
    python main.py
"""

import logging
from engine import Order, Leg, OptionType, Side, StrategyType
from validator import validate_order
from broker import BrokerSimulator
from reconciliation import export_reports

logger = logging.getLogger(__name__)


def submit_order(broker: BrokerSimulator, order: Order) -> Order:
    """Validate then submit an order. Rejects locally if validation fails."""
    from engine import OrderStatus
    ok, reason = validate_order(order)
    if not ok:
        order.status       = OrderStatus.REJECTED
        order.reject_reason = reason
        logger.error("VALIDATION FAILED | id=%s | %s", order.order_id, reason)
        return order
    return broker.submit(order)


def main():
    broker = BrokerSimulator()

    print("\n" + "=" * 60)
    print("OPTIONS TRADE EXECUTION SIMULATOR")
    print("=" * 60)

    # ── 1. Single leg — buy SPY call ──────────────────────────────────────────
    print("\n[1] Single Leg — Buy SPY Call")
    order1 = Order(
        strategy=StrategyType.SINGLE,
        legs=[
            Leg(ticker="SPY", option_type=OptionType.CALL, side=Side.BUY,
                strike=480.0, expiry="2026-09-18", quantity=5, limit_price=3.50),
        ],
    )
    submit_order(broker, order1)

    # ── 2. Vertical spread — bull call spread on AAPL ────────────────────────
    print("\n[2] Vertical Spread — AAPL Bull Call Spread")
    order2 = Order(
        strategy=StrategyType.VERTICAL,
        legs=[
            Leg(ticker="AAPL", option_type=OptionType.CALL, side=Side.BUY,
                strike=200.0, expiry="2026-08-21", quantity=10, limit_price=5.20),
            Leg(ticker="AAPL", option_type=OptionType.CALL, side=Side.SELL,
                strike=210.0, expiry="2026-08-21", quantity=10, limit_price=2.10),
        ],
    )
    submit_order(broker, order2)

    # ── 3. Straddle — TSLA ATM straddle ──────────────────────────────────────
    print("\n[3] Straddle — TSLA ATM")
    order3 = Order(
        strategy=StrategyType.STRADDLE,
        legs=[
            Leg(ticker="TSLA", option_type=OptionType.CALL, side=Side.BUY,
                strike=250.0, expiry="2026-07-17", quantity=3, limit_price=12.00),
            Leg(ticker="TSLA", option_type=OptionType.PUT, side=Side.BUY,
                strike=250.0, expiry="2026-07-17", quantity=3, limit_price=11.50),
        ],
    )
    submit_order(broker, order3)

    # ── 4. Iron condor — SPY ─────────────────────────────────────────────────
    print("\n[4] Iron Condor — SPY")
    order4 = Order(
        strategy=StrategyType.IRON_CONDOR,
        legs=[
            # Put spread (lower)
            Leg(ticker="SPY", option_type=OptionType.PUT, side=Side.BUY,
                strike=440.0, expiry="2026-09-18", quantity=2, limit_price=1.20),
            Leg(ticker="SPY", option_type=OptionType.PUT, side=Side.SELL,
                strike=450.0, expiry="2026-09-18", quantity=2, limit_price=2.50),
            # Call spread (upper)
            Leg(ticker="SPY", option_type=OptionType.CALL, side=Side.SELL,
                strike=510.0, expiry="2026-09-18", quantity=2, limit_price=2.30),
            Leg(ticker="SPY", option_type=OptionType.CALL, side=Side.BUY,
                strike=520.0, expiry="2026-09-18", quantity=2, limit_price=1.10),
        ],
    )
    submit_order(broker, order4)

    # ── 5. Validation rejection — wrong ticker ────────────────────────────────
    print("\n[5] Rejection Test — Invalid Ticker")
    order5 = Order(
        strategy=StrategyType.SINGLE,
        legs=[
            Leg(ticker="FAKESTOCK", option_type=OptionType.CALL, side=Side.BUY,
                strike=100.0, expiry="2026-09-18", quantity=1),
        ],
    )
    submit_order(broker, order5)

    # ── 6. Validation rejection — wrong quantity ──────────────────────────────
    print("\n[6] Rejection Test — Quantity Exceeds Max")
    order6 = Order(
        strategy=StrategyType.SINGLE,
        legs=[
            Leg(ticker="QQQ", option_type=OptionType.PUT, side=Side.BUY,
                strike=400.0, expiry="2026-09-18", quantity=500),
        ],
    )
    submit_order(broker, order6)

    # ── 7. Cancel — register order then cancel before fill ────────────────────
    print("\n[7] Cancel Order")
    order7 = Order(
        strategy=StrategyType.SINGLE,
        legs=[
            Leg(ticker="NVDA", option_type=OptionType.CALL, side=Side.BUY,
                strike=900.0, expiry="2026-10-16", quantity=1, limit_price=25.00),
        ],
    )
    # Register in broker book without filling, then cancel
    broker._orders[order7.order_id] = order7
    broker.cancel(order7.order_id)

    # ── Reconciliation report ─────────────────────────────────────────────────
    print("\n[8] Generating Reconciliation Reports...")
    export_reports(broker.all_orders())


if __name__ == "__main__":
    main()
