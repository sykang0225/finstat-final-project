"""보고서용 기준선과 민감도 계산. 06·07의 결과는 바꾸지 않고, 정의를 하나씩 바꿔 다시 계산한 값만 모은다.

공통 1  상위 30 유지 개수의 무작위 기준선(종목 수익률을 서로 섞어 다시 순위를 매김), 상위 10·50으로 바꾼 결과,
        업종별 순위 이동 M[s] = 평균 |rank(시작) - rank(끝)| 과 업종 이름을 섞은 기준선, 한쪽 날짜에만 있는 종목 수
공통 3  Forbes·Rigobon 보정 상관, 스피어만 상관, 급변일을 하락일·상승일로 나눈 상관, 이동 창 60일·120일
공통 4  급증 뒤 수익률에서 같은 기간 코스피 수익률을 뺀 초과 수익률
재무 1·4 종목 하나씩 빼고 다시 구한 순위상관(최소·최대)

python code/08_robustness.py   (입력은 data/processed, 출력은 data/processed/robustness.json)
"""
import csv, gzip, io, json, math, random, statistics as st, sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
P = ROOT / "data/processed"
sys.path.insert(0, str(HERE / "lib"))
from wics import wics  # noqa: E402

START, END = "2024-04-15", "2026-09-02"
SEED, SHUFFLES = 20261226, 2000
rng = random.Random(SEED)


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    return st.correlation(ranks(x), ranks(y))


def rows_of(path):
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as h:
        return [r for r in csv.DictReader(h)
                if r["market"] in {"KOSPI", "KOSDAQ"} and r["parse_status"] == "ok" and not r["conflict_fields"]]


def ranking(rows):  # 06_market_analysis.py와 같은 규칙
    rs = sorted((r for r in rows if r["market_cap_krw"] and wics(r["sector"])),
                key=lambda r: (-int(r["market_cap_krw"]), r["code"]))
    return {r["code"]: dict(rank=i, cap=int(r["market_cap_krw"]), wics=wics(r["sector"])) for i, r in enumerate(rs, 1)}


out = {}

# ------------------------------------------------------------------ 공통 1
r0 = ranking(rows_of(P / f"daily_stocks/{START}.csv.gz"))
r1 = ranking(rows_of(P / f"daily_stocks/{END}.csv.gz"))
both = sorted(set(r0) & set(r1))
only0, only1 = len(set(r0) - set(r1)), len(set(r1) - set(r0))


def top(r, n):
    return {c for c, v in r.items() if v["rank"] <= n}


retained = {n: len(top(r0, n) & top(r1, n)) for n in (10, 30, 50)}
# 기준선: 두 날짜에 모두 있는 종목의 시총 배율(끝/시작)을 서로 섞어 시작 시총에 곱한 뒤 상위 n을 다시 뽑는다
cap0 = [r0[c]["cap"] for c in both]
mult = [r1[c]["cap"] / r0[c]["cap"] for c in both]
top0_idx = {n: set(sorted(range(len(both)), key=lambda i: -cap0[i])[:n]) for n in (10, 30, 50)}
sim = {n: [] for n in (10, 30, 50)}
for _ in range(SHUFFLES):
    m = mult[:]
    rng.shuffle(m)
    new = sorted(range(len(both)), key=lambda i: -cap0[i] * m[i])
    for n in sim:
        sim[n].append(len(top0_idx[n] & set(new[:n])))
base = {n: dict(mean=round(st.mean(v), 1), p05=sorted(v)[int(.05 * len(v))], p95=sorted(v)[int(.95 * len(v))],
                p_low=round(sum(x <= retained[n] for x in v) / len(v), 3)) for n, v in sim.items()}

