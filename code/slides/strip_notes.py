"""발표 HTML에서 발표 대본(<aside class="notes">)과 대본 버튼을 빼고 저장한다. 깃헙에는 이 결과만 올린다.

python code/strip_notes.py 입력.html 출력.html
"""
import re, sys
src, dst = sys.argv[1], sys.argv[2]
h = open(src, encoding="utf-8").read()
n = len(re.findall(r'<aside class="notes">', h))
h = re.sub(r'\s*<aside class="notes">.*?</aside>', "", h, flags=re.S)
n += len(re.findall(r'<aside class="notes" id=', h))
h = re.sub(r'<aside class="notes" id="([^"]+)"></aside>', r'<aside class="notes" id="\1" hidden></aside>', h)
h = re.sub(r'(\$\("[\w-]+-notes"\)\.textContent=)`.*?`;', r'\1"";', h, flags=re.S)   # 1차: 스크립트가 채우는 대본 문장도 제거
HIDE = "#notes,#notes-btn{display:none!important}"
if HIDE not in h:   # 이미 처리한 파일에 두 번 넣지 않는다
    h = h.replace("</style>", HIDE + "</style>", 1)   # 넘기기 코드가 참조하므로 요소는 남기고 숨김
h = re.sub(r" · N: 발표 대본", "", h)
open(dst, "w", encoding="utf-8").write(h)
print(f"대본 {n}개 제거 -> {dst}")
