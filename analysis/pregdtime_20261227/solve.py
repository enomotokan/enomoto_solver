"""時間の比べ: python3 solve.py <版> <列の数> <並び,...> [スレッド] [秒]。同じ (問題, 並び) の腕は 1 本の列で続けて直列に (先後は並びごとに回す)。
前処理の結果 (大きさ・手間・P の数) が前の腕と全く同じ腕は回さない (pre4.jsonl)。結果は res.jsonl (run.py)"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ARM = json.load(open(D / os.environ.get("ARMS", "arms.json"))); PS = json.load(open(D / os.environ.get("PS", "p19.json")))
V, W, Q = sys.argv[1:4]; TH = sys.argv[4] if len(sys.argv) > 4 else "1"; TL = sys.argv[5] if len(sys.argv) > 5 else "300"
pre = {(r["p"], r["a"]): r for r in map(json.loads, open(D / "pre4.jsonl"))}
def job(x):
    i, p = x; seen = {}; go = []
    for a in ARM:
        r = pre[p, a]; k = json.dumps([r["pre"] and r["pre"][1:], r["P"]])
        if k not in seen: seen[k] = a; go.append(a)
    s = i % len(go)
    for a in go[s:] + go[:s]:
        print(subprocess.run([sys.executable, str(D / "run.py"), V, p, TH, "1", TL, "ours", a] + [f"{k}={v}" for k, v in ARM[a].items()], capture_output=True, text=True).stdout, end="", flush=True)
with ThreadPoolExecutor(int(W)) as E: list(E.map(job, enumerate(p + ("" if q == "x1" else "__" + q) for p in PS for q in Q.split(","))))
