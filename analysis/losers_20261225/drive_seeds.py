"""losers の続き (HEAD5 12-25 19:55 の 3): 先端で旧版より遅く出た qap10・swath3 の 1T を、旧版 (prev) と先端 (def) の 1T、種 1〜4 で確かめる。
同じ台で、種ごとに 2 版を続けて回し、先に回す版を種の偶奇で入れ替える (奇数の種は旧版が先)。種 1 も、この台でもう一度測る。
python drive_seeds.py [新しい組を始めない分 (既定 50)]。結果は res_seeds.jsonl。版の作業木 /home/user/es_tip に写して回す (drive.py と同じ)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
LIM = float(sys.argv[1]) if len(sys.argv) > 1 else 50
OUT = D / "res_seeds.jsonl"
JOBS = [(p, s, ["prev_t1", "def_t1"] if s % 2 else ["def_t1", "prev_t1"]) for p in ("qap10", "swath3") for s in (1, 2, 3, 4)]
def done():
    s = set()
    for l in OUT.read_text().splitlines() if OUT.exists() else []:
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"): s.add((r["problem"], r["seed"], r["cfg"]))
    return s
t0, n = time.time(), 0
for p, seed, arms in JOBS:
    todo = [a for a in arms if (p, seed, a) not in done()]
    if not todo: continue
    if time.time() - t0 > LIM * 60: break
    T = Path("/tmp") / f"shard_seeds_{os.getpid()}.json"; T.write_text(json.dumps({"shards": [[[p, a, seed, 600] for a in todo]]}))
    r = subprocess.run([sys.executable, str(D / "run.py"), "0", str(T), str(OUT)], capture_output=True, text=True); T.unlink()
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith(p + " ") or "NG" in l), flush=True)
    if r.returncode: print("止まった", r.returncode, r.stdout[-1500:], r.stderr[-1500:]); sys.exit(1)
    n += 1
print("区切り", n, "組", round((time.time() - t0) / 60), "分", len(done()), "/", sum(len(a) for _, _, a in JOBS), "本")
