"""LCGLUB と LCGF の比べ (HEAD5 の依頼 2026-12-12): python analysis/sat40lcg_20261212/cmp.py <t1|t4> [並べる数]
P58 (analysis/lcggain_20261208/p58.json) と lcgproof の 19 問 (picked.json) の和 × {def, nolub, lcgf} × 種 1 × 60 秒。結果は res_cmp.jsonl。def = 既定 (LCGLUB 入)、nolub = ENOMOTO_MIP_LCGLUB=0、lcgf = ENOMOTO_MIP_LCGF=1。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 60
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
CFG = {"def": {}, "nolub": {"ENOMOTO_MIP_LCGLUB": "0"}, "lcgf": {"ENOMOTO_MIP_LCGF": "1"}}
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
if len(sys.argv) > 3:  # 回す腕を絞る (例: def,nolub)
    CFG = {c: CFG[c] for c in sys.argv[3].split(",")}
th = job[1:]
OUT = D / os.environ.get("OUT", "res_cmp.jsonl")  # 別のビルドで回すときは別の名前に
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", **CFG[c])
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, res.get("status"), res.get("time"), flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c) for p in PROBS for c in CFG if (p, c, th) not in done]))
