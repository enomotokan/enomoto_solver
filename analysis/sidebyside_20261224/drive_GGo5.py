"""sidebyside の 6 台目 (GGo5): 無作為の順の 240 番目から下へ (drive_FKBv.py を写して、向きと止め方を変えた)、1 問ずつ run.py を呼ぶ: python drive_GGo5.py [何問で止めるか (既定 5)] [新しい問題を始めない分 (既定 60)]
版 (cfg.BUILD) の作業木にこのフォルダーを写して、その作業木の中から、PYTHONPATH をその python/ にして回す。結果は res_GGo5.jsonl。
上から回す FKBv (181 番目から上へ) と出会ったら止まる: 問題を始める前に枝の res_FKBv.jsonl を取ってきて、FKBv の済んだ一番大きな番号 + 1 (いま回している分) 以下なら止まる。"""
import collections, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
MAIN = "/home/user/enomoto_solver"; BR = "ccr-1beed81b-ex0uhq"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
LIM = float(sys.argv[2]) if len(sys.argv) > 2 else 60
S = json.loads((D / "shards.json").read_text()); OUT = D / "res_GGo5.jsonl"; IX = {p: i for i, p in enumerate(S["order"])}
def full(p):
    g = collections.defaultdict(set)
    for l in OUT.read_text().splitlines() if OUT.exists() else []:
        r = json.loads(l)
        if r["problem"] == p and r["result"].get("status") not in ("crash", "fetch_error"): g[r.get("boot")].add(r["cfg"])
    return any(len(c) == 4 for c in g.values())
def fkbv_top():
    subprocess.run(["git", "-C", MAIN, "fetch", "-q", "origin", BR], capture_output=True)
    t = subprocess.run(["git", "-C", MAIN, "show", f"FETCH_HEAD:analysis/sidebyside_20261224/res_FKBv.jsonl"], capture_output=True, text=True).stdout
    loc = Path(MAIN, "analysis/sidebyside_20261224/res_FKBv.jsonl"); t += loc.read_text() if loc.exists() else ""
    return max([IX.get(json.loads(l)["problem"], 0) for l in t.splitlines() if l.strip()] or [180])
t0, n = time.time(), 0
for i in range(239, 179, -1):
    p = S["order"][i]
    if full(p): continue
    if n >= N or time.time() - t0 > LIM * 60: break
    top = fkbv_top()
    if i <= top + 1: print("出会った", i + 1, "番目 (FKBv は", top + 1, "番目まで済み)", flush=True); sys.exit(3)
    T = Path("/tmp") / f"shard_GGo5_{os.getpid()}.json"; T.write_text(json.dumps({"shards": [[r for r in S["shards"][0] if r[0] == p]]}))
    r = subprocess.run([sys.executable, str(D / "run.py"), "0", str(T), str(OUT)], capture_output=True, text=True); T.unlink()
    print(i + 1, "番目", "\n".join(l for l in r.stdout.splitlines() if l.startswith(p + " ") or "NG" in l), flush=True)
    if r.returncode: print("止まった", r.returncode, r.stderr[-1500:]); sys.exit(1)
    if not full(p): print(p, "は 4 本そろっていない (crash・取得失敗)", flush=True)
    n += 1
print("区切り", n, "問", round((time.time() - t0) / 60), "分")
