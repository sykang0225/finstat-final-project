"""Prepare one observation per bank and trading date for the Quarto dashboard."""

from __future__ import annotations

import csv
import json
from pathlib import Path


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_dashboard_data(data_dir: Path = Path("data/bank")) -> tuple[list[dict], dict]:
    """Keep the latest complete run for each market date, not each calendar day."""
    by_trade_date: dict[str, tuple[str, Path, dict]] = {}
    for path in data_dir.glob("*/*/manifest.json"):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["errors"] or manifest["status"] not in {"ok", "warning"}:
            continue
        folder = path.parent
        if not (folder / "quotes.csv").is_file():
            continue
        key = manifest["snapshot_date"]
        item = (manifest["collection_finished"], folder, manifest)
        if key not in by_trade_date or item[0] > by_trade_date[key][0]:
            by_trade_date[key] = item
    if not by_trade_date:
        raise FileNotFoundError("No complete archived bank snapshot was found")

    observations = []
    for trade_date, (_, folder, manifest) in sorted(by_trade_date.items()):
        investor_by_code = {}
        for row in read_rows(folder / "investors.csv"):
            code = row["code"]
            if code not in investor_by_code or row["trade_date"] > investor_by_code[code]["trade_date"]:
                investor_by_code[code] = row
        for quote in read_rows(folder / "quotes.csv"):
            investor = investor_by_code.get(quote["code"], {})
            observations.append({
                "trade_date": trade_date,
                "run_id": manifest["run_id"],
                "observed_at": quote.get("observed_at", manifest["collection_finished"]),
                "code": quote["code"],
                "name": quote["name"],
                "price_krw": float(quote["price_krw"]),
                "change_pct": float(quote["change_pct"]),
                "market_cap_trillion": float(quote["market_cap_krw"]) / 1e12,
                "foreign_holding_pct": float(investor["foreign_holding_pct"]) if investor.get("foreign_holding_pct") else None,
                "foreign_trade_date": investor.get("trade_date"),
                "market_status": quote.get("market_status", ""),
            })
    latest_manifest = by_trade_date[max(by_trade_date)][2]
    return observations, latest_manifest
