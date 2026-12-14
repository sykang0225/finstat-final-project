"""2차 발표 슬라이드 만들기: 분석 결과(JSON)를 슬라이드 템플릿에 넣어 HTML 한 장으로 저장한다.

python code/bank/build_slides.py --analysis data/bank/bank_analysis.json --template code/bank/slides_template.html --out slides/기말발표_2차.html
"""
import argparse, json
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--analysis", type=Path, required=True)
p.add_argument("--template", type=Path, required=True)
p.add_argument("--out", type=Path, required=True)
a = p.parse_args()
data = json.loads(a.analysis.read_text(encoding="utf-8"))
html = a.template.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
a.out.parent.mkdir(parents=True, exist_ok=True)
a.out.write_text(html, encoding="utf-8")
print("저장:", a.out, f"{a.out.stat().st_size/1024:.0f}KB")
