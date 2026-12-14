"""업종 일간 수익률(sector_daily.csv, sessions.csv가 든 ZIP)에서 누적 수익률·퍼짐·상관을 요약한다. 1차 질문 2·3에서 쓴다."""
from collections import defaultdict
import csv
import io
from pathlib import Path
from statistics import correlation, mean, median, pvariance, sqrt
from itertools import combinations
from zipfile import ZipFile


def sector_summary(path):
    def read(name):
        with ZipFile(path) as archive:
            member, = [n for n in archive.namelist() if Path(n).name == name]
            return list(csv.DictReader(io.StringIO(archive.read(member).decode("utf-8-sig"))))

    good = {r["trade_date"]:float(r["kospi_return_pct"]) for r in read("sessions.csv") if r["status"]=="ok"}
    groups = defaultdict(dict)
    equal_groups = defaultdict(dict)
    counts = defaultdict(dict)
    for r in read("sector_daily.csv"):
        day = r["trade_date"]
        if day in good and r["cap_weighted_pct"]:
            groups[day][r["sector"]] = float(r["cap_weighted_pct"])
            equal_groups[day][r["sector"]] = float(r["cap_sample_equal_pct"])
            counts[day][r["sector"]] = int(r["cap_members"])
    sectors = sorted({s for values in groups.values() for s in values})
    if len(sectors) < 2:  # 고정 12업종 외에 전 업종 기준(code/final/all_sectors.py) 입력도 받는다
        raise ValueError("Need at least two comparison sectors")
    days = sorted(day for day,values in groups.items() if len(values)==len(sectors))
    levels = [1.0]*len(sectors)
    equal_levels = [1.0]*len(sectors)
    monthly_levels = [1.0]*len(sectors)
    points = []
    equal_points = []
    monthly_spread = []
    for i, day in enumerate(days):
        levels = [level*(1+groups[day][sector]/100) for level,sector in zip(levels,sectors)]
        equal_levels = [level*(1+equal_groups[day][sector]/100)
                        for level,sector in zip(equal_levels,sectors)]
        monthly_levels = [level*(1+groups[day][sector]/100)
                          for level,sector in zip(monthly_levels,sectors)]
        pct = [round((v-1)*100,3) for v in levels]
        if i+1 == len(days) or day[:7] != days[i+1][:7]:
            points.append([day,pct,round(pvariance(pct),2)])
            equal_pct = [round((v-1)*100,3) for v in equal_levels]
            equal_points.append([day,equal_pct,round(pvariance(equal_pct),2)])
            monthly_spread.append([day, sqrt(pvariance([(v-1)*100 for v in monthly_levels]))])
            monthly_levels = [1.0]*len(sectors)

    def matrix(subset):
        series = [[groups[day][s] for day in subset] for s in sectors]
        return [[round(correlation(a,b),4) for b in series] for a in series]

    def average(mat):
        return mean(mat[i][j] for i,j in combinations(range(len(sectors)),2))

    threshold = sorted(abs(good[d]) for d in days)[int(.9*len(days))]
    volatile = [d for d in days if abs(good[d]) >= threshold]
    normal = [d for d in days if abs(good[d]) < threshold]
    all_matrix, fast_matrix, normal_matrix = (matrix(d) for d in (days,volatile,normal))
    wider_threshold = sorted(abs(good[d]) for d in days)[int(.8*len(days))]
    wider_fast = [d for d in days if abs(good[d]) >= wider_threshold]
    wider_normal = [d for d in days if abs(good[d]) < wider_threshold]
    roll = [[days[i-1],average(matrix(days[i-60:i]))] for i in [*range(60,len(days),10),len(days)]]
    sizes = {s: [counts[days[0]][s], median(counts[d][s] for d in days), counts[days[-1]][s]]
             for s in sectors}
    return dict(sectors=sectors, dates=[days[0],days[-1]], days=len(days), returns=points, sizes=sizes,
                correlations=[all_matrix,fast_matrix,normal_matrix], rho=[average(m) for m in (all_matrix,fast_matrix,normal_matrix)],
                groups=[len(days),len(volatile),len(normal)], threshold=threshold, roll=roll,
                equal_returns=equal_points, monthly_spread=monthly_spread,
                wider=dict(threshold=wider_threshold, n=len(wider_fast),
                           fast=average(matrix(wider_fast)), normal=average(matrix(wider_normal))))
