"""all の既定化の前の確かめ (親の依頼 1、2026-12-04): python analysis/candp2_20261203/loo.py <名前> <問題> <スレッド> <種,...> <回数> <設定,...>
- 設定: def・all・all-<部品> (all から 1 部品を外す)・<部品> (def に 1 つ足す、cfg.CANDS の名前)。
- (設定, 種) ごとに <回数> 回解き、loo_<名前>.jsonl に 1 行ずつ足す (時間・ノード・状態)。
  同じ (設定, 種, 回) の行があれば飛ばす。設定の順は回ごとに回す (時間の揺れが設定に偏らないように)。
- 解き方は run.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_T_MIP_SEED、上限 60 秒)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from cfg import CANDS, ALL  # noqa: E402
name, prob, th = sys.argv[1], sys.argv[2], sys.argv[3]
seeds = [int(s) for s in sys.argv[4].split(",")]
reps = int(sys.argv[5])
cfgs = sys.argv[6].split(",")
OUT = D / f"loo_{name}.jsonl"


def env_of(c):
    if c == "def": return {}
    if c == "all": return dict(ALL)
    if c.startswith("all-"):
        part = CANDS[c[4:]]
        return {k: v for k, v in ALL.items() if k not in part}
    return dict(CANDS[c])


done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["cfg"], r["seed"], r["rep"]))
mps = rb.fetch(prob, WT / ".miplib_cache")
for rep in range(reps):
    for seed in seeds:
        order = cfgs[rep % len(cfgs):] + cfgs[:rep % len(cfgs)]
        for c in order:
            if (c, seed, rep) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(env_of(c)); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", th],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=400)
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": prob, "th": th, "cfg": c, "seed": seed, "rep": rep, "status": res.get("status"), "time": res.get("time"),
                                    "nodes": res.get("nodes"), "obj": res.get("objective"), "wall": round(time.time() - t0, 2)}) + "\n")
