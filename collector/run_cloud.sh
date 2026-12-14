#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
python_bin="${BANK_CRAWLER_PYTHON:-python3}"
mode="${BANK_CRAWLER_RUN_MODE:-all}"

"$python_bin" - "$PWD/bank_crawler.ipynb" "$mode" <<'PY'
import json
import os
import sys
from datetime import timedelta, timezone
from pathlib import Path

notebook_path = Path(sys.argv[1])
mode = sys.argv[2]
if mode not in {"all", "collect", "email"}:
    raise SystemExit(f"Unknown BANK_CRAWLER_RUN_MODE: {mode}")
notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
namespace = {"__name__": "__main__"}

if mode == "email":
    data_dir = Path(os.environ.get("BANK_CRAWLER_DATA_DIR", "data")).resolve()
    namespace.update({
        "DATA_DIR": data_dir,
        "KST": timezone(timedelta(hours=9)),
        "report": json.loads((data_dir / "latest_report.json").read_text(encoding="utf-8")),
    })

for number, cell in enumerate(notebook["cells"], start=1):
    if cell["cell_type"] != "code":
        continue
    is_email = "email" in cell.get("metadata", {}).get("tags", [])
    if mode == "collect" and is_email:
        continue
    if mode == "email" and not is_email:
        continue
    source = "".join(cell["source"])
    exec(compile(source, f"{notebook_path}:cell-{number}", "exec"), namespace)
PY
