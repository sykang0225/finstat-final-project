"""Refresh the README's collection coverage from committed manifests."""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

START = "<!-- coverage:start -->"
END = "<!-- coverage:end -->"


def codes(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {row["code"] for row in csv.DictReader(handle) if row.get("code")}


def member_names(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [row["name"] for row in csv.DictReader(handle)]


def coverage(data_dir: Path) -> str:
    snapshots = []
    for path in data_dir.glob("*/*/manifest.json"):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        snapshots.append((manifest["collection_finished"], path.parent, manifest))
    if not snapshots:
        raise FileNotFoundError("No archived manifests to summarize")
    snapshots.sort(key=lambda item: item[0])
    newest = snapshots[-1]
    by_trade_date = {}
    for item in snapshots:
        by_trade_date[item[2]["snapshot_date"]] = item

    run_days = {date.fromisoformat(item[0][:10]) for item in snapshots}
    first_run, last_run = min(run_days), max(run_days)
    missing_run_days = []
    day = first_run
    while day <= last_run:
        if day not in run_days:
            missing_run_days.append(day.isoformat())
        day += timedelta(days=1)

    missing_quote_days = []
    for trade_date, (_, folder, manifest) in sorted(by_trade_date.items()):
        member_codes = codes(folder / "members.csv")
        quote_codes = codes(folder / "quotes.csv")
        if manifest["errors"] or not member_codes or member_codes != quote_codes:
            missing_quote_days.append(trade_date)

    names = member_names(newest[1] / "members.csv")
    trade_dates = sorted(by_trade_date)
    none = "없음"
    return "\n".join([
        "## 현재 수집 현황 (자동 갱신)",
        "",
        f"- 수집 실행일: **{first_run}~{last_run}**, 총 **{len(snapshots)}회** (달력 날짜 {len(run_days)}일)",
        f"- 보관한 거래일: **{trade_dates[0]}~{trade_dates[-1]}**, **{len(trade_dates)}일**; 주말·휴장일 재수집은 같은 거래일 아래 별도 실행으로 보관",
        f"- 최신 실행: **{newest[0]}**, 상태 **{newest[2]['status']}**, 오류 {newest[2]['errors']}건·경고 {newest[2]['warnings']}건",
        f"- 최신 종목 **{len(names)}개**: {', '.join(names)}",
        f"- 실행 기록이 없는 달력 날짜: {', '.join(missing_run_days) if missing_run_days else none}",
        f"- 핵심 시세 누락 거래일(종목 코드와 시세 코드 불일치 또는 수집 오류): {', '.join(missing_quote_days) if missing_quote_days else none}",
        "- 기타 변수별 결측·경고는 각 실행의 `report.json`을 확인하세요. 실행 기록이 없는 날짜와 휴장일은 서로 다릅니다.",
    ])


def update(readme: Path, data_dir: Path) -> None:
    text = readme.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("README coverage markers are missing or duplicated")
    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    readme.write_text(before + START + "\n" + coverage(data_dir) + "\n" + END + after, encoding="utf-8")
    print(f"Updated coverage in {readme}")


if __name__ == "__main__":
    update(Path("README.md"), Path("data/bank"))
