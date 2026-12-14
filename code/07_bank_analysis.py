"""2차 발표: 은행 업종 11개 종목으로 재무제표 질문 5개에 답한다. 결과는 JSON 하나로 저장한다.

입력 (모두 저장소 안에 있다)
  data/processed/daily_stocks/*.csv.gz              교수 아카이브 일별 종목 표 (2024-03-27 ~ 2026-09-02)
  data/processed/archive/bank_financials_daily.csv.gz  같은 아카이브의 은행 종목 실적 표 (날마다 저장한 표를 편 것)
  data/processed/npay/*                          내 깃헙 수집기(Npay 증권)가 모은 자료 (2026-09 ~ 2026-12-03)
  data/processed/kospi_reference.csv            코스피 종가 (아카이브 기간)
  data/processed/sessions.csv            아카이브 날짜 품질표
  data/processed/market_analysis.json                  1차 발표 결과 (업종 위치 비교에 사용)

python code/bank/bank_analysis.py --out data/processed/bank_analysis.json

표준 라이브러리만 쓴다. 무작위 기준선은 seed를 고정해 다시 돌려도 같은 값이 나온다.
"""
import argparse, csv, gzip, json, math, random, statistics as st, sys
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "lib"))
from bank_common import BANKS, SHORT, KIND  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--out", type=Path, default=ROOT / "data/processed/bank_analysis.json")
a = p.parse_args()

START = "2024-04-15"          # 1차 발표와 같은 시작일 (첫 20거래일 평균의 출발점)
END_A = "2026-09-02"          # 교수 아카이브 마지막 날
END_B = "2026-12-03"          # 내 수집분 마지막 거래일
NEW_LISTING = {"279570"}      # 케이뱅크: 2026-03 상장, 기간 수익률 질문에서 제외
RNG = random.Random(20261207)
D = lambda s: date.fromisoformat(s)


