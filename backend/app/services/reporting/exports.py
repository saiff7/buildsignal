"""Read-only report exports and the ROI scenario model."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from typing import Any

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_cell(value: Any) -> Any:
    """Neutralise spreadsheet formula injection (CSV injection) by prefixing a single quote."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def to_csv(headers: list[str], rows: Iterable[Iterable[Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([sanitize_cell(h) for h in headers])
    for r in rows:
        w.writerow([sanitize_cell("" if v is None else v) for v in r])
    return buf.getvalue()


def roi(inputs: dict[str, float]) -> dict[str, Any]:
    """Scenario estimate. Recovered labour capacity is NOT guaranteed cash savings."""
    weekly = inputs["weekly_activities"]
    cur, after = inputs["current_minutes_per_activity"], inputs["expected_minutes_after"]
    weeks, rate = inputs["working_weeks"], inputs["loaded_hourly_cost"]
    adoption = inputs["adoption_pct"] / 100.0
    impl, opex = inputs["implementation_cost"], inputs["annual_operating_cost"]
    saved_min = max(cur - after, 0.0)

    def calc(saved: float, adopt: float) -> dict[str, float]:
        weekly_hours = weekly * (saved / 60.0) * adopt
        annual_hours = weekly_hours * weeks
        value = annual_hours * rate
        return {
            "weekly_hours": weekly_hours,
            "annual_hours": annual_hours,
            "annual_value": value,
            "net_annual_value": value - opex,
            "first_year_net": value - opex - impl,
        }

    base = calc(saved_min, adoption)
    weekly_net = (base["annual_value"] - opex) / weeks if weeks else 0
    break_even_weeks = (impl / weekly_net) if weekly_net > 0 else None
    sensitivity = []
    for f in (0.5, 0.75, 1.0, 1.25):
        for a in (0.25, 0.5, 0.75, 1.0):
            r = calc(saved_min * f, a)
            sensitivity.append(
                {
                    "minutes_saved": round(saved_min * f, 2),
                    "adoption_pct": int(a * 100),
                    "annual_hours": round(r["annual_hours"], 1),
                    "net_annual_value": round(r["net_annual_value"], 0),
                    "first_year_net": round(r["first_year_net"], 0),
                }
            )
    return {
        "label": "Scenario estimate — not a forecast or guaranteed saving",
        "inputs": inputs,
        "minutes_saved_per_activity": saved_min,
        "weekly_hours_recovered": round(base["weekly_hours"], 2),
        "annual_hours_recovered": round(base["annual_hours"], 1),
        "annual_labor_capacity_value": round(base["annual_value"], 0),
        "net_annual_value": round(base["net_annual_value"], 0),
        "first_year_net_benefit": round(base["first_year_net"], 0),
        "break_even_weeks": round(break_even_weeks, 1) if break_even_weeks is not None else None,
        "break_even_note": None
        if break_even_weeks is not None
        else "Not reached: estimated capacity value does not exceed annual operating cost under these assumptions.",
        "sensitivity": sensitivity,
        "formulas": {
            "annual_hours_recovered": "weekly_activities × (minutes_saved / 60) × working_weeks × adoption",
            "annual_labor_capacity_value": "annual_hours_recovered × loaded_hourly_cost",
            "net_annual_value": "annual_labor_capacity_value − annual_operating_cost",
            "first_year_net_benefit": "net_annual_value − implementation_cost",
            "break_even_weeks": "implementation_cost ÷ (net_annual_value ÷ working_weeks)",
        },
        "caveats": [
            "Recovered hours represent labour capacity that may be redirected, not cash savings.",
            "All inputs are user assumptions; BuildSignal does not supply labour costs or savings figures.",
        ],
    }
