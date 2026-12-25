"""前処理の後の問題の書き出し (dwscan_20261211/dump.py の one を今の版で): PYTHONPATH=<版>/python python3 dump.py 問題 ..."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dwscan_20261211"))
import dump as D
for p in sys.argv[1:]:
    if not (D.OUT / f"{p}.mps.gz").exists():
        r = D.one(p); print(json.dumps(r)[:300], flush=True)
        open(Path(__file__).resolve().parent / "dump.jsonl", "a").write(json.dumps(r) + "\n")
