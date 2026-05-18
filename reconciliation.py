"""
reconciliation.py — Pandas-based reconciliation reports.
Matches execution logs (filled orders) against position snapshots.
Exports to CSV in the reports/ directory.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import pandas as pd

from engine import Order, OrderStatus

logger = logging.getLogger(__name__)

REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(exist_ok=True)


# ── Report builders ────────────────────────────────────────────────────────────

def build_execution_log(orders: Dict[str, Order]) -> pd.DataFrame:
    """
    Flat execution log: one row per leg across all orders.
    Columns: order_id, strategy, status, submitted_at, updated_at,
             leg_no, ticker, option_type, side, strike, expiry,
             quantity, filled_quantity, limit_price, filled_price, pnl_estimate
    """
    rows = []
    for order in orders.values():
        for i, leg in enumerate(order.legs):
            filled_val  = (leg.filled_price or 0) * leg.filled_quantity * 100  # 1 contract = 100 shares
            limit_val   = (leg.limit_price  or 0) * leg.quantity        * 100
            pnl_est     = (filled_val - limit_val) if leg.filled_price and leg.limit_price else None

            rows.append({
                "order_id":        order.order_id,
                "strategy":        order.strategy.value,
                "order_status":    order.status.value,
                "submitted_at":    order.submitted_at,
                "updated_at":      order.updated_at,
                "reject_reason":   order.reject_reason or "",
                "leg_no":          i + 1,
                "ticker":          leg.ticker,
                "option_type":     leg.option_type.value,
                "side":            leg.side.value,
                "strike":          leg.strike,
                "expiry":          leg.expiry,
                "quantity":        leg.quantity,
                "filled_quantity": leg.filled_quantity,
                "limit_price":     leg.limit_price,
                "filled_price":    leg.filled_price,
                "fill_value":      round(filled_val, 2) if leg.filled_price else None,
                "slippage_est":    round(pnl_est, 2)    if pnl_est is not None else None,
            })

    df = pd.DataFrame(rows)
    return df


def build_position_snapshot(orders: Dict[str, Order]) -> pd.DataFrame:
    """
    Aggregate net position per (ticker, option_type, strike, expiry).
    Buy legs add to position; sell legs subtract.
    Only counts filled or partially filled orders.
    """
    filled_statuses = {OrderStatus.FILLED, OrderStatus.PARTIALLY_FILLED}
    rows = []

    for order in orders.values():
        if order.status not in filled_statuses:
            continue
        for leg in order.legs:
            if leg.filled_quantity == 0:
                continue
            sign = 1 if leg.side.value == "buy" else -1
            rows.append({
                "ticker":      leg.ticker,
                "option_type": leg.option_type.value,
                "strike":      leg.strike,
                "expiry":      leg.expiry,
                "net_qty":     sign * leg.filled_quantity,
                "avg_price":   leg.filled_price,
            })

    if not rows:
        return pd.DataFrame(columns=["ticker", "option_type", "strike", "expiry", "net_qty", "avg_price"])

    df = pd.DataFrame(rows)
    snapshot = (
        df.groupby(["ticker", "option_type", "strike", "expiry"])
        .agg(
            net_qty   = ("net_qty",   "sum"),
            avg_price = ("avg_price", "mean"),
        )
        .reset_index()
        .round({"avg_price": 4})
    )
    return snapshot


def reconcile(orders: Dict[str, Order]) -> pd.DataFrame:
    """
    Reconciliation report: compares expected (submitted) vs actual (filled) quantities.
    Flags mismatches for review.
    """
    exec_log = build_execution_log(orders)
    if exec_log.empty:
        logger.warning("No orders to reconcile")
        return pd.DataFrame()

    rec = exec_log[[
        "order_id", "strategy", "order_status", "leg_no",
        "ticker", "option_type", "side", "strike", "expiry",
        "quantity", "filled_quantity", "limit_price", "filled_price", "slippage_est",
    ]].copy()

    rec["fill_pct"]  = (rec["filled_quantity"] / rec["quantity"] * 100).round(1)
    rec["mismatch"]  = rec["quantity"] != rec["filled_quantity"]

    return rec


# ── Export ─────────────────────────────────────────────────────────────────────

def export_reports(orders: Dict[str, Order]) -> None:
    """Generate and save all reconciliation reports to reports/."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    exec_log = build_execution_log(orders)
    snapshot = build_position_snapshot(orders)
    rec      = reconcile(orders)

    exec_path = REPORTS_DIR / f"execution_log_{ts}.csv"
    snap_path = REPORTS_DIR / f"position_snapshot_{ts}.csv"
    rec_path  = REPORTS_DIR / f"reconciliation_{ts}.csv"

    exec_log.to_csv(exec_path, index=False)
    snapshot.to_csv(snap_path, index=False)
    rec.to_csv(rec_path,      index=False)

    logger.info("Reports saved:")
    logger.info("  Execution log     → %s", exec_path)
    logger.info("  Position snapshot → %s", snap_path)
    logger.info("  Reconciliation    → %s", rec_path)

    # Print summary to console
    print("\n" + "=" * 60)
    print("RECONCILIATION SUMMARY")
    print("=" * 60)

    if exec_log.empty:
        print("\nNo orders to display.")
    else:
        status_counts = exec_log.groupby("order_status")["order_id"].nunique()
        print("\nOrders by status:")
        print(status_counts.to_string())

    mismatches = rec[rec["mismatch"] == True]
    print(f"\nMismatched fills: {len(mismatches)} leg(s)")
    if not mismatches.empty:
        print(mismatches[["order_id", "ticker", "side", "strike", "quantity", "filled_quantity"]].to_string(index=False))

    print("\nNet positions:")
    if not snapshot.empty:
        print(snapshot.to_string(index=False))
    else:
        print("  (no filled positions)")
    print("=" * 60 + "\n")