# 업종별 순위 이동: 두 날짜 모두 있는 종목의 |순위 변화|. 순위는 공통 종목 안에서 다시 매긴다
rk0 = {c: i for i, c in enumerate(sorted(both, key=lambda c: -r0[c]["cap"]), 1)}
rk1 = {c: i for i, c in enumerate(sorted(both, key=lambda c: -r1[c]["cap"]), 1)}
move = [abs(rk0[c] - rk1[c]) for c in both]
label = [r1[c]["wics"] for c in both]
sectors = sorted(set(label))
M = {s: st.mean(m for m, l in zip(move, label) if l == s) for s in sectors}
null = defaultdict(list)
for _ in range(SHUFFLES):
    lab = label[:]
    rng.shuffle(lab)
    acc = defaultdict(list)
    for m, l in zip(move, lab):
        acc[l].append(m)
    for s in sectors:
        null[s].append(st.mean(acc[s]))
m_rows = []
for s in sectors:
    v = sorted(null[s])
    m_rows.append(dict(wics=s, n=label.count(s), M=round(M[s], 1), p05=round(v[int(.05 * len(v))], 1),
                       p95=round(v[int(.95 * len(v))], 1),
                       p_high=round(sum(x >= M[s] for x in v) / len(v), 3)))
out["c1"] = dict(n_start=len(r0), n_end=len(r1), n_both=len(both), only_start=only0, only_end=only1,
                 retained=retained, baseline=base, overall_move_median=st.median(move), sector_move=m_rows)

# ------------------------------------------------------------------ 공통 3
with ZipFile(P / "wics_sector_daily.zip") as z:
    sd = list(csv.DictReader(io.StringIO(z.read("sector_daily.csv").decode("utf-8-sig"))))
    ss = list(csv.DictReader(io.StringIO(z.read("sessions.csv").decode("utf-8-sig"))))
good = {r["trade_date"]: float(r["kospi_return_pct"]) for r in ss if r["status"] == "ok"}
g = defaultdict(dict)
for r in sd:
    if r["trade_date"] in good and r["cap_weighted_pct"]:
        g[r["trade_date"]][r["sector"]] = float(r["cap_weighted_pct"])
secs = sorted({s for v in g.values() for s in v})
days = sorted(d for d, v in g.items() if len(v) == len(secs))
pairs = [(i, j) for i in range(len(secs)) for j in range(i + 1, len(secs))]


def avg_corr(sub, fn=st.correlation):
    ser = [[g[d][s] for d in sub] for s in secs]
    return st.mean(fn(ser[i], ser[j]) for i, j in pairs)


def fr_corr(high, low):
    """Forbes·Rigobon(2002): 큰 날 상관을 시장 분산 비율 δ로 보정한 뒤 쌍별 평균."""
    mk_h, mk_l = [good[d] for d in high], [good[d] for d in low]
    delta = st.pvariance(mk_h) / st.pvariance(mk_l) - 1
    ser = [[g[d][s] for d in high] for s in secs]
    vals = []
    for i, j in pairs:
        rho = st.correlation(ser[i], ser[j])
        vals.append(rho / math.sqrt(1 + delta * (1 - rho ** 2)))
    return st.mean(vals), delta


thr = sorted(abs(good[d]) for d in days)[int(.9 * len(days))]
high = [d for d in days if abs(good[d]) >= thr]
low = [d for d in days if abs(good[d]) < thr]
down = [d for d in high if good[d] < 0]
up = [d for d in high if good[d] > 0]
fr, delta = fr_corr(high, low)
c3 = dict(n_days=len(days), threshold=round(thr, 3), n_high=len(high), n_down=len(down), n_up=len(up),
          pearson=dict(high=round(avg_corr(high), 3), normal=round(avg_corr(low), 3)),
          spearman=dict(high=round(avg_corr(high, spearman), 3), normal=round(avg_corr(low, spearman), 3)),
          fr=dict(high_adj=round(fr, 3), delta=round(delta, 2)),
          down=round(avg_corr(down), 3), up=round(avg_corr(up), 3),
          high_2026=sum(d >= "2026" for d in high))
thr20 = sorted(abs(good[d]) for d in days)[int(.8 * len(days))]
h20 = [d for d in days if abs(good[d]) >= thr20]
l20 = [d for d in days if abs(good[d]) < thr20]
fr20, delta20 = fr_corr(h20, l20)
c3["top20"] = dict(threshold=round(thr20, 3), n_high=len(h20), high=round(avg_corr(h20), 3),
                   normal=round(avg_corr(l20), 3), high_adj=round(fr20, 3), delta=round(delta20, 2))
