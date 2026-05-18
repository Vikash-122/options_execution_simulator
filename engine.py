"""
Options Trade Execution Engine
Supports multi-leg options orders: spreads, straddles, iron condors.
Validates each leg before submission and manages order state transitions.
"""

import uuid
import logging
from datetime import datetime
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Optional

# ── Logging setup ──────────────────────────────────────────────────────────────
import os
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    handlers=[
        logging.FileHandler("logs/execution.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


# ── Enums ──────────────────────────────────────────────────────────────────────
class OrderStatus(str, Enum):
    SUBMITTED  = "submitted"
    FILLED     = "filled"
    PARTIALLY_FILLED = "partially_filled"
    REJECTED   = "rejected"
    CANCELLED  = "cancelled"


class Side(str, Enum):
    BUY  = "buy"
    SELL = "sell"


class OptionType(str, Enum):
    CALL = "call"
    PUT  = "put"


class StrategyType(str, Enum):
    SINGLE        = "single"
    VERTICAL      = "vertical"       # bull/bear spread (same type, diff strikes)
    STRADDLE      = "straddle"       # call + put, same strike
    STRANGLE      = "strangle"       # call + put, diff strikes
    IRON_CONDOR   = "iron_condor"    # 4 legs: put spread + call spread


# ── Data classes ───────────────────────────────────────────────────────────────
@dataclass
class Leg:
    ticker:      str
    option_type: OptionType
    side:        Side
    strike:      float
    expiry:      str           # format: YYYY-MM-DD
    quantity:    int
    limit_price: Optional[float] = None

    # filled at execution time
    filled_price:    Optional[float] = None
    filled_quantity: int = 0


@dataclass
class Order:
    strategy:    StrategyType
    legs:        List[Leg]
    order_id:    str           = field(default_factory=lambda: str(uuid.uuid4())[:8].upper())
    status:      OrderStatus   = OrderStatus.SUBMITTED
    submitted_at: str          = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    updated_at:   str          = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    reject_reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "order_id":     self.order_id,
            "strategy":     self.strategy.value,
            "status":       self.status.value,
            "submitted_at": self.submitted_at,
            "updated_at":   self.updated_at,
            "reject_reason": self.reject_reason,
            "legs": [
                {
                    "ticker":         leg.ticker,
                    "option_type":    leg.option_type.value,
                    "side":           leg.side.value,
                    "strike":         leg.strike,
                    "expiry":         leg.expiry,
                    "quantity":       leg.quantity,
                    "limit_price":    leg.limit_price,
                    "filled_price":   leg.filled_price,
                    "filled_quantity": leg.filled_quantity,
                }
                for leg in self.legs
            ],
        }
