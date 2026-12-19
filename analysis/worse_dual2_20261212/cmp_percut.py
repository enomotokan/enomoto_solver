"""CUTSTOP_PERCUT の比べ (利用者の案、HEAD5 の依頼 2026-12-13): SEEDS="1 2" python analysis/worse_dual2_20261212/cmp_percut.py <t1|t4> [並べる数] [腕]
P58 と lcgproof の 19 問の和 × {def, percut (CUTSTOP_PERCUT=1 + 平行度の上限 0.5、利用者の追加の案), cutpar (参考、CUTPAR_ADAPT=1)} × 種 (SEEDS、既定 1) × 60 秒。結果は res_percut.jsonl (木に入る時刻 tree_start・根の下界 root_bound も)。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 60
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
CFG = {"def": {}, "percut": {"ENOMOTO_MIP_CUTSTOP_PERCUT": "1", "ENOMOTO_T_CUTSEL_HIGHS_MAXPAR": "0.5"}, "cutpar": {"ENOMOTO_MIP_CUTPAR_ADAPT": "1"}}
SEEDS = os.environ.get("SEEDS", "1").split()
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
if len(sys.argv) > 3:  # 回す腕を絞る (例: def,nolub)
    CFG = {c: CFG[c] for c in sys.argv[3].split(",")}
th = job[1:]
OUT = D / os.environ.get("OUT", "res_percut.jsonl")  # 別のビルドで回すときは別の名前に
done = {(r["problem"], r["cfg"], r["threads"], r.get("seed", "1")) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c, sd = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=sd, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **CFG[c])
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        import re
        m = re.search(r"^TRSTAT: tree start outer ([0-9.]+)", pr.stderr, re.M)
        res["tree_start"] = float(m.group(1)) if m else None
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "seed": sd, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "tree_start", "root_bound")}, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, sd, res.get("status"), res.get("time"), flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c, sd) for sd in SEEDS for p in PROBS for c in CFG if (p, c, th, sd) not in done]))
