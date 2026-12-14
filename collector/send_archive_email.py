"""Email the CSV archive committed by a successful collection workflow."""

from __future__ import annotations

import csv
import io
import os
import smtplib
import ssl
import zipfile
from email.message import EmailMessage
from pathlib import Path

from build_report import latest_snapshot


def make_message(snapshot: Path, manifest: dict, sender: str, recipient: str) -> EmailMessage:
    for address in (sender, recipient):
        if "@" not in address or any(char in address for char in "\r\n"):
            raise ValueError("Invalid email address")
    csv_files = [snapshot / name for name in manifest["csv_files"]]
    if not csv_files or any(not path.is_file() for path in csv_files):
        raise FileNotFoundError("Archived CSV files are incomplete")
    if not (snapshot / "report.json").is_file():
        raise FileNotFoundError(snapshot / "report.json")

    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in csv_files:
            archive.write(path, path.name)
        archive.write(snapshot / "report.json", "report.json")
        archive.write(snapshot / "manifest.json", "manifest.json")

    with (snapshot / "quotes.csv").open(encoding="utf-8-sig", newline="") as handle:
        quotes = sorted(csv.DictReader(handle), key=lambda row: float(row["market_cap_krw"]), reverse=True)
    lines = [
        "Npay 증권 코스피 은행 업종 일일 수집 결과",
        f"수집 완료: {manifest['collection_finished']}",
        f"자료 거래일: {manifest['snapshot_date']}",
        f"상태: {manifest['status']} | 오류: {manifest['errors']} | 경고: {manifest['warnings']}",
        f"수집 종목: {len(quotes)}개",
        "",
        "종목별 가격 / 시가총액(조 원):",
    ]
    for row in quotes:
        lines.append(
            f"{row['name']} ({row['code']}): {float(row['price_krw']):,.0f}원 / "
            f"{float(row['market_cap_krw']) / 1e12:,.2f}조"
        )
    lines += [
        "",
        "첨부 ZIP에 CSV, report.json, manifest.json이 있습니다.",
        "수집 시각과 주가의 거래 시각이 다를 수 있으므로 각 CSV의 observed_at과 trade_time을 확인하세요.",
    ]

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = f"[금융통계] 은행주식 데이터 {manifest['snapshot_date']} ({manifest['status']})"
    message.set_content("\n".join(lines))
    message.add_attachment(
        archive_bytes.getvalue(),
        maintype="application",
        subtype="zip",
        filename=f"bank_data_{manifest['run_id']}.zip",
    )
    return message


def send_archive_email(data_dir: Path, settings: dict[str, str], smtp_factory=smtplib.SMTP) -> Path:
    required = [
        "BANK_CRAWLER_EMAIL_TO", "BANK_CRAWLER_EMAIL_FROM", "BANK_CRAWLER_SMTP_HOST",
        "BANK_CRAWLER_SMTP_USER", "BANK_CRAWLER_SMTP_PASSWORD",
    ]
    missing = [name for name in required if not settings.get(name, "").strip()]
    if missing:
        raise RuntimeError("Missing email configuration: " + ", ".join(missing))
    snapshot, manifest = latest_snapshot(data_dir, settings.get("SOURCE_WORKFLOW_RUN_ID") or None)
    message = make_message(
        snapshot, manifest, settings["BANK_CRAWLER_EMAIL_FROM"].strip(),
        settings["BANK_CRAWLER_EMAIL_TO"].strip(),
    )
    port = int(settings.get("BANK_CRAWLER_SMTP_PORT", "587"))
    with smtp_factory(settings["BANK_CRAWLER_SMTP_HOST"].strip(), port, timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(settings["BANK_CRAWLER_SMTP_USER"].strip(), settings["BANK_CRAWLER_SMTP_PASSWORD"])
        smtp.send_message(message)
    print(f"Sent bank ZIP for trade date {manifest['snapshot_date']} from run {manifest['run_id']}")
    return snapshot


if __name__ == "__main__":
    send_archive_email(Path("data/bank"), os.environ)
