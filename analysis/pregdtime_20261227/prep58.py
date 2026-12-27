"""P58 の前処理だけを既定と pge で比べる: python3 prep58.py <版> <並列>。大きさ・手間が違う問題だけ印字 (結果は pre58e.jsonl)"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
os.environ["ARMS"] = "arms3.json"; sys.path.insert(0, str(Path(__file__).resolve().parent)); import pre4
P = sorted({r["p"].split("__")[0] for r in map(json.loads, open(pre4.D / "pre.jsonl"))})
with ThreadPoolExecutor(int(sys.argv[2])) as E, open(pre4.D / "pre58e.jsonl", "w") as g:
    R = {}
    for r in E.map(pre4.run, [(p, a) for p in P for a in ("def", "pge")]): R[r["p"], r["a"]] = r; g.write(json.dumps(r) + "\n"); g.flush()
for p in P:
    a, b = R[p, "def"], R[p, "pge"]
    if not a["pre"] or not b["pre"] or a["pre"][1:] != b["pre"][1:]: print(p, a["pre"], b["pre"])
print("問題", len(P))
