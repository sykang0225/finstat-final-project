"""교수 아카이브의 실적 표(financials.sqlite)에서 은행 업종 종목만 꺼낸다.

financials.sqlite는 server_data.zip(학교 서버에서 만든 가공 자료, 1.1GB)에 들어 있다.
한 행 = 한 종목의 하루, payload = 그날 페이지의 기업실적분석 표 전체(연간·분기, 추정치 E 포함).
여기서는 한 행 = 한 종목의 하루의 표 한 칸(기간 × 지표)으로 펴서 저장한다.

python code/bank/extract_bank_financials.py --sqlite financials.sqlite --out data/bank/archive/bank_financials_daily.csv.gz
"""
import argparse, csv, gzip, json, sqlite3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from bank_common import BANKS  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--sqlite", required=True)
p.add_argument("--out", required=True)
a = p.parse_args()

FIELDS = ["revenue", "operating_profit", "operating_margin", "roe", "debt_ratio", "eps", "bps", "pbr", "dividend_per_share"]
con = sqlite3.connect(a.sqlite)
n_days = n_rows = 0
with gzip.open(a.out, "wt", encoding="utf-8", newline="") as h:
    w = csv.writer(h)
    w.writerow(["code", "trade_date", "frequency", "period", "estimated"] + FIELDS)
    for code in BANKS:
        for trade_date, payload in con.execute("select trade_date, payload from finance where code=? order by trade_date", (code,)):
            n_days += 1
            for rec in json.loads(payload):
                n_rows += 1
                w.writerow([code, trade_date, rec["frequency"], rec["period"], int(bool(rec["estimated"]))] + [rec.get(f) or "" for f in FIELDS])
print(f"종목-일 {n_days}개, 표 칸 {n_rows}개 -> {a.out}")
