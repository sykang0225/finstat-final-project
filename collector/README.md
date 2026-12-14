# Npay 은행 업종 일일 수집기

2026-10-14부터 2026-12-14까지 GitHub Actions로 매일 한국시간 20:13에 Npay 증권의 코스피 은행 업종 11개 종목 자료를 수집했다. 이 자료가 2차 분석에서 교수 아카이브(2026-09-02까지) 뒤를 잇는다. 수집은 기말 분석이 끝나 2026-12-14에 멈췄다.

원래는 비공개 저장소(`bank-stock-daily-mail`)에서 돌렸고, 이 폴더는 그 코드를 옮긴 것이다. 실행 기록(61회 실행, 거래일 39일), 날짜별 원본 JSON은 비공개 저장소에 남아 있다. 분석에 쓴 열만 `data/processed/npay/`에 모았다.

## 구성

| 파일 | 하는 일 |
|---|---|
| `bank_crawler.ipynb` | 수집 본체. 업종 구성 종목을 매번 새로 찾고, 시세·일별 주가·투자자 동향·실적 표·컨센서스·리포트 목록 등 11개 표를 CSV로 저장. 표준 라이브러리만 사용 |
| `run_cloud.sh` | 노트북의 코드 셀을 순서대로 실행(수집 모드와 메일 모드 분리) |
| `archive_daily.py` | 실행 결과를 `data/bank/<거래일>/<run_id>/`로 보관. 같은 날 다시 수집해도 덮어쓰지 않음 |
| `build_report.py`, `update_readme.py` | 실행마다 Markdown·PNG 요약과 수집 현황(빈 날짜, 누락 시세) 갱신 |
| `dashboard_data.py`, `index.qmd`, `_quarto.yml` | Quarto·Plotly 대시보드. 마지막 화면은 [`dashboard/`](../dashboard/)에 보관 |
| `send_archive_email.py` | 실행 결과 ZIP을 Gmail로 발송(주소와 앱 비밀번호는 저장소 비밀값으로만 받음) |
| `tests/` | 보관 구조, 대시보드 입력, 메일 발송 단위 테스트 |
| `workflows/` | 실제로 쓰던 GitHub Actions 설정(수집 → 보고서·메일). 이 저장소에서는 실행되지 않도록 `.github` 밖에 둠 |
| `CHANGELOG.md` | 설계를 바꾼 날짜와 이유 |

설계 과정은 [`docs/collector_design.md`](../docs/collector_design.md)에 있다.

## 운영하며 정한 규칙

- 수집 시각(`observed_at`)과 거래일(`trade_date`)을 따로 기록한다. 예약 실행이 밀려도 거래일로 찾을 수 있다.
- 결측을 0으로 바꾸지 않는다. 오류와 경고는 실행마다 `report.json`에 남긴다.
- 휴장일 재수집은 원본으로 남기되, 시계열에는 같은 거래일의 마지막 실행 한 건만 쓴다.
- 실패하면 GitHub Issue로 알린다. 메일 실패가 수집·보고서를 막지 않도록 작업을 나눴다.

## 다시 돌리려면

```bash
pip install -r collector/requirements.txt
cd collector && BANK_CRAWLER_RUN_MODE=collect bash run_cloud.sh && python archive_daily.py
python -m unittest discover -s tests -v
```

Npay 응답 형식이 바뀌면 노트북의 파싱 부분을 고쳐야 한다. 수집 결과는 투자 판단용 실시간 시세가 아니다.
