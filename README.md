# 한국 주식시장 2년 반과 은행 업종

금융통계(2026-2) 기말 프로젝트 · 전북대학교 통계학과 강승윤

교수 아카이브의 네이버 금융 종목 페이지 원본 HTML 2,403,074개를 직접 읽어 2024-04 ~ 2026-09 코스피·코스닥 전 종목을 분석했다(1차). 이어서 직접 만든 Npay 증권 일일 수집기의 자료를 붙여 은행 업종 11개 종목의 실적 표와 주가를 분석했다(2차).

- **최종 보고서: [report/report.md](report/report.md)**
- 발표 슬라이드: [1차 (전체 시장)](https://sykang0225.github.io/finstat-final-project/slides/%EA%B8%B0%EB%A7%90%EB%B0%9C%ED%91%9C_1%EC%B0%A8.html) · [2차 (은행)](https://sykang0225.github.io/finstat-final-project/slides/%EA%B8%B0%EB%A7%90%EB%B0%9C%ED%91%9C_2%EC%B0%A8.html) (→ 키로 넘김, 2차는 버튼으로 정의를 바꿔 볼 수 있음)
- 은행 업종 일일 수집기: [collector/](collector/) · 마지막 대시보드 화면: [dashboard](https://sykang0225.github.io/finstat-final-project/dashboard/)
- AI 사용 기록: [docs/ai_log.md](docs/ai_log.md) · 주간 면담 제출물(1~3주차): [docs/weekly/](docs/weekly/)

## 아홉 질문의 결론

| 질문 | 한 문장 결론 |
|---|---|
| 공통 1. 시가총액 순위 | 상위 30 중 20개가 남았고 이는 무작위 기준선(평균 20.2개)과 같으며, 새로 들어온 10개 중 8개가 IT·산업재였다. |
| 공통 2. 업종 간 차이 | 업종 누적 수익률의 표준편차가 12.7%p에서 39.0%p로 벌어졌고, IT·산업재·에너지 세 업종이 그 대부분을 만들었다. |
| 공통 3. 업종의 동조 | 평균 상관은 급변일 0.82, 보통일 0.36이지만, 변동성을 보정(Forbes·Rigobon)하면 급변일 0.29로 보통일보다 높지 않다. |
| 공통 4. 거래량과 가격 | 거래량 급증은 상승 뒤에 나왔고(급증 전 5일 +1.8%), 이후 20거래일 수익률(−0.84%)은 모든 종목-일 기준선(−0.15%)보다 낮았다. |
| 재무 1. 이익률과 수익률 | 은행의 영업이익률과 주가 수익률은 관계가 없었고(ρ=0.19), 수익률 순서는 ROE와 더 가까웠다(ρ=0.65). |
| 재무 2. 발표 뒤 반응 | 좋은 실적은 이틀 안에(0~1일 +1.69%p) 반응이 끝났고, 나쁜 실적은 2~10일에 −4.66%p 더 떨어졌다. |
| 재무 3. 추정치 오차 | 추정치는 BNK(15.1%)·우리(14.2%)·iM(10.0%)에서 가장 많이 빗나갔고, 방향은 쏠리지 않았다(62건 중 33건 상회). |
| 재무 4. 부채비율과 변동성 | 부채비율이 높은 은행이 오히려 덜 흔들렸다(ρ=−0.72). 은행 부채는 대부분 예금이라 부채비율이 높은 쪽이 큰 은행이다. |
| 재무 5. 저PBR | 10곳 중 9곳이 PBR 1 미만에서 출발해 주가는 두 배 넘게 올랐지만(+143.5%), PBR 1을 넘은 곳은 KB 하나였고, PBR은 ROE 순서로 올라갔다(ρ=0.78). |

## 실행 방법

Python 3.10 이상. 분석(06·07·08)은 표준 라이브러리만 쓰고, 그림(09)만 matplotlib이 필요하다.

```bash
git clone https://github.com/sykang0225/finstat-final-project.git
cd finstat-final-project
pip install -r requirements.txt

python code/06_market_analysis.py --daily data/processed/daily_stocks --sessions data/processed/sessions.csv \
  --kospi data/processed/kospi_reference.csv --start 2024-04-15 --end 2026-09-02 \
  --out data/processed/market_analysis.json          # 1차 공통 질문 1~4 (약 1분)
python code/07_bank_analysis.py                       # 2차 은행 재무 질문 1~5 → data/processed/bank_analysis.json
python code/08_robustness.py                          # 기준선·민감도 → data/processed/robustness.json, tables/*.csv
python code/09_make_figures.py                        # 보고서 그림 → figures/
```

`data/processed/`부터는 이 저장소만으로 다시 계산된다. 무작위 기준선은 시드를 고정해 실행할 때마다 같은 숫자가 나온다.

원본 HTML(학교 서버 `/mnt/data/stock`, 수백 GB)은 용량과 재배포 문제로 올리지 않았다. 원본에서 `data/processed/`까지는 학교 서버에서 `code/server/`를 순서대로 돌려 만들었다.

```bash
python code/server/01_archive_extract.py --source /mnt/data/stock --full --out $RUN/full
python code/server/02_deduplicate.py --source $RUN/full/observations.csv.gz --out $RUN/dedup
python code/server/03_extract_fields.py --panel $RUN/dedup/panel.csv.gz --source /mnt/data/stock --out $RUN/enriched
#   → $RUN/enriched/daily/*.csv.gz (= data/processed/daily_stocks), financials.sqlite
python code/server/04_screen_sessions.py --panel $RUN/dedup/panel.csv.gz --benchmark data/processed/kospi_reference.csv \
  --out $RUN/sessions                                # → sessions.csv (날짜 품질표)
python code/server/05_extract_bank_financials.py --sqlite $RUN/enriched/financials.sqlite \
  --out data/processed/archive/bank_financials_daily.csv.gz
```

발표 슬라이드는 `code/slides/`에서 만든다(`build_slides_1.py`, `build_slides_2.py`). 저장소의 슬라이드에는 발표 대본이 빠져 있다.

## 그림·코드·자료 대응표

| 그림 | 질문 | 만드는 코드 | 사용한 자료 |
|---|---|---|---|
| [fig01](figures/fig01_sector_share.png) | 공통 1 | 06 → 09 | `daily_stocks/`, `market_analysis.json` (`q1.sectors`) |
| [fig02](figures/fig02_top30_retention.png) | 공통 1 | 08 → 09 | `daily_stocks/2024-04-15·2026-09-02`, `robustness.json` (`c1`) |
| [fig03](figures/fig03_sector_cumret.png) | 공통 2 | 06 → 09 | `wics_sector_daily.zip`, `market_analysis.json` (`q23.returns`, `equal_returns`) |
| [fig04](figures/fig04_sector_spread.png) | 공통 2 | 06 → 09 | `market_analysis.json` (`q23.spread`) |
| [fig05](figures/fig05_rolling_corr.png) | 공통 3 | 08 → 09 | `wics_sector_daily.zip`, `robustness.json` (`c3.roll`, `c3.mkt`) |
| [fig06](figures/fig06_corr_adjust.png) | 공통 3 | 08 → 09 | `robustness.json` (`c3`) |
| [fig07](figures/fig07_volume_surge.png) | 공통 4 | 08 → 09 | `daily_stocks/`, `kospi_reference.csv`, `robustness.json` (`c4`) |
| [fig08](figures/fig08_bank_vs_kospi.png) | 은행 위치 | 07 → 09 | `daily_stocks/`, `npay/`, `bank_analysis.json` (`position`) |
| [fig09](figures/fig09_margin_roe.png) | 재무 1 | 07 → 09 | `archive/bank_financials_daily.csv.gz`, `bank_analysis.json` (`q1`) |
| [fig10](figures/fig10_car_paths.png) | 재무 2 | 07 → 09 | `bank_analysis.json` (`q2.proxy`) |
| [fig11](figures/fig11_table_lag.png) | 재무 2 | 07 → 09 | `bank_analysis.json` (`q2.lag_hist`) |
| [fig12](figures/fig12_estimate_errors.png) | 재무 3 | 07 → 09 | `bank_analysis.json` (`q3.stocks`) |
| [fig13](figures/fig13_debt_vol.png) | 재무 4 | 07 → 09 | `bank_analysis.json` (`q4.rows`) |
| [fig14](figures/fig14_pbr.png) | 재무 5 | 07 → 09 | `bank_analysis.json` (`q5.rows`) |

## 저장소 구조

```
README.md                 이 파일
report/report.md          최종 보고서
code/
  server/01~05_*.py       학교 서버에서 원본 HTML을 읽는 단계
  06_market_analysis.py   1차 공통 질문 1~4
  07_bank_analysis.py     2차 은행 재무 질문 1~5
  08_robustness.py        기준선과 민감도
  09_make_figures.py      보고서 그림
  lib/                    업종 매핑(wics.py), 은행 목록, 업종 요약 함수
  slides/                 발표 슬라이드 생성 코드와 템플릿
data/processed/           분석에 쓴 자료와 결과(JSON)
data/server_logs/         서버 추출 로그와 날짜별 확보 현황
figures/                  보고서 그림(PNG)
slides/                   발표 슬라이드(HTML, 대본 제외)
collector/                Npay 은행 업종 일일 수집기(GitHub Actions, 2026-10-14~12-14 운영)
dashboard/                수집기 대시보드의 마지막 화면
docs/                     AI 사용 기록, 수집기 설계 기록, 주간 면담 제출물(docs/weekly)
```
