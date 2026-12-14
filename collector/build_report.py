"""Make a GitHub-readable daily Markdown report and static PNG chart."""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def latest_snapshot(data_dir: Path, workflow_run_id: str | None = None) -> tuple[Path, dict]:
    candidates = []
    for path in data_dir.glob("*/*/manifest.json"):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if workflow_run_id and manifest.get("workflow_run_id") != workflow_run_id:
            continue
        if manifest["errors"] == 0 and manifest["status"] in {"ok", "warning"}:
            candidates.append((manifest["collection_finished"], path.parent, manifest))
    if not candidates:
        raise FileNotFoundError("No complete archived bank snapshot was found")
    _, folder, manifest = max(candidates, key=lambda item: item[0])
    return folder, manifest


def money(value: str) -> float:
    return float(value or 0)


def escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def build_report(data_dir: Path, output_dir: Path, workflow_run_id: str | None = None) -> Path:
    snapshot, manifest = latest_snapshot(data_dir, workflow_run_id)
    quotes = read_csv(snapshot / "quotes.csv")
    if not quotes:
        raise ValueError("Latest complete snapshot has no quotes")
    indices = read_csv(snapshot / "indices.csv")
    investors = read_csv(snapshot / "investors.csv")
    prices = read_csv(snapshot / "daily_prices.csv")
    latest_day_prices = [row for row in prices if row["trade_date"] == manifest["snapshot_date"]]
    is_intraday = any(row.get("market_status") == "OPEN" for row in quotes) or any(
        row.get("finality") == "current_day_unconfirmed" for row in latest_day_prices
    )
    investor_by_code: dict[str, dict[str, str]] = {}
    for row in investors:
        code = row["code"]
        if code not in investor_by_code or row["trade_date"] > investor_by_code[code]["trade_date"]:
            investor_by_code[code] = row

    quotes.sort(key=lambda row: money(row["market_cap_krw"]), reverse=True)
    run_id = manifest["run_id"]
    trade_date = manifest["snapshot_date"]
    folder = output_dir / "bank" / trade_date / run_id
    folder.mkdir(parents=True, exist_ok=True)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    chart_rows = list(reversed(quotes))
    fig, ax = plt.subplots(figsize=(10, 6))
    values = [money(row["market_cap_krw"]) / 1e12 for row in chart_rows]
    bars = ax.barh([row["code"] for row in chart_rows], values, color="#0a777b")
    ax.bar_label(bars, fmt="%.2f", padding=4, fontsize=8)
    ax.set_xlabel("Market capitalization (KRW trillion)")
    ax.set_title(f"KOSPI bank sector | market date {trade_date}")
    ax.set_xlim(0, max(values) * 1.14 if values else 1)
    ax.grid(axis="x", alpha=0.2)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(folder / "market_cap.png", dpi=150)
    plt.close(fig)

    positive = sum(money(row["change_pct"]) > 0 for row in quotes)
    negative = sum(money(row["change_pct"]) < 0 for row in quotes)
    total_cap = sum(money(row["market_cap_krw"]) for row in quotes) / 1e12
    source_link = os.path.relpath(snapshot, folder).replace(os.sep, "/")
    lines = [
        f"# 은행 업종 일일 보고서 · 거래일 {trade_date}",
        "",
        f"- 수집 완료: {manifest['collection_finished']}",
        "- 시세 상태: **장중 관측·미확정** (종가로 해석하지 마세요)" if is_intraday else "- 시세 상태: 수집 시점의 시장 마감 자료",
        f"- 실행 ID: `{run_id}` · 상태: {manifest['status']} · 오류 {manifest['errors']}건 · 경고 {manifest['warnings']}건",
        f"- 대상: 코스피 은행 업종 {len(quotes)}종목 (은행·금융지주·인터넷은행 포함)",
        f"- 등락: 상승 {positive}종목 / 하락 {negative}종목 / 보합 {len(quotes)-positive-negative}종목",
        f"- 11종목 시가총액 합계: {total_cap:,.2f}조 원 (상장 종목의 단순 합산)",
        "",
        "## 종목별 시세",
        "",
        "| 종목 | 코드 | 가격(원) | 등락률(%) | 시가총액(조 원) | 외국인 보유율(%) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in quotes:
        investor = investor_by_code.get(row["code"], {})
        foreign = investor.get("foreign_holding_pct", "")
        foreign_text = f"{money(foreign):.2f}" if foreign else "—"
        lines.append(
            f"| {escape(row['name'])} | {row['code']} | {money(row['price_krw']):,.0f} | "
            f"{money(row['change_pct']):+.2f} | {money(row['market_cap_krw'])/1e12:,.2f} | {foreign_text} |"
        )
    lines += ["", "![종목별 시가총액](market_cap.png)", "", "## 시장 지수", ""]
    if indices:
        lines += ["| 지수 | 수준 | 등락률(%) |", "|---|---:|---:|"]
        for row in indices:
            lines.append(f"| {escape(row['name'])} | {money(row['level']):,.2f} | {money(row['change_pct']):+.2f} |")
    else:
        lines.append("지수 자료가 없습니다.")
    lines += [
        "", "## 자료와 해석 범위", "",
        f"- [수집 원본 CSV·JSON 및 실행 보고서]({source_link}/manifest.json)",
        "- 가격의 거래 시각은 `quotes.csv`의 `trade_time`, 수집 시각은 `observed_at`을 확인하세요. 장중 수동 실행이면 종가가 아닙니다.",
        "- 외국인 보유율은 `investors.csv`에서 종목별 가장 최근 거래일 값을 사용했습니다. 가격과 기준일이 다를 수 있습니다.",
        "- 이 보고서는 실행 시점의 Npay 증권 자료이며, 거래소 실시간 시세나 투자 권유가 아닙니다.",
        "",
    ]
    report_path = folder / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    latest_link = report_path.relative_to(output_dir).as_posix()
    (output_dir / "latest.md").write_text(
        f"# 최근 은행 업종 보고서\n\n[{trade_date} 수집 보고서]({latest_link})\n",
        encoding="utf-8",
    )
    print(f"Generated {report_path} and market_cap.png")
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/bank"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    build_report(args.data_dir, args.output_dir, os.environ.get("SOURCE_WORKFLOW_RUN_ID") or None)


if __name__ == "__main__":
    main()