roll = {}
for w in (60, 120):
    roll[w] = [[days[i - 1], round(avg_corr(days[i - w:i]), 3), round(avg_corr(days[i - w:i], spearman), 3)]
               for i in range(w, len(days) + 1, 5)]
c3["roll"] = roll
c3["mkt"] = [[d, good[d]] for d in days]
out["c3"] = c3

# ------------------------------------------------------------------ 공통 4: 06과 같은 급증 규칙 + 시장 대비 초과 수익률
sessions = list(csv.DictReader(open(P / "sessions.csv", encoding="utf-8-sig")))
sess_index = {r["trade_date"]: i for i, r in enumerate(sessions)}
good_s = {r["trade_date"] for r in sessions if r["status"] == "ok"}
kospi = {r["trade_date"]: float(r["close"]) for r in csv.DictReader(open(P / "kospi_reference.csv", encoding="utf-8-sig"))}
obs = defaultdict(list)
prev_k = None
for f in sorted((P / "daily_stocks").glob("*.csv.gz")):
    day = f.name[:10]
    if day not in good_s:
        continue
    for r in rows_of(f):
        if r["sector"] and r["volume_shares"] and r["previous_close_krw"]:
            obs[r["code"]].append((sess_index[day], int(r["volume_shares"]), int(r["close_krw"]),
                                   int(r["previous_close_krw"]), day))
res = {c: defaultdict(list) for c in (0, 2, 3)}  # 0 = 급증과 상관없이 같은 조건을 만족한 모든 종목-일(기준선)
for seq in obs.values():
    seg = []
    for item in seq:
        idx, vol, close, prv = item[:4]
        if seg and (idx != seg[-1][0] + 1 or prv != seg[-1][2]):
            seg = []
        if not prv or abs(close / prv - 1) > .35:
            seg = []
            continue
        seg.append(item)
        if len(seg) < 41:
            continue
        pt = len(seg) - 21
        base_v = st.median(x[1] for x in seg[pt - 20:pt])
        cur = seg[pt]
        if base_v <= 0:
            continue
        for c in res:
            if cur[1] >= c * base_v:
                for hz in (5, 10, 20):
                    d0, d1 = cur[4], seg[pt + hz][4]
                    if d0 in kospi and d1 in kospi:
                        raw = 100 * (seg[pt + hz][2] / cur[2] - 1)
                        mk = 100 * (kospi[d1] / kospi[d0] - 1)
                        res[c][hz].append((raw, raw - mk))
out["c4"] = {("all" if c == 0 else str(c)): {str(hz): dict(n=len(v), raw=round(st.median(x[0] for x in v), 3),
                                    excess=round(st.median(x[1] for x in v), 3),
                                    excess_pos=round(sum(x[1] > 0 for x in v) / len(v), 3))
                      for hz, v in d.items()} for c, d in res.items()}

# ------------------------------------------------------------------ 재무 1·4: 종목 하나씩 빼기
B = json.load(open(P / "bank_analysis.json", encoding="utf-8"))


def loo(rows, x, y):
    full = spearman([r[x] for r in rows], [r[y] for r in rows])
    vals = []
    for k in range(len(rows)):
        rs = rows[:k] + rows[k + 1:]
        vals.append((round(spearman([r[x] for r in rs], [r[y] for r in rs]), 2), rows[k]["name"]))
    return dict(full=round(full, 2), min=min(vals), max=max(vals))


out["f1_loo"] = {k: loo(B["q1"]["rows"], k, "ret_a") for k in ("m23", "roe23")}
out["f4_loo"] = loo(B["q4"]["rows"], "debt", "vol")

(P / "robustness.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "c3"}, ensure_ascii=False)[:3000])
print({k: v for k, v in out["c3"].items() if k not in ("roll", "mkt")})
