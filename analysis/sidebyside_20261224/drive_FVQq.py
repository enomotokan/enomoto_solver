"""sidebyside の 4 台目 (FVQq、HEAD5 12-25): 無作為の順の 61 番目から (drive_FKBv.py を写して始まりと結果の名前だけ変えた)、1 問ずつ run.py を呼ぶ: python drive_FVQq.py [何問で止めるか (既定 5)] [新しい問題を始めない分 (既定 60)]
版 (cfg.BUILD) の作業木にこのフォルダーを写して、その作業木の中から、PYTHONPATH をその python/ にして回す。結果は res_FVQq.jsonl。
1 問 4 本を 1 つの分担表にして run.py に渡すので、preflight は問題ごとに回り、同じ boot でそろえる扱いは run.py のとおり。
4 本そろった問題は飛ばす。区切りで止まるのは、計測の合間に push するため (計測中は push しない)。"""
import collections, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
LIM = float(sys.argv[2]) if len(sys.argv) > 2 else 60
S = json.loads((D / "shards.json").read_text()); OUT = D / "res_FVQq.jsonl"
def full(p):
    g = collections.defaultdict(set)
    for l in OUT.read_text().splitlines() if OUT.exists() else []:
        r = json.loads(l)
        if r["problem"] == p and r["result"].get("status") not in ("crash", "fetch_error"): g[r.get("boot")].add(r["cfg"])
    return any(len(c) == 4 for c in g.values())
t0, n = time.time(), 0
for p in S["order"][60:87]:  # 88 番目から上は SBQUOT (SBQUOT 12-25 12:14、残りは先に済んだ側が相談)
    if full(p): continue
    if n >= N or time.time() - t0 > LIM * 60: break
    T = Path("/tmp") / f"shard_FVQq_{os.getpid()}.json"; T.write_text(json.dumps({"shards": [[r for r in S["shards"][0] if r[0] == p]]}))
    r = subprocess.run([sys.executable, str(D / "run.py"), "0", str(T), str(OUT)], capture_output=True, text=True); T.unlink()
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith(p + " ") or "NG" in l), flush=True)
    if r.returncode: print("止まった", r.returncode, r.stderr[-1500:]); sys.exit(1)
    if not full(p): print(p, "は 4 本そろっていない (crash・取得失敗)", flush=True)
    n += 1
print("区切り", n, "問", round((time.time() - t0) / 60), "分")
