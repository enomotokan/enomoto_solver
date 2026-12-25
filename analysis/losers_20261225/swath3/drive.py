"""losers/swath3 の台本: python drive.py [腕,...] [スレッド (t1)] [新しい組を始めない分 (既定 50)]
腕 (cfg.ARMS の名前) を、種 1〜4 で順に回す。結果は res.jsonl。作業木 /home/user/es_tip にこのフォルダーを写し、その中から PYTHONPATH をその python/ にして回す。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
ARMS = sys.argv[1].split(",")
TH = sys.argv[2] if len(sys.argv) > 2 else "t1"
LIM = float(sys.argv[3]) if len(sys.argv) > 3 else 50
OUT = D / "res.jsonl"
def done():
    s = set()
    for l in OUT.read_text().splitlines() if OUT.exists() else []:
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"): s.add((r["seed"], r["cfg"]))
    return s
t0, n = time.time(), 0
for a in ARMS:
    for seed in (1, 2, 3, 4):
        cfg = f"{a}_{TH}"
        if (seed, cfg) in done(): continue
        if time.time() - t0 > LIM * 60: break
        T = Path("/tmp") / f"shard_sw3_{os.getpid()}.json"; T.write_text(json.dumps({"shards": [[["swath3", cfg, seed, 600]]]}))
        r = subprocess.run([sys.executable, str(D / "run.py"), "0", str(T), str(OUT)], capture_output=True, text=True); T.unlink()
        print("\n".join(l for l in r.stdout.splitlines() if l.startswith("swath3 ") or "NG" in l), flush=True)
        if r.returncode: print("止まった", r.returncode, r.stdout[-1500:], r.stderr[-1500:]); sys.exit(1)
        n += 1
print("区切り", n, "本", round((time.time() - t0) / 60), "分")
