# Options Trade Execution Simulator

A Python-based simulated broker execution engine for US options trade automation. Supports multi-leg strategies (spreads, straddles, iron condors) with full pre-submission validation, order state management, and Pandas-based reconciliation reporting.

## Features

- **Multi-leg order support** — single, vertical spread, straddle, strangle, iron condor
- **Pre-submission validation** — ticker, strike, expiry, side, quantity, strategy structure, duplicate leg detection
- **Order state transitions** — `submitted → filled / partially_filled / rejected / cancelled`
- **Config-file-driven risk controls** — max position size, wrong-side guards, expiry limits
- **Structured logging** — per-leg fill events, rejections, and cancellations to `logs/execution.log`
- **Pandas reconciliation reports** — execution log, position snapshot, fill mismatch detection (CSV)
- **Unit tests** — validation rules and state transition coverage via pytest

## Project Structure

```
options_execution_simulator/
├── engine.py           # Core data classes: Order, Leg, enums
├── validator.py        # Pre-submission validation (leg + strategy level)
├── broker.py           # Simulated broker: fill simulation, state transitions
├── reconciliation.py   # Pandas-based execution log + reconciliation reports
├── main.py             # End-to-end demo: 7 order scenarios
├── config.yaml         # Risk controls, allowed tickers, fill parameters
├── requirements.txt
├── logs/               # Execution logs (auto-created)
├── reports/            # CSV reconciliation reports (auto-created)
└── tests/
    └── test_validator.py
```

## Quickstart

```bash
pip install -r requirements.txt
python main.py
```

## Running Tests

```bash
pytest tests/ -v
```

## Example Output

```
ORDER SUBMITTED  | id=A1B2C3D4 | strategy=iron_condor | legs=4
  LEG 1 FILLED   | BUY  SPY PUT  K=440.0 exp=2025-09-19 qty=2 @ 1.23
  LEG 2 FILLED   | SELL SPY PUT  K=450.0 exp=2025-09-19 qty=2 @ 2.48
  LEG 3 FILLED   | SELL SPY CALL K=510.0 exp=2025-09-19 qty=2 @ 2.31
  LEG 4 FILLED   | BUY  SPY CALL K=520.0 exp=2025-09-19 qty=2 @ 1.12
ORDER FILLED     | id=A1B2C3D4 | reason=—
```

## Configuration

Edit `config.yaml` to adjust:

| Parameter | Description |
|---|---|
| `fill_probability` | Probability a leg gets filled (liquidity simulation) |
| `fill_latency_ms` | Simulated broker round-trip latency |
| `max_quantity_per_leg` | Position size guard |
| `min/max_days_to_expiry` | Expiry window controls |
| `allowed_tickers` | Whitelist of tradeable underlyings |

## Validation Rules

Every order is validated before reaching the broker:

- Ticker must be in the allowed list
- Expiry must be in `YYYY-MM-DD` format and within the allowed window
- Strike must be positive
- Quantity must be positive and within the per-leg maximum
- No duplicate legs (same ticker/type/side/strike/expiry)
- Strategy leg count must match (straddle=2, iron condor=4, etc.)
- Strategy structure enforced (straddle requires same strike; iron condor put strikes must be below call strikes)
