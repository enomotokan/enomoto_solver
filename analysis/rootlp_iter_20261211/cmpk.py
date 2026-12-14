"""試作 `ENOMOTO_MIP_G5SEQ_KEEP` の比べ (HEAD5 の依頼の 1): python analysis/rootlp_iter_20261211/cmpk.py <t1|t4> [並べる数]
analysis/worse_primal_20261211/cmpp.py の写し。P58 (analysis/lcggain_20261208/p58.json) と lcgproof の 19 問 (picked.json) の和 × {def, keep}
× 種 1 × 60 秒。両方に `ENOMOTO_DEBUG_RACE=1` (行を出すだけ) をつけ、G5SEQ の上限に着いた数 (`cap`) と、そのうち内点法 + クロスオーバーが
頂点を返さなかった数 (`ipmfail`) を数える。結果は res_cmpk.jsonl。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 60
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
CFG = {"def": {}, "keep": {"ENOMOTO_MIP_G5SEQ_KEEP": "1"}}
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
th = job[1:]
OUT = D / "res_cmpk.jsonl"
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_RACE="1", **CFG[c])
    t0 = time.time()
    cap = ipmfail = 0
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        for l in pr.stderr.splitlines():
            if l.startswith("MIP G5SEQ: simplex hit the cap"):
                cap += 1
                ipmfail += "ipm_crossover failed" in l
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "cap": cap, "ipmfail": ipmfail, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, res.get("status"), res.get("time"), cap, ipmfail, flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c) for p in PROBS for c in CFG if (p, c, th) not in done]))
