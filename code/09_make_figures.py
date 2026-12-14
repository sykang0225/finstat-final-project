"""보고서 그림(figures/figNN_*.png)을 만든다. 입력은 06·07·08이 만든 JSON뿐이다.

python code/09_make_figures.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
P, F = ROOT / "data/processed", ROOT / "figures"
F.mkdir(exist_ok=True)
A = json.load(open(P / "market_analysis.json", encoding="utf-8"))
B = json.load(open(P / "bank_analysis.json", encoding="utf-8"))
R = json.load(open(P / "robustness.json", encoding="utf-8"))

# 한글 글꼴: 설치된 것 중 처음 찾은 것을 쓴다 (Windows·macOS·Linux 순)
for name in ("Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR", "Noto Sans KR"):
    if any(f.name == name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = name
        break
plt.rcParams.update({"axes.unicode_minus": False, "font.size": 12, "axes.titlesize": 13,
                     "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e5e7eb", "grid.linewidth": 0.8})
BLUE, RED, GREEN, GREY, DARK = "#3182f6", "#e5484d", "#1a7f4b", "#9ca3af", "#374151"


def save(fig, name, note):
    fig.text(0.01, 0.005, note, fontsize=9, color="#6b7280", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(F / name, dpi=200)
    plt.close(fig)
    print("saved", name)


SRC1 = "자료: 교수 아카이브(네이버 금융 종목 페이지) 2024-04-15~2026-09-02, 코스피·코스닥"
SRC2 = "자료: 교수 아카이브(~2026-09-02) + Npay 증권 수집(2026-10-14~12-03), 코스피 은행 업종 10종목"

# ---------------------------------------------------------------- 그림 1: 업종별 시총 비중
q1 = A["q1"]
rows = sorted(q1["sectors"], key=lambda r: r["share"][1])
fig, ax = plt.subplots(figsize=(8, 5))
y = range(len(rows))
ax.barh([i + 0.2 for i in y], [r["share"][0] for r in rows], height=0.4, color=GREY, label="2024-04-15")
ax.barh([i - 0.2 for i in y], [r["share"][1] for r in rows], height=0.4, color=BLUE, label="2026-09-02")
ax.set_yticks(list(y), [r["wics"] for r in rows])
ax.set_xlabel("시가총액 비중 (%)")
ax.set_title("IT 비중은 43%에서 60%로 커졌다")
ax.legend(loc="lower right")
save(fig, "fig01_sector_share.png", SRC1 + ", WICS 대분류(네이버 업종을 매핑)")

# ---------------------------------------------------------------- 그림 2: 상위 30 유지 개수와 무작위 기준선
c1 = R["c1"]
fig, ax = plt.subplots(figsize=(8, 5))
ns = ["10", "30", "50"]
x = range(len(ns))
ax.bar(x, [c1["retained"][n] / int(n) * 100 for n in ns], width=0.5, color=BLUE, label="실제 유지 비율")
for i, n in enumerate(ns):
    b = c1["baseline"][n]
    ax.errorbar(i, b["mean"] / int(n) * 100, yerr=[[(b["mean"] - b["p05"]) / int(n) * 100],
                                                   [(b["p95"] - b["mean"]) / int(n) * 100]],
                fmt="o", color=DARK, capsize=6, label="무작위 기준선(평균, 90% 구간)" if i == 0 else None)
ax.set_xticks(list(x), [f"상위 {n}\n실제 {c1['retained'][n]}개 · 기준선 {c1['baseline'][n]['mean']}개" for n in ns])
ax.set_ylabel("시작일 상위 종목이 끝날에도 남은 비율 (%)")
ax.set_ylim(0, 105)
ax.set_title("상위 30에서 20개가 남은 것은 무작위 기준선(평균 20.2개)과 같다")
ax.legend(loc="upper left")
save(fig, "fig02_top30_retention.png", SRC1 + f", 두 날짜 모두 있는 {c1['n_both']:,}종목의 시총 배율을 2,000번 섞어 기준선 계산")

# ---------------------------------------------------------------- 그림 3: 업종 누적 수익률(시총 가중 vs 동일 가중)
q23 = A["q23"]
secs = q23["sectors"]
fig, axes = plt.subplots(2, 1, figsize=(8, 8), sharex=True)
for ax, key, title in ((axes[0], "returns", "시가총액 가중"), (axes[1], "equal_returns", "동일 가중")):
    pts = q23[key]
    dates = [p[0] for p in pts]
    final = {s: pts[-1][1][i] for i, s in enumerate(secs)}
    for i, s in enumerate(secs):
        hl = s in ("IT", "산업재")
        ax.plot(dates, [p[1][i] for p in pts], color=BLUE if s == "IT" else (GREEN if s == "산업재" else GREY),
                lw=2.4 if hl else 1.1, zorder=3 if hl else 2)
    placed = []
    for s in sorted(dict.fromkeys(sorted(secs, key=lambda s: -final[s])[:3] + ["IT"]), key=lambda s: -final[s]):
        yv = final[s]
        span = ax.get_ylim()[1] - ax.get_ylim()[0]
        while any(abs(yv - q) < span * 0.06 for q in placed):
            yv -= span * 0.02
        placed.append(yv)
        ax.text(len(dates) - 0.6, yv, f"{s} {final[s]:+.0f}%", fontsize=10, va="center")
    ax.axhline(0, color=DARK, lw=0.8)
    ax.set_title(f"{title}: 1위 {max(final, key=final.get)} ({max(final.values()):+.0f}%)")
    ax.set_ylabel("누적 수익률 (%)")
axes[1].set_xticks(range(0, len(dates), 6), [d[:7] for d in dates[::6]])
fig.suptitle("가중 방식을 바꾸면 1위 업종이 IT에서 산업재로 바뀐다", fontsize=14)
save(fig, "fig03_sector_cumret.png", SRC1 + ", 월말 누적. 하루 수익률 |r|≤35%, 업종당 5종목 이상인 날만")

# ---------------------------------------------------------------- 그림 4: 업종 간 퍼짐
fig, ax = plt.subplots(figsize=(8, 5))
sp = q23["spread"]
ax.plot([p[0] for p in sp], [p[1] for p in sp], color=BLUE, lw=2, marker="o", ms=3)
ax.set_xticks(range(0, len(sp), 6), [p[0][:7] for p in sp][::6])
ax.set_ylabel("10개 업종 누적 수익률의 표준편차 (%p)")
h = q23["spread_half"]
ax.set_title(f"업종 간 격차는 기간 전반 {h[0]}%p에서 후반 {h[1]}%p로 벌어졌다")
save(fig, "fig04_sector_spread.png", SRC1 + ", 월말마다 시작일부터의 누적 수익률로 계산, 반기 비교는 가운데값")

# ---------------------------------------------------------------- 그림 5: 이동 창 평균 상관 + 시장 수익률
c3 = R["c3"]
fig, axes = plt.subplots(2, 1, figsize=(8, 7), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
idx = {d: i for i, (d, _) in enumerate(c3["mkt"])}
for w, col in (("60", BLUE), ("120", GREEN)):
    pts = c3["roll"][w]
    axes[0].plot([idx[p[0]] for p in pts], [p[1] for p in pts], color=col, lw=2, label=f"{w}일 창 (피어슨)")
    axes[0].plot([idx[p[0]] for p in pts], [p[2] for p in pts], color=col, lw=1, ls="--", label=f"{w}일 창 (스피어만)")
axes[0].set_ylabel("업종 45쌍 평균 상관")
axes[0].legend(loc="upper left", fontsize=10, ncol=2)
axes[0].set_title("60일 피어슨의 2024-08~11 계단은 8월 5일 하루 때문이다\n(스피어만에서는 거의 사라짐). 2026년 상승은 모든 정의에서 나타난다", fontsize=12)
mk = c3["mkt"]
axes[1].bar(range(len(mk)), [m[1] for m in mk], color=[RED if abs(m[1]) >= c3["threshold"] else GREY for m in mk], width=1)
axes[1].set_ylabel("코스피\n하루 수익률 (%)")
ticks = [i for i, (d, _) in enumerate(mk) if d[5:7] in ("01", "07") and (i == 0 or mk[i - 1][0][5:7] != d[5:7])]
axes[1].set_xticks(ticks, [mk[i][0][:7] for i in ticks])
save(fig, "fig05_rolling_corr.png", SRC1 + ", WICS 10업종 시총가중 일간 수익률, 빨간 막대 = 급변일(|코스피| 상위 10%)")

# ---------------------------------------------------------------- 그림 6: 급변일 상관 보정 비교
fig, ax = plt.subplots(figsize=(8, 5))
labels = ["보통일", "급변일\n(피어슨)", "급변일\n(스피어만)", "급변일\n(Forbes·Rigobon 보정)", "급변 하락일", "급변 상승일"]
vals = [c3["pearson"]["normal"], c3["pearson"]["high"], c3["spearman"]["high"], c3["fr"]["high_adj"], c3["down"], c3["up"]]
cols = [GREY, BLUE, BLUE, GREEN, RED, BLUE]
ax.bar(range(len(vals)), vals, color=cols, width=0.6)
for i, v in enumerate(vals):
    ax.text(i, v + 0.02, f"{v:.2f}", ha="center")
ax.axhline(c3["pearson"]["normal"], color=DARK, lw=0.8, ls="--")
ax.set_xticks(range(len(vals)), labels, fontsize=10)
ax.set_ylabel("업종 45쌍 평균 상관")
ax.set_title("급변일 상관 0.82는 변동성 보정 뒤 0.29로, 보통일(0.36)보다 높지 않다")
save(fig, "fig06_corr_adjust.png", SRC1 + f", 급변일 {c3['n_high']}일(하락 {c3['n_down']}·상승 {c3['n_up']}), 보통일 {c3['n_days'] - c3['n_high']}일")

# ---------------------------------------------------------------- 그림 7: 거래량 급증 뒤 수익률
c4 = R["c4"]
fig, axes = plt.subplots(2, 1, figsize=(8, 7), sharex=True)
hz = ["5", "10", "20"]
for ax, key, title in ((axes[0], "raw", "그대로 본 수익률"), (axes[1], "excess", "같은 기간 코스피를 뺀 초과 수익률")):
    for j, (k, lab, col) in enumerate((("all", "모든 종목-일(기준선)", GREY), ("2", "급증 (20일 가운데값의 2배 이상)", BLUE),
                                       ("3", "급증 (3배 이상)", RED))):
        ax.bar([i + (j - 1) * 0.25 for i in range(3)], [c4[k][h][key] for h in hz], width=0.25, color=col, label=lab)
    ax.axhline(0, color=DARK, lw=0.8)
    ax.set_ylabel("가운데값 (%)")
    ax.set_title(title)
axes[0].legend(fontsize=10, loc="lower left")
axes[1].set_xticks(range(3), [f"급증 후 {h}거래일" for h in hz])
fig.suptitle("거래량이 급증한 종목은 이후 기준선보다 덜 올랐다", fontsize=14)
save(fig, "fig07_volume_surge.png", SRC1 + f", 급증 {c4['2']['5']['n']:,}건(2배)·{c4['3']['5']['n']:,}건(3배), 기준선 {c4['all']['5']['n']:,}건")

# ---------------------------------------------------------------- 그림 8: 은행 업종 vs 코스피
from datetime import date  # noqa: E402
pos = B["position"]
D = date.fromisoformat
fig, ax = plt.subplots(figsize=(8, 5))
ax.plot([D(p[0]) for p in pos["kospi_idx"]], [p[1] for p in pos["kospi_idx"]], color=GREY, lw=1.6, label="코스피")
ax.plot([D(p[0]) for p in pos["index"]], [p[1] for p in pos["index"]], color=BLUE, lw=2.2, label="은행 업종(시총 가중)")
ax.axvspan(D("2026-09-03"), D("2026-10-13"), color="#f3f4f6", zorder=0)
ax.set_ylabel("2024-04-11 = 100")
ax.legend()
ax.set_title(f"은행은 +{pos['bank_a']}%로 코스피(+{pos['kospi_a']}%)보다 덜 올랐다 (~9/2)")
save(fig, "fig08_bank_vs_kospi.png", SRC2 + ", 회색 구간 = 두 자료 사이 빈 기간")

# ---------------------------------------------------------------- 그림 9: 재무 1
q = B["q1"]
fig, axes = plt.subplots(2, 1, figsize=(8, 9))
for ax, xk, lab in ((axes[0], "m23", "2023년 영업이익률 (%)"), (axes[1], "roe23", "2023년 ROE (%)")):
    c = q["corr"][f"{xk}|ret_a"]
    for r in q["rows"]:
        col = GREEN if r["name"] == "JB" else RED if r["name"] == "카카오뱅크" else (BLUE if r["kind"] == "대형 금융지주" else GREY)
        ax.scatter(r[xk], r["ret_a"], s=60, color=col, zorder=3)
        off = {"신한": (-30, 8), "우리": (-34, -4), "KB": (8, -12), "하나": (8, -4)}.get(r["name"], (6, 4)) if xk == "roe23" \
            else {"KB": (-28, 6), "우리": (6, -12), "하나": (-34, 2)}.get(r["name"], (6, 4))
        ax.annotate(r["name"], (r[xk], r["ret_a"]), xytext=off, textcoords="offset points", fontsize=11)
    ax.axhline(0, color=DARK, lw=0.8)
    ax.set_xlabel(lab)
    ax.set_ylabel("주가 수익률 (%)\n2024-04-15 → 2026-09-02")
    ax.set_title(f"{lab[:-4]}로 줄 세우면 순위상관 ρ = {c['rho']:.2f} (무작위로 섞어 나올 확률 {c['p'] * 100:.0f}%)")
fig.suptitle("이익률이 같은 JB(초록)와 카카오뱅크(빨강)는 ROE에서 갈린다", fontsize=14)
save(fig, "fig09_margin_roe.png", SRC2 + ", 파란 점 = 4대 금융지주, 케이뱅크(2026년 상장) 제외")

# ---------------------------------------------------------------- 그림 10: 재무 2 누적 초과 수익률 경로
pr = B["q2"]["proxy"]
fig, ax = plt.subplots(figsize=(8, 5))
xs = list(range(-10, 11))
ax.plot(xs, pr["path_beat"], color=BLUE, lw=2.2, marker="o", ms=4, label=f"추정보다 좋았던 분기")
ax.plot(xs, pr["path_miss"], color=RED, lw=2.2, marker="o", ms=4, label=f"추정보다 나빴던 분기")
ax.axvline(0, color=DARK, lw=0.8, ls="--")
ax.axhline(0, color=DARK, lw=0.8)
ax.set_xticks(range(-10, 11, 2))
ax.set_xlabel("발표일(분기 말 +25일, 4분기는 +38일)로부터 거래일")
ax.set_ylabel("누적 초과 수익률 (%, 코스피 차감)")
ax.legend()
ax.set_title("나쁜 실적은 발표 뒤에도 9거래일 동안 4.66%p 더 떨어졌다")
save(fig, "fig10_car_paths.png", SRC2 + f", 사건 {pr['n']}건, 평균 경로")

# ---------------------------------------------------------------- 그림 11: 재무 2 실적 표 변경 지연
lh = B["q2"]["lag_hist"]
fig, ax = plt.subplots(figsize=(8, 5))
ax.bar([a + 5 for a, _ in lh], [n for _, n in lh], width=9, color=GREY)
ax.axvspan(24, 37, color=BLUE, alpha=0.15)
ax.text(30.5, max(n for _, n in lh) * 0.9, "증권사 실적 리뷰\n(분기 말 +24~37일)", ha="center", color=BLUE)
ax.axvline(B["q2"]["lag_median"], color=RED, lw=1.5)
ax.text(B["q2"]["lag_median"] + 16, max(n for _, n in lh) * 0.7, f"표 변경 가운데값 {B['q2']['lag_median']:.0f}일", color=RED)
ax.set_xlabel("분기 말부터 실적 표가 추정치→실제치로 바뀐 날까지 (달력 일)")
ax.set_ylabel("사건 수")
ax.set_title("실적 표는 실제 발표보다 약 6주 늦게 바뀐다")
save(fig, "fig11_table_lag.png", SRC2 + ", 사건 62건(1·2·3분기)")

# ---------------------------------------------------------------- 그림 12: 재무 3 종목별 추정 오차
st3 = B["q3"]["stocks"]
fig, ax = plt.subplots(figsize=(8, 5.5))
for i, (name, mabs, med, n, errs) in enumerate(sorted(st3, key=lambda r: r[1])):
    ax.scatter(errs, [i] * len(errs), color=[GREEN if e > 0 else RED for e in errs], s=40, zorder=3)
    ax.text(max(max(errs), 0) + 3, i, f"절댓값 가운데값 {mabs:.1f}%", va="center", fontsize=10, color=DARK)
ax.set_yticks(range(len(st3)), [r[0] for r in sorted(st3, key=lambda r: r[1])])
ax.axvline(0, color=DARK, lw=0.8)
ax.set_xlabel("(실제 영업이익 − 발표 직전 추정치) ÷ 추정치 (%)   ← 기대보다 나쁨 | 좋음 →")
ax.set_title("추정치가 크게 빗나간 곳은 BNK·우리·iM, 방향은 한쪽으로 쏠리지 않았다")
save(fig, "fig12_estimate_errors.png", SRC2 + f", 분기 {B['q3']['n']}건, 실제가 더 좋았던 건 {B['q3']['positive']}건")

# ---------------------------------------------------------------- 그림 13: 재무 4 부채비율과 변동성
q4 = B["q4"]
fig, ax = plt.subplots(figsize=(8, 5))
for r in q4["rows"]:
    ax.scatter(r["debt"], r["vol"], s=60, color=BLUE if r["kind"] == "대형 금융지주" else GREY, zorder=3)
    ax.annotate(r["name"], (r["debt"], r["vol"]), xytext=(6, 4), textcoords="offset points", fontsize=11)
ax.set_xlabel("2025년 부채비율 (%)")
ax.set_ylabel("일간 수익률 표준편차 (%)")
c = q4["corr"]["vol"]
ax.set_title(f"부채비율이 높은 은행일수록 덜 흔들렸다 (ρ = {c['rho']}, 무작위 확률 {c['p'] * 100:.1f}%)")
save(fig, "fig13_debt_vol.png", SRC2 + ", 2024-04-15~2026-12-03, 파란 점 = 4대 금융지주")

# ---------------------------------------------------------------- 그림 14: 재무 5 PBR
q5 = B["q5"]
rows5 = sorted(q5["rows"], key=lambda r: r["pbr0"])
fig, ax = plt.subplots(figsize=(8, 5))
for i, r in enumerate(rows5):
    ax.plot([r["pbr0"], r["pbr_a"]], [i, i], color=GREY, lw=2, zorder=1)
    ax.scatter(r["pbr0"], i, color=GREY, s=50, zorder=2, label="2024-04-15" if i == 0 else None)
    ax.scatter(r["pbr_a"], i, color=BLUE, s=60, zorder=3, label="2026-09-02" if i == 0 else None)
    ax.scatter(r["pbr_b"], i, color=RED, marker="x", s=60, zorder=3, label="2026-12-03" if i == 0 else None)
ax.axvline(1, color=DARK, lw=1.2, ls="--")
ax.set_yticks(range(len(rows5)), [r["name"] for r in rows5])
ax.set_xlabel("PBR (배)")
ax.legend(loc="lower right")
ax.set_title("10곳 중 9곳이 PBR 1 미만에서 출발했고, 9/2에 1을 넘은 곳은 KB 한 곳이었다")
save(fig, "fig14_pbr.png", SRC2 + ", PBR = 주가 ÷ BPS(네이버·Npay 표시값)")
