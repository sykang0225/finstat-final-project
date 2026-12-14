"""Check that one trade date is plotted once and email uses its own collector run."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path

from dashboard_data import load_dashboard_data
from send_archive_email import send_archive_email
from update_readme import coverage


def csv_file(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class DashboardAndDeliveryTest(unittest.TestCase):
    def test_duplicate_weekend_trade_date_and_independent_email(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data/bank"
            for run_day, run_id, workflow_id, price in [
                (date(2026, 10, 16), "first", "100", 100000),
                (date(2026, 10, 18), "weekend", "200", 101000),
            ]:
                folder = root / "2026-10-16" / run_id
                folder.mkdir(parents=True)
                manifest = {
                    "run_id": run_id,
                    "workflow_run_id": workflow_id,
                    "collection_finished": f"{run_day}T20:30:00+09:00",
                    "snapshot_date": "2026-10-16",
                    "status": "ok", "errors": 0, "warnings": 0,
                    "csv_files": ["members.csv", "quotes.csv"],
                }
                (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                (folder / "report.json").write_text("{}", encoding="utf-8")
                csv_file(folder / "members.csv", ["code", "name"], [{"code": "105560", "name": "KB금융"}])
                csv_file(folder / "quotes.csv", ["code", "name", "price_krw", "change_pct", "market_cap_krw"], [
                    {"code": "105560", "name": "KB금융", "price_krw": price,
                     "change_pct": 1, "market_cap_krw": 50000000000000}
                ])

            rows, latest = load_dashboard_data(root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["price_krw"], 101000)
            self.assertEqual(latest["run_id"], "weekend")

            summary = coverage(root)
            self.assertIn("2026-10-17", summary)
            self.assertIn("핵심 시세 누락 거래일", summary)
            self.assertIn("최신 종목 **1개**: KB금융", summary)

            sent = []

            class FakeSMTP:
                def __init__(self, host, port, timeout):
                    self.host, self.port = host, port

                def __enter__(self):
                    return self

                def __exit__(self, *_):
                    return False

                def ehlo(self):
                    pass

                def starttls(self, context):
                    pass

                def login(self, user, password):
                    pass

                def send_message(self, message):
                    sent.append(message)

            settings = {
                "BANK_CRAWLER_EMAIL_TO": "student@example.com",
                "BANK_CRAWLER_EMAIL_FROM": "student@example.com",
                "BANK_CRAWLER_SMTP_HOST": "smtp.example.com",
                "BANK_CRAWLER_SMTP_USER": "student@example.com",
                "BANK_CRAWLER_SMTP_PASSWORD": "test-only",
                "SOURCE_WORKFLOW_RUN_ID": "100",
            }
            selected = send_archive_email(root, settings, FakeSMTP)
            self.assertEqual(selected.name, "first")
            attachment = next(sent[0].iter_attachments())
            with zipfile.ZipFile(__import__("io").BytesIO(attachment.get_content())) as archive:
                self.assertEqual(set(archive.namelist()), {"members.csv", "quotes.csv", "manifest.json", "report.json"})


if __name__ == "__main__":
    unittest.main()
