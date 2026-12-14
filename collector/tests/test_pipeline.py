"""Exercise delayed-run dating and the complete archive-to-report handoff."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from archive_daily import archive_latest
from build_report import build_report


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class PipelineTest(unittest.TestCase):
    def test_delayed_collection_uses_trade_date_and_keeps_original_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime_data"
            run_id = "20261014T021000_1234abcd"
            run_dir = runtime / "runs" / run_id
            (run_dir / "raw").mkdir(parents=True)
            report = {
                "run_id": run_id,
                "finished": "2026-10-14T02:11:00+09:00",
                "status": "ok",
                "errors": 0,
                "warnings": 0,
                "counts": {"members": 1, "quotes": 1, "daily_prices": 1},
            }
            for path in (runtime / "latest_report.json", run_dir / "report.json"):
                path.write_text(json.dumps(report), encoding="utf-8")
            write_csv(run_dir / "daily_prices.csv", ["code", "trade_date", "finality"], [
                {"code": "105560", "trade_date": "2026-10-13", "finality": "current_day_unconfirmed"}
            ])
            write_csv(run_dir / "quotes.csv", ["code", "name", "price_krw", "change_pct", "market_cap_krw", "market_status"], [
                {"code": "105560", "name": "KB금융", "price_krw": "120000", "change_pct": "1.2", "market_cap_krw": "50000000000000", "market_status": "OPEN"}
            ])
            (run_dir / "raw" / "stock.json").write_text('{"source":"Npay"}', encoding="utf-8")
            (run_dir / "email_sent.json").write_text('{"recipient":"private"}', encoding="utf-8")

            archived = archive_latest(runtime, root / "data/bank")
            self.assertIsNotNone(archived)
            self.assertEqual(archived.parent.name, "2026-10-13")
            self.assertTrue((archived / "raw/stock.json").exists())
            self.assertFalse((archived / "email_sent.json").exists())
            self.assertEqual(json.loads((archived / "manifest.json").read_text())["date_basis"], "latest_trade_date")

            generated = build_report(root / "data/bank", root / "reports")
            self.assertIn("KB금융", generated.read_text(encoding="utf-8"))
            self.assertIn("장중 관측·미확정", generated.read_text(encoding="utf-8"))
            self.assertTrue((generated.parent / "market_cap.png").read_bytes().startswith(b"\x89PNG"))
            self.assertIn("2026-10-13", (root / "reports/latest.md").read_text(encoding="utf-8"))

    def test_missing_report_does_not_create_an_archive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertIsNone(archive_latest(root / "runtime_data", root / "data/bank"))
            self.assertFalse((root / "data").exists())


if __name__ == "__main__":
    unittest.main()