def f(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def spearman(x, y):
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = rank(x), rank(y)
    mx, my = st.mean(rx), st.mean(ry)
    num = sum((p - mx) * (q - my) for p, q in zip(rx, ry))
    den = math.sqrt(sum((p - mx) ** 2 for p in rx) * sum((q - my) ** 2 for q in ry))
    return num / den if den else 0.0


def perm_p(x, y, n=20000):
    """순열검정: 수익률을 종목끼리 무작위로 섞었을 때 지금만큼(절댓값) 큰 상관이 나올 확률."""
    obs = abs(spearman(x, y))
    y = list(y)
    hit = 0
    for _ in range(n):
        RNG.shuffle(y)
        if abs(spearman(x, y)) >= obs - 1e-12:
            hit += 1
    return hit / n


def r1(x, k=1):
    return None if x is None else round(x, k)


# ------------------------------------------------------------------ 1. 가격·시총·PBR (아카이브 + 수집분)
sessions = {r["trade_date"]: r["status"] for r in csv.DictReader(open(ROOT / "data/processed/sessions.csv", encoding="utf-8-sig"))}
kospi = {r["trade_date"]: float(r["close"]) for r in csv.DictReader(open(ROOT / "data/processed/kospi_reference.csv", encoding="utf-8-sig"))}
kospi_src = {d: "archive" for d in kospi}
for r in csv.DictReader(open(ROOT / "data/processed/npay/kospi_npay.csv", encoding="utf-8-sig")):
    kospi[r["trade_date"]] = float(r["close"])
    kospi_src[r["trade_date"]] = r["source"]

close = defaultdict(dict)       # code -> date -> 종가
cap = defaultdict(dict)         # code -> date -> 시가총액(원)
pbr = defaultdict(dict)         # code -> date -> PBR
market_pbr = {}                 # 전체 시장 기준선(질문 5): 시작·끝 구간의 종목별 PBR·종가
market_rows = defaultdict(dict)
archive_days = []
read_files = 0
for path in sorted((ROOT / "data/processed/daily_stocks").glob("*.csv.gz")):
    day = path.name[:10]
    read_files += 1
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as h:
        rows = [r for r in csv.DictReader(h) if r["parse_status"] == "ok" and not r["conflict_fields"]]
    if not rows:
        continue
    archive_days.append(day)
    for r in rows:
        if r["code"] in BANKS:
            c = f(r["close_krw"])
            if c:
                close[r["code"]][day] = c
                cap[r["code"]][day] = f(r["market_cap_krw"])
                if f(r["pbr"]):
                    pbr[r["code"]][day] = f(r["pbr"])
        if r["market"] in {"KOSPI", "KOSDAQ"} and r["sector"] and r["code"].endswith("0"):
            market_rows[day][r["code"]] = (f(r["close_krw"]), f(r["pbr"]), r["sector"], r["name"])

# 수집분 가격: 9월 공백은 9/30 실행분(과거 20거래일)으로, 그 뒤는 실행마다 가장 늦게 본 값으로
npay_close = {}
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_daily_prices_run20260930.csv", encoding="utf-8-sig")):
    if r["finality"] == "historical_as_reported" and r["trade_date"] > END_A:
        npay_close[(r["code"], r["trade_date"])] = float(r["price_krw"])
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_daily_prices.csv", encoding="utf-8-sig")):
    if r["trade_date"] > END_A:
        npay_close[(r["code"], r["trade_date"])] = float(r["close"])
overlap = []   # 아카이브와 수집분이 겹치는 날(9/1·9/2)의 종가 대조
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_daily_prices_run20260930.csv", encoding="utf-8-sig")):
    d0 = r["trade_date"]
    if d0 <= END_A and d0 in close[r["code"]]:
        overlap.append([SHORT[r["code"]], d0, close[r["code"]][d0], float(r["price_krw"])])
for (code, d0), c in npay_close.items():
    close[code][d0] = c
# 수집분 PBR·시총: 실행마다 저장한 metrics (그 실행 시점의 값)
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_metrics.csv", encoding="utf-8-sig")):
    d0 = f"{r['run_date'][:4]}-{r['run_date'][4:6]}-{r['run_date'][6:]}"
    if r["metric"] == "pbr" and f(r["value"]):
        pbr[r["code"]][d0] = f(r["value"])

days_all = sorted({d for c in close.values() for d in c})
for code in close:
    s = sorted(close[code])
    for x, y in zip(s, s[1:]):
        ret = close[code][y] / close[code][x] - 1
        assert abs(ret) < 0.35, (code, x, y, ret)   # 액면분할·감자 같은 끊김이 없는지 확인


def price_on(code, d0, before=True):
    """d0 당일 종가, 없으면 바로 앞(before) 또는 뒤 거래일 종가."""
    s = sorted(close[code])
    i = bisect_right(s, d0) - 1 if before else bisect_left(s, d0)
    if 0 <= i < len(s):
        return s[i], close[code][s[i]]
    return None, None


def period_return(code, d1, d2):
    a_, p1 = price_on(code, d1, before=False)
    b_, p2 = price_on(code, d2)
    if not p1 or not p2 or a_ > d2:
        return None
    return (p2 / p1 - 1) * 100


def mean_window(series, d0, n=20, forward=True):
    s = sorted(k for k in series if (k >= d0 if forward else k <= d0))
    s = s[:n] if forward else s[-n:]
    return st.mean(series[k] for k in s) if s else None


# ------------------------------------------------------------------ 2. 실적 표 (아카이브: 날마다, 수집분: 처음 본 날)
fin = defaultdict(lambda: defaultdict(dict))   # code -> date -> (freq, period, est) -> {지표}
with gzip.open(ROOT / "data/processed/archive/bank_financials_daily.csv.gz", "rt", encoding="utf-8") as h:
    for r in csv.DictReader(h):
        fin[r["code"]][r["trade_date"]][(r["frequency"], r["period"], int(r["estimated"]))] = {
            k: f(r[k]) for k in ("revenue", "operating_profit", "operating_margin", "roe", "debt_ratio", "eps", "bps", "pbr")}
fin_days = {code: sorted(v) for code, v in fin.items()}


def table_value(code, freq, period, field, asof=END_A, estimated=0):
    """asof까지 본 표 중 가장 최근 표에서 (freq, period)의 값."""
    for d0 in reversed(fin_days.get(code, [])):
        if d0 > asof:
            continue
        rec = fin[code][d0].get((freq, period, estimated))
        if rec and rec.get(field) is not None:
            return rec[field]
    return None


# 수집분 실적 표: (code, quarter, period, metric, E) 값이 처음 보인 실행일
npay_fin = defaultdict(list)
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_financials.csv", encoding="utf-8-sig")):
    if r["value"]:
        npay_fin[(r["code"], r["frequency"], r["period"], r["metric"])].append((r["first_seen"], int(r["is_estimate"]), float(r["value"])))

# ------------------------------------------------------------------ 3. 실적 표가 바뀐 날 = 분기 추정치(E)가 실제치로 바뀐 날
events, skipped = [], []
for code, days_ in fin_days.items():
    first_actual = {}
    est_hist = defaultdict(list)   # period -> [(날짜, 추정 영업이익)]
    prev_day = None
    prev_keys = set()
    for d0 in days_:
        tab = fin[code][d0]
        keys = {(fr, pe, e) for (fr, pe, e) in tab if fr == "quarterly"}
        for (fr, pe, e) in keys:
            v = tab[(fr, pe, e)]["operating_profit"]
            if e == 1 and v is not None:
                est_hist[pe].append((d0, v))
            if e == 0 and pe not in first_actual:
                was_est = ("quarterly", pe, 1) in prev_keys
                gap = (D(d0) - D(prev_day)).days if prev_day else None
                first_actual[pe] = d0
                if prev_day is None:
                    continue           # 첫 저장일 표에 이미 실제치: 바뀐 날을 알 수 없다
                info = dict(code=code, name=SHORT[code], period=pe, date=d0, prev_table_day=prev_day, gap_days=gap,
                            actual=v, from_estimate=was_est)
                if gap > 14:
                    info["reason"] = f"직전 표 저장일과 {gap}일 떨어져 바뀐 날을 특정할 수 없음"
                    skipped.append(info)
                elif not was_est:
                    info["reason"] = "직전 표에 그 분기 추정치가 없음"
                    skipped.append(info)
                else:
                    events.append(info)
        prev_day, prev_keys = d0, keys
    for ev in events:
        if ev["code"] == code:
            hist = [(d0, v) for d0, v in est_hist[ev["period"]] if d0 < ev["date"]]
            ev["est_hist"] = hist
            ev["estimate"] = hist[-1][1] if hist else None

kdays = sorted(kospi)


def car_path(code, d0, lo=-10, hi=10):
    """d0(0일) 기준 lo~hi 거래일의 누적 초과수익률(%). 초과 = 종목 누적 - 코스피 누적. 기준점은 lo-1일."""
    if d0 not in kospi:
        i0 = bisect_left(kdays, d0)
    else:
        i0 = kdays.index(d0)
    if i0 + lo - 1 < 0 or i0 + hi >= len(kdays) or kdays[i0 + hi] > END_A:
        return None
    base_d = kdays[i0 + lo - 1]
    _, pb = price_on(code, base_d)
    if not pb:
        return None
    out = []
    for k in range(lo, hi + 1):
        dk = kdays[i0 + k]
        _, pk = price_on(code, dk)
        out.append(round((pk / pb - kospi[dk] / kospi[base_d]) * 100, 3))
    return out


for ev in events:
    ev["surprise_pct"] = None if not ev["estimate"] else (ev["actual"] - ev["estimate"]) / abs(ev["estimate"]) * 100
    ev["car"] = car_path(ev["code"], ev["date"])
    q_end = {"03": "-03-31", "06": "-06-30", "09": "-09-30", "12": "-12-31"}[ev["period"][5:7]]
    ev["lag_days"] = (D(ev["date"]) - D(ev["period"][:4] + q_end)).days

ev_ok = [e for e in events if e["car"] is not None and e["surprise_pct"] is not None]


def avg_path(evs):
    return [round(st.mean(e["car"][k] for e in evs), 3) for k in range(21)] if evs else None


def seg(path):   # 발표 전 10일 / 0~1일 / 2~10일
    full = [0.0] + path   # 앞에 기준점 0
    return dict(before=round(full[10] - full[0], 2), day01=round(full[12] - full[10], 2), after=round(full[21] - full[12], 2))


beats = [e for e in ev_ok if e["surprise_pct"] > 0]
misses = [e for e in ev_ok if e["surprise_pct"] <= 0]
# 무작위 기준선: 같은 종목, 아무 날짜나 골라 같은 계산을 2,000번
plac = []
codes_ev = [e["code"] for e in ev_ok]
cand = [d0 for d0 in kdays if START <= d0 <= END_A]
while len(plac) < 2000:
    code = RNG.choice(codes_ev)
    pth = car_path(code, RNG.choice(cand))
    if pth:
        full = [0.0] + pth
        plac.append((full[12] - full[10], full[21] - full[0], full[10] - full[0], full[21] - full[12]))
plac01 = sorted(abs(x[0]) for x in plac)


def pct_rank(v, arr):
    return round(bisect_left(arr, v) / len(arr) * 100, 1)


q2 = dict(
    n_events=len(ev_ok), n_beat=len(beats), n_miss=len(misses), n_skipped=len(skipped),
    skipped_reasons={k: sum(1 for s in skipped if s["reason"].startswith(k[:6])) for k in ("직전 표 저장일과", "직전 표에 그 분기")},
    path_all=avg_path(ev_ok), path_beat=avg_path(beats), path_miss=avg_path(misses),
    seg_all=seg(avg_path(ev_ok)), seg_beat=seg(avg_path(beats)), seg_miss=seg(avg_path(misses)),
    placebo_seg=dict(before=round(st.mean(x[2] for x in plac), 2), day01=round(st.mean(x[0] for x in plac), 2), after=round(st.mean(x[3] for x in plac), 2)),
    placebo_abs01_median=round(st.median(plac01), 2), placebo_abs01_p90=round(plac01[int(len(plac01) * .9)], 2),
    event_abs01_median=round(st.median(abs(([0.0] + e["car"])[12] - ([0.0] + e["car"])[10]) for e in ev_ok), 2),
    lag_median=st.median(e["lag_days"] for e in ev_ok),
    lag_by_q={q: st.median([e["lag_days"] for e in ev_ok if e["period"][5:7] == q]) for q in ("03", "06", "09", "12")
              if any(e["period"][5:7] == q for e in ev_ok)},
    lag_hist=[[lo, sum(1 for e in ev_ok if lo <= e["lag_days"] < lo + 10)] for lo in range(20, 120, 10)],
    events=[dict(name=e["name"], period=e["period"], date=e["date"], lag=e["lag_days"], est=e["estimate"], act=e["actual"],
                 surprise=r1(e["surprise_pct"]), car01=round(([0.0] + e["car"])[12] - ([0.0] + e["car"])[10], 2),
                 car_m10=round(([0.0] + e["car"])[10], 2)) for e in sorted(ev_ok, key=lambda e: e["date"])],
)
# 정의 바꿔 보기 1: 사건일을 표가 바뀐 날보다 off 거래일 앞당기면 0~1일 반응이 커지는가
def car01(code, d0, off):
    i0 = bisect_left(kdays, d0) + off
    if i0 < 11 or i0 + 10 >= len(kdays):
        return None
    pth = car_path(code, kdays[i0])
    return None if pth is None else ([0.0] + pth)[12] - ([0.0] + pth)[10]


shift_rows = []
for off in (0, -10, -20, -30, -40, -50):
    v = [(car01(e["code"], e["date"], off), e["surprise_pct"]) for e in ev_ok]
    v = [x for x in v if x[0] is not None]
    b = [x for x, s_ in v if s_ > 0]
    m = [x for x, s_ in v if s_ <= 0]
    shift_rows.append([off, round(st.median(abs(x) for x, _ in v), 2), round(st.mean(b) - st.mean(m), 2), len(v)])
q2["shift"] = shift_rows
# 정의 바꿔 보기 2: 사건일을 '통상 발표 시기'(분기 말 +25일, 4분기는 +38일)로 잡기
prox = []
for e in ev_ok:
    qe = D(e["period"][:4] + {"03": "-03-31", "06": "-06-30", "09": "-09-30", "12": "-12-31"}[e["period"][5:7]])
    d_proxy = (qe + timedelta(days=38 if e["period"][5:7] == "12" else 25)).isoformat()
    pth = car_path(e["code"], d_proxy)
    if pth:
        prox.append((pth, e["surprise_pct"]))
pb_ = [x for x, s_ in prox if s_ > 0]
pm_ = [x for x, s_ in prox if s_ <= 0]
q2["proxy"] = dict(n=len(prox), path_beat=[round(st.mean(x[k] for x in pb_), 3) for k in range(21)],
                   path_miss=[round(st.mean(x[k] for x in pm_), 3) for k in range(21)],
                   seg_beat=seg([round(st.mean(x[k] for x in pb_), 3) for k in range(21)]),
                   seg_miss=seg([round(st.mean(x[k] for x in pm_), 3) for k in range(21)]),
                   abs01_median=round(st.median(abs(([0.0] + x)[12] - ([0.0] + x)[10]) for x, _ in prox), 2))
# 내 수집분(2026년 10~11월): 3분기 실적 발표 주간의 하루 초과수익률이 가장 컸던 날
ann = []
for code in BANKS:
    s_ = [d0 for d0 in sorted(close[code]) if "2026-10-16" <= d0 <= "2026-11-06"]
    best = None
    for x, y in zip(s_, s_[1:]):
        if x in kospi and y in kospi:
            ex = (close[code][y] / close[code][x] - kospi[y] / kospi[x]) * 100
            if best is None or abs(ex) > abs(best[1]):
                best = (y, round(ex, 1))
    if best:
        ann.append([SHORT[code], best[0], best[1]])
q2["npay_biggest_day"] = sorted(ann, key=lambda r: r[1])

# 비교용: 서버에서 따로 만든 실적 전환표(earnings_transitions.csv)와 날짜가 같은 비율
try:
    tr = {(r["code"], r["period"]): r["first_actual_observed_date"]
          for r in csv.DictReader(open(ROOT / "data/processed/archive/earnings_transitions.csv", encoding="utf-8-sig"))
          if r["frequency"] == "quarterly" and r["code"] in BANKS}
    same = sum(1 for e in ev_ok if tr.get((e["code"], e["period"])) == e["date"])
    q2["check_vs_server"] = [same, sum(1 for e in ev_ok if (e["code"], e["period"]) in tr)]
except FileNotFoundError:
    pass

# ------------------------------------------------------------------ 4. 질문 3: 추정치 오차와 수정 경로
for e in ev_ok:
    e["err_last"] = (e["actual"] - e["estimate"]) / abs(e["estimate"]) * 100
    first = e["est_hist"][0]
    e["err_first"] = (e["actual"] - first[1]) / abs(first[1]) * 100
    e["first_est_days"] = (D(e["date"]) - D(first[0])).days
by_stock = defaultdict(list)
for e in ev_ok:
    by_stock[e["code"]].append(e["err_last"])
q3_stocks = sorted(([SHORT[c], round(st.median(abs(x) for x in v), 1), round(st.mean(v), 1), len(v), [round(x, 1) for x in v]]
                    for c, v in by_stock.items()), key=lambda r: -r[1])
# 수정 경로: 발표 n일 전 추정치가 실제치보다 몇 % 높았나 (양수 = 추정치가 실제보다 높았다 = 낙관)
bins = [180, 150, 120, 90, 60, 30, 10, 1]
path_rows = []
for nb in bins:
    vals = []
    for e in ev_ok:
        target = D(e["date"]) - timedelta(days=nb)
        hist = [(d0, v) for d0, v in e["est_hist"] if D(d0) <= target]
        if hist:
            vals.append((hist[-1][1] - e["actual"]) / abs(e["actual"]) * 100)
    path_rows.append([nb, round(st.median(vals), 2) if vals else None, len(vals)])
pos = sum(1 for e in ev_ok if e["err_last"] > 0)
n3 = len(ev_ok)
binom_p = sum(math.comb(n3, k) for k in range(n3 + 1) if abs(k - n3 / 2) >= abs(pos - n3 / 2)) / 2 ** n3
q3 = dict(stocks=q3_stocks, n=n3, positive=pos, binom_p=round(binom_p, 4), path=path_rows,
          median_abs_last=round(st.median(abs(e["err_last"]) for e in ev_ok), 1),
          median_abs_first=round(st.median(abs(e["err_first"]) for e in ev_ok), 1),
          median_first_days=st.median(e["first_est_days"] for e in ev_ok))
# 예시: 한 종목·분기의 추정치가 날짜별로 어떻게 바뀌었나 (인터랙티브용 전체 경로)
q3["paths"] = {}
for e in ev_ok:
    q3["paths"].setdefault(e["name"], []).append(dict(period=e["period"], date=e["date"], actual=e["actual"],
                                                       hist=[[d0, v] for d0, v in e["est_hist"]]))

# ------------------------------------------------------------------ 5. 질문 1: 영업이익률과 수익률
q1_rows = []
for code in BANKS:
    if code in NEW_LISTING:
        continue
    m23 = table_value(code, "annual", "2023-12", "operating_margin")
    m25 = table_value(code, "annual", "2025-12", "operating_margin")
    roe23 = table_value(code, "annual", "2023-12", "roe")
    roe25 = table_value(code, "annual", "2025-12", "roe")
    q1_rows.append(dict(code=code, name=SHORT[code], kind=KIND[code], m23=m23, m25=m25, dm=None if m23 is None or m25 is None else m25 - m23,
                        roe23=roe23, roe25=roe25, droe=None if roe23 is None or roe25 is None else roe25 - roe23,
                        ret_a=period_return(code, START, END_A), ret_b=period_return(code, START, END_B)))


def corr_block(rows, xk, yk):
    rr = [r for r in rows if r[xk] is not None and r[yk] is not None]
    x, y = [r[xk] for r in rr], [r[yk] for r in rr]
    return dict(rho=round(spearman(x, y), 2), p=round(perm_p(x, y), 3), n=len(rr))


q1 = dict(rows=[{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for r in q1_rows],
          kospi_a=round((kospi[END_A] / kospi[min(d for d in kospi if d >= START)] - 1) * 100, 1),
          kospi_b=round((kospi[END_B] / kospi[min(d for d in kospi if d >= START)] - 1) * 100, 1))
q1["corr"] = {f"{x}|{y}": corr_block(q1_rows, x, y) for x in ("m23", "dm", "roe23", "droe") for y in ("ret_a", "ret_b")}
top_level = sorted(q1_rows, key=lambda r: -r["m23"])[:5]
top_change = sorted(q1_rows, key=lambda r: -r["dm"])[:5]
q1["groups"] = dict(level=[r["name"] for r in top_level], change=[r["name"] for r in top_change],
                    level_ret_b=round(st.mean(r["ret_b"] for r in top_level), 1), change_ret_b=round(st.mean(r["ret_b"] for r in top_change), 1),
                    rest_level_ret_b=round(st.mean(r["ret_b"] for r in q1_rows if r not in top_level), 1),
                    rest_change_ret_b=round(st.mean(r["ret_b"] for r in q1_rows if r not in top_change), 1))

# ------------------------------------------------------------------ 6. 질문 4: 부채비율과 흔들림
def daily_returns(code, d1, d2, only=None):
    s = [d0 for d0 in sorted(close[code]) if d1 <= d0 <= d2]
    out = {}
    for x, y in zip(s, s[1:]):
        if x in kospi and y in kospi and (D(y) - D(x)).days <= 5:   # 연속 거래일만 (공백 건너뛴 구간 제외)
            out[y] = (close[code][y] / close[code][x] - 1) * 100
    return out


kret = {}
for x, y in zip(kdays, kdays[1:]):
    if (D(y) - D(x)).days <= 5:
        kret[y] = (kospi[y] / kospi[x] - 1) * 100
k_in = sorted(v for d0, v in kret.items() if START <= d0 <= END_B)
crash_cut = k_in[int(len(k_in) * 0.10)]          # 코스피 하루 수익률 하위 10%
crash_days = {d0 for d0, v in kret.items() if START <= d0 <= END_B and v <= crash_cut}
CRASH_WIN = ("2026-10-13", "2026-11-25")         # 2026년 10~11월 코스피 하락 구간 (6,035 → 4,698)
q4_rows = []
for code in BANKS:
    if code in NEW_LISTING:
        continue
    rets = daily_returns(code, START, END_B)
    crash = [v for d0, v in rets.items() if d0 in crash_days]
    norm = [v for d0, v in rets.items() if d0 not in crash_days]
    common = [d0 for d0 in rets if d0 in kret]
    kx = [kret[d0] for d0 in common]
    ky = [rets[d0] for d0 in common]
    mk = st.mean(kx)
    beta = sum((x - mk) * (y - st.mean(ky)) for x, y in zip(kx, ky)) / sum((x - mk) ** 2 for x in kx)
    dr = table_value(code, "annual", "2025-12", "debt_ratio")
    dr23 = table_value(code, "annual", "2023-12", "debt_ratio")
    q4_rows.append(dict(name=SHORT[code], kind=KIND[code], debt=dr, debt23=dr23, vol=round(st.pstdev(list(rets.values())), 2),
                        vol_crash=round(st.pstdev(crash), 2), vol_norm=round(st.pstdev(norm), 2),
                        mean_crash=round(st.mean(crash), 2), beta=round(beta, 2), n=len(rets), n_crash=len(crash),
                        crash_win=r1(period_return(code, CRASH_WIN[0], CRASH_WIN[1]))))
q4 = dict(rows=q4_rows, crash_cut=round(crash_cut, 2), n_crash_days=len(crash_days),
          kospi_crash_win=round((kospi[CRASH_WIN[1]] / kospi[CRASH_WIN[0]] - 1) * 100, 1), crash_win=CRASH_WIN,
          kospi_vol_crash=round(st.mean(kret[d0] for d0 in crash_days), 2))
q4["corr"] = {k: corr_block(q4_rows, "debt", k) for k in ("vol", "vol_crash", "mean_crash", "beta", "crash_win")}
q4["corr23"] = {k: corr_block(q4_rows, "debt23", k) for k in ("vol", "beta")}
q4["corr_no_small"] = {k: corr_block([r for r in q4_rows if r["name"] not in ("제주", "카카오뱅크")], "debt", k) for k in ("vol", "beta")}

# ------------------------------------------------------------------ 7. 질문 5: PBR 1 미만 종목의 2년 반 뒤
q5_rows = []
for code in BANKS:
    if code in NEW_LISTING:
        continue
    p0 = mean_window(pbr[code], START, 20, forward=True)
    pa = mean_window({k: v for k, v in pbr[code].items() if k <= END_A}, END_A, 20, forward=False)
    pb = mean_window(pbr[code], END_B, 20, forward=False)
    roe = table_value(code, "annual", "2023-12", "roe", asof=START)
    if roe is None:
        roe = table_value(code, "annual", "2023-12", "roe")
    c0 = mean_window(cap[code], START, 20, forward=True)
    q5_rows.append(dict(name=SHORT[code], kind=KIND[code], pbr0=round(p0, 2), pbr_a=round(pa, 2), pbr_b=round(pb, 2), roe23=roe,
                        ret_a=r1(period_return(code, START, END_A)), ret_b=r1(period_return(code, START, END_B)),
                        cap0=round(c0 / 1e12, 2) if c0 else None))
low = [r for r in q5_rows if r["pbr0"] < 1]
roe_med = st.median(r["roe23"] for r in low)
# PBR 월별 경로 (그림용): 매월 마지막 관측값
pbr_path = {}
for code in BANKS:
    if code in NEW_LISTING:
        continue
    m = {}
    for d0 in sorted(pbr[code]):
        if d0 >= START:
            m[d0[:7]] = pbr[code][d0]
    pbr_path[SHORT[code]] = sorted(m.items())
# 시장 전체 기준선: 아카이브 전 종목(보통주) 중 시작 PBR<1 종목이 9/2에 얼마나 1을 넘었나
start_days = [d0 for d0 in archive_days if d0 >= START][:20]
end_days = [d0 for d0 in archive_days if d0 <= END_A][-20:]


def window_mean(days_, idx):
    acc = defaultdict(list)
    for d0 in days_:
        for code, v in market_rows[d0].items():
            if v[idx]:
                acc[code].append(v[idx])
    return {c: st.mean(v) for c, v in acc.items() if len(v) >= 10}


mp0, mpa = window_mean(start_days, 1), window_mean(end_days, 1)
mc0 = {c: v[0] for c, v in market_rows[start_days[0]].items() if v[0]}
mca = {c: v[0] for c, v in market_rows[end_days[-1]].items() if v[0]}
both = [c for c in mp0 if c in mpa and mp0[c] < 1]
fin_sector = {c: market_rows[start_days[0]].get(c, (None, None, None))[2] for c in both}
mrets = sorted((mca[c] / mc0[c] - 1) * 100 for c in both if c in mc0 and c in mca)
q5 = dict(rows=q5_rows, n=len(q5_rows), n_low=len(low), cap_low_share=round(sum(r["cap0"] for r in low) / sum(r["cap0"] for r in q5_rows) * 100, 1),
          n_roe_neg=sum(1 for r in low if r["roe23"] < 0), roe_median=roe_med,
          roe_hi=[r["name"] for r in low if r["roe23"] >= roe_med], roe_lo=[r["name"] for r in low if r["roe23"] < roe_med],
          roe_hi_ret_b=round(st.mean(r["ret_b"] for r in low if r["roe23"] >= roe_med), 1),
          roe_lo_ret_b=round(st.mean(r["ret_b"] for r in low if r["roe23"] < roe_med), 1),
          resolved_a=[r["name"] for r in low if r["pbr_a"] >= 1], resolved_b=[r["name"] for r in low if r["pbr_b"] >= 1],
          path=pbr_path,
          market=dict(n_low=len(both), share_low=round(len(both) / len([c for c in mp0 if c in mpa]) * 100, 1),
                      resolved=round(sum(1 for c in both if mpa[c] >= 1) / len(both) * 100, 1),
                      median_ret=round(st.median(mrets), 1)),
          bank_resolved_a_pct=round(sum(1 for r in low if r["pbr_a"] >= 1) / len(low) * 100, 1),
          bank_median_ret_a=round(st.median(r["ret_a"] for r in low), 1))

# ------------------------------------------------------------------ 8. 업종 위치 (1차 결과 안에서)
prev = json.load(open(ROOT / "data/processed/market_analysis.json", encoding="utf-8"))
last = prev["q23"]["returns"][-1]
sector_cum = dict(zip(prev["q23"]["sectors"], last[1]))
# 은행 업종 시총가중 지수: 날마다 양쪽에 있는 종목만으로 전일 대비 수익률을 구해 곱한다 (1차와 같은 규칙)
shares = {c: cap[c][d0] / close[c][d0] for c in BANKS for d0 in [max(k for k in cap[c] if cap[c][k])] if cap[c]}
idx_days = [d0 for d0 in days_all if d0 >= "2024-04-11"]
level, bank_idx = 100.0, []
for x, y in zip(idx_days, idx_days[1:]):
    num = den = 0.0
    for c in BANKS:
        if x in close[c] and y in close[c]:
            w = cap[c].get(x) or shares[c] * close[c][x]
            num += w * (close[c][y] / close[c][x] - 1)
            den += w
    if den:
        level *= 1 + num / den
    bank_idx.append([y, round(level, 2)])
bank_a = next(v for d0, v in reversed(bank_idx) if d0 <= END_A) - 100
bank_b = bank_idx[-1][1] - 100
k0 = kospi[min(d for d in kospi if d >= "2024-04-11")]
position = dict(sectors=sorted(([k, round(v, 1)] for k, v in sector_cum.items()), key=lambda r: -r[1]),
                bank_a=round(bank_a, 1), bank_b=round(bank_b, 1),
                kospi_a=round((kospi[END_A] / k0 - 1) * 100, 1), kospi_b=round((kospi[END_B] / k0 - 1) * 100, 1),
                index=[r for i, r in enumerate(bank_idx) if i % 5 == 0 or r[0] == END_A or i == len(bank_idx) - 1],
                kospi_idx=[[d0, round(kospi[d0] / k0 * 100, 2)] for d0 in kdays if d0 >= "2024-04-11"],
                fin_rank=[k for k, _ in sorted(sector_cum.items(), key=lambda kv: -kv[1])].index("금융") + 1)

# ------------------------------------------------------------------ 9. 보고서와 데이터
research = list(csv.DictReader(open(ROOT / "data/processed/npay/npay_research.csv", encoding="utf-8-sig")))
q3_reviews = sorted({r["report_date"] for r in research if "3Q26" in r["title"]})
q2_reviews = sorted({r["report_date"] for r in research if "2Q26" in r["title"]})
still_e = []
for code in BANKS:
    vals = npay_fin.get((code, "quarter", "2026-09", "영업이익"), [])
    if vals:
        last_seen = max(vals)[0]
        still_e.append([SHORT[code], all(e == 1 for _, e, _ in vals), last_seen])
bnk = {d0: close["138930"][d0] for d0 in close["138930"] if "2026-10-20" <= d0 <= "2026-11-05"}
reports = dict(n=len(research), first=min(r["report_date"] for r in research), last=max(r["report_date"] for r in research),
               brokers=len({r["broker"] for r in research}), q3_review_dates=[q3_reviews[0], q3_reviews[-1]] if q3_reviews else None,
               q2_review_dates=[q2_reviews[0], q2_reviews[-1]] if q2_reviews else None,
               q2_still_estimate_0902=[SHORT[c] for c in BANKS if any(k[1] == "2026-06" and k[2] == 1 for k in fin[c].get(fin_days.get(c, [""])[-1], {}))],
               q3_still_estimate=still_e, last_run=open(ROOT / "data/processed/npay/npay_runs.txt").read().split()[-1].split("/")[-1],
               bnk_prices=sorted(bnk.items()),
               titles=[[r["report_date"], SHORT.get(r["code"], r["code"]), r["broker"], r["title"]] for r in research
                       if any(k in r["title"] for k in ("주주환원", "밸류", "PBR", "신뢰", "낙폭", "편안"))][:14])
k_ = lambda d0: kospi[d0]
reports["bnk_calc"] = dict(drop=round((bnk["2026-10-26"] / bnk["2026-10-23"] - 1) * 100, 1), k_drop=round((k_("2026-10-26") / k_("2026-10-23") - 1) * 100, 1),
                           rebound=round((bnk["2026-10-29"] / bnk["2026-10-26"] - 1) * 100, 1), k_rebound=round((k_("2026-10-29") / k_("2026-10-26") - 1) * 100, 1),
                           ex_drop=round((bnk["2026-10-26"] / bnk["2026-10-23"] - k_("2026-10-26") / k_("2026-10-23")) * 100, 1),
                           ex_rebound=round((bnk["2026-10-29"] / bnk["2026-10-26"] - k_("2026-10-29") / k_("2026-10-26")) * 100, 1))
# 목표주가 변화: 수집 첫날(10/13 기준) vs 마지막 (12/2 기준), 같은 기간 주가 변화
first_cons = {}
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_consensus.csv", encoding="utf-8-sig")):
    if f(r["target_price_krw"]) and r["code"] not in first_cons:
        first_cons[r["code"]] = (r["as_of_date"], f(r["target_price_krw"]))
# 목표주가·투자의견 (마지막 실행)
cons = {}
for r in csv.DictReader(open(ROOT / "data/processed/npay/npay_consensus.csv", encoding="utf-8-sig")):
    cons[r["code"]] = (r["as_of_date"], f(r["target_price_krw"]), f(r["opinion_score"]))
reports["target_change"] = [[SHORT[c], first_cons[c][0], round((cons[c][1] / first_cons[c][1] - 1) * 100, 1),
                             round((close[c][max(close[c])] / price_on(c, first_cons[c][0])[1] - 1) * 100, 1)]
                            for c in cons if c in first_cons and cons[c][1]]
reports["consensus"] = [[SHORT[c], v[0], v[1], v[2], close[c][max(close[c])], round((v[1] / close[c][max(close[c])] - 1) * 100, 1)]
                        for c, v in cons.items() if v[1]]

# ------------------------------------------------------------------ 10. 자료 범위·결합
coverage = []
for code in BANKS:
    s = sorted(close[code])
    coverage.append([SHORT[code], s[0], s[-1], sum(1 for d0 in s if d0 <= END_A), sum(1 for d0 in s if d0 > END_A),
                     len(fin_days.get(code, []))])
data = dict(files=read_files, archive_days=len(archive_days), archive_range=[archive_days[0], archive_days[-1]],
            npay_runs=len(open(ROOT / "data/processed/npay/npay_runs.txt").read().split()),
            npay_price_range=[min(d0 for (_, d0) in npay_close), max(d0 for (_, d0) in npay_close)],
            coverage=coverage, overlap=overlap,
            overlap_match=sum(1 for r in overlap if r[2] == r[3]), fin_rows=sum(len(v) for v in fin_days.values()),
            kospi_derived=[d0 for d0, s in kospi_src.items() if s.startswith("derived")],
            kospi_gap=["2026-09-03", "2026-10-12"])

out = dict(meta=dict(start=START, end_a=END_A, end_b=END_B, banks=BANKS, short=SHORT, kind=KIND),
           data=data, position=position, q1=q1, q2=q2, q3=q3, q4=q4, q5=q5, reports=reports)
a.out.parent.mkdir(parents=True, exist_ok=True)
a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("저장:", a.out, f"{a.out.stat().st_size/1024:.0f}KB")
print("질문2 사건", q2["n_events"], "넘김", q2["n_beat"], "못미침", q2["n_miss"], "제외", q2["n_skipped"], q2.get("check_vs_server"))
print("질문2 구간", q2["seg_beat"], q2["seg_miss"], "무작위 |0~1일| 중앙", q2["placebo_abs01_median"], "실적일", q2["event_abs01_median"], "지연 중앙", q2["lag_median"], q2["lag_by_q"])
print("질문2 민감도", q2["shift"], q2["proxy"]["seg_beat"], q2["proxy"]["seg_miss"], q2["proxy"]["abs01_median"], q2["npay_biggest_day"])
print("질문3", q3["stocks"][:4], "양수", q3["positive"], "/", q3["n"], "p", q3["binom_p"], q3["path"])
print("질문1", q1["corr"], q1["groups"])
print("질문4", q4["corr"], q4["crash_cut"], q4["n_crash_days"])
for r in q4_rows: print("  ", r)
print("질문5", {k: v for k, v in q5.items() if k not in ("rows", "path")})
for r in q5_rows: print("  ", r)
print("위치", position["sectors"], position["bank_a"], position["bank_b"], position["kospi_a"], position["kospi_b"])
print("보고서", {k: v for k, v in reports.items() if k not in ("titles",)})
