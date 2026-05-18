"""
broker.py — Simulated broker execution layer.
Manages order state transitions: submitted → filled / partially_filled / rejected / cancelled.
Simulates realistic fill prices using configurable fill probability and latency.
"""

import random
import logging
import time
from datetime import datetime
from typing import Dict, Optional

import yaml

from engine import Order, OrderStatus, Leg

logger = logging.getLogger(__name__)


def _load_config(path: str = "config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


CONFIG = _load_config()
EXEC   = CONFIG["execution"]


class BrokerSimulator:
    """
    Simulates a broker API (e.g. Interactive Brokers / IB Gateway).
    Maintains an in-memory order book and processes state transitions.
    """

    def __init__(self):
        self._orders: Dict[str, Order] = {}
        self._fill_prob    = EXEC["fill_probability"]
        self._latency_ms   = EXEC["fill_latency_ms"]

    # ── Public API ──────────────────────────────────────────────────────────────

    def submit(self, order: Order) -> Order:
        """Submit a pre-validated order. Returns the order with updated status."""
        self._orders[order.order_id] = order
        logger.info(
            "ORDER SUBMITTED | id=%s | strategy=%s | legs=%d",
            order.order_id, order.strategy.value, len(order.legs),
        )

        # Simulate network/broker latency
        time.sleep(self._latency_ms / 1000)

        # Attempt fill for each leg independently
        all_filled     = True
        any_filled     = False
        reject_reasons = []

        for i, leg in enumerate(order.legs):
            filled, price, reason = self._attempt_fill(leg)
            if filled:
                leg.filled_price    = price
                leg.filled_quantity = leg.quantity
                any_filled = True
                logger.info(
                    "  LEG %d FILLED  | %s %s %s K=%.1f exp=%s qty=%d @ %.2f",
                    i + 1, leg.side.value.upper(), leg.ticker,
                    leg.option_type.value.upper(), leg.strike,
                    leg.expiry, leg.quantity, price,
                )
            else:
                all_filled = False
                reject_reasons.append(f"Leg {i+1}: {reason}")
                logger.warning(
                    "  LEG %d REJECTED | %s %s %s K=%.1f — %s",
                    i + 1, leg.side.value.upper(), leg.ticker,
                    leg.option_type.value.upper(), leg.strike, reason,
                )

        # Determine final order status
        if all_filled:
            order.status = OrderStatus.FILLED
        elif any_filled:
            order.status = OrderStatus.PARTIALLY_FILLED
        else:
            order.status = OrderStatus.REJECTED
            order.reject_reason = "; ".join(reject_reasons)

        order.updated_at = datetime.now().isoformat(timespec="seconds")
        self._orders[order.order_id] = order

        logger.info(
            "ORDER %-18s | id=%s | reason=%s",
            order.status.value.upper(), order.order_id,
            order.reject_reason or "—",
        )
        return order

    def cancel(self, order_id: str) -> Optional[Order]:
        """Cancel a submitted order that has not yet been filled."""
        order = self._orders.get(order_id)
        if order is None:
            logger.error("CANCEL FAILED | Order %s not found", order_id)
            return None
        if order.status in (OrderStatus.FILLED, OrderStatus.CANCELLED):
            logger.warning(
                "CANCEL IGNORED | id=%s already in terminal state: %s",
                order_id, order.status.value,
            )
            return order

        order.status     = OrderStatus.CANCELLED
        order.updated_at = datetime.now().isoformat(timespec="seconds")
        logger.info("ORDER CANCELLED | id=%s", order_id)
        return order

    def get_order(self, order_id: str) -> Optional[Order]:
        return self._orders.get(order_id)

    def all_orders(self) -> Dict[str, Order]:
        return dict(self._orders)

    # ── Internal ────────────────────────────────────────────────────────────────

    def _attempt_fill(self, leg: Leg):
        """
        Simulate fill attempt for a single leg.
        Returns (filled: bool, price: float | None, reason: str).
        Fill price is limit_price if set, else a small random spread around a
        simulated mid price (realistic for paper trading without live feed).
        """
        if random.random() > self._fill_prob:
            return False, None, "Insufficient liquidity (simulated)"

        if leg.limit_price is not None:
            # Simulate slight slippage around limit
            slippage = random.uniform(-0.02, 0.05)
            price = round(leg.limit_price + slippage, 2)
        else:
            # Simulate a mid-market price (normally would come from broker feed)
            base  = leg.strike * 0.05   # rough ATM premium proxy
            noise = random.uniform(-base * 0.1, base * 0.1)
            price = round(max(0.01, base + noise), 2)

        return True, price, ""
