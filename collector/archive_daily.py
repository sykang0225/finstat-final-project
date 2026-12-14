"""Preserve one collector run as dated, reviewable source data in Git."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
from datetime import date, datetime
from pathlib import Path

RUN_ID = re.compile(r"\d{8}T\d{6}_[0-9a-f]{8}\Z")


def latest_trade_date(run_dir: Path) -> str | None:
    price_file = run_dir / "daily_prices.csv"
    if not price_file.exists():
        return None
    with price_file.open(encoding="utf-8-sig", newline="") as handle:
        dates = [row["trade_date"] for row in csv.DictReader(handle) if row["trade_date"]]
    if not dates:
        return None
    result = max(date.fromisoformat(value) for value in dates)
    return result.isoformat()


def archive_latest(runtime_dir: Path, output_dir: Path) -> Path | None:
    report_file = runtime_dir / "latest_report.json"
    if not report_file.exists():
        print("No collector report was produced; nothing to archive.")
        return None

    report = json.loads(report_file.read_text(encoding="utf-8"))
    run_id = report["run_id"]
    if not RUN_ID.fullmatch(run_id):
        raise ValueError(f"Unsafe run ID: {run_id!r}")
    run_dir = runtime_dir / "runs" / run_id
    if not (run_dir / "report.json").is_file():
        raise FileNotFoundError(run_dir / "report.json")

    collected_at = datetime.fromisoformat(report["finished"])
    trade_date = latest_trade_date(run_dir)
    snapshot_date = trade_date or collected_at.date().isoformat()
    if date.fromisoformat(snapshot_date) > collected_at.date():
        raise ValueError("Trade date is later than collection date")

    target = output_dir / snapshot_date / run_id
    if target.exists():
        existing = target / "manifest.json"
        if not existing.is_file():
            raise FileExistsError(f"Incomplete archive already exists: {target}")
        print(f"Already archived: {target}")
        return target

    csv_files = sorted(run_dir.glob("*.csv"))
    if not csv_files:
        raise ValueError("Collector report exists without CSV files")
    raw_files = sorted((run_dir / "raw").glob("*.json"))
    target.mkdir(parents=True)
    for source in [*csv_files, run_dir / "report.json"]:
        shutil.copy2(source, target / source.name)
    (target / "raw").mkdir()
    for source in raw_files:
        shutil.copy2(source, target / "raw" / source.name)

    manifest = {
        "run_id": run_id,
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID") or None,
        "collection_finished": report["finished"],
        "snapshot_date": snapshot_date,
        "date_basis": "latest_trade_date" if trade_date else "collection_date_fallback",
        "market_trade_date": trade_date,
        "status": report["status"],
        "errors": report["errors"],
        "warnings": report["warnings"],
        "counts": report["counts"],
        "csv_files": [item.name for item in csv_files],
        "raw_json_count": len(raw_files),
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Archived {len(csv_files)} CSV files and {len(raw_files)} raw JSON files: {target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-dir", type=Path, default=Path("runtime_data"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/bank"))
    args = parser.parse_args()
    archive_latest(args.runtime_dir, args.output_dir)


if __name__ == "__main__":
    main()
