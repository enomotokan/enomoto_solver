"""クリーク行の拡張の全体の上限 `ENOMOTO_MIP_CLQEXT_CAP` (既定) の比べと 1T の決定性: python analysis/rootlp_iter_20261211/cmpc.py <t1|t4> [並べる数]
cmpk.py の写し。P58 と lcgproof の 19 問の和 × {def (上限あり), def2 (同じ設定の 2 回目、1T の決定性の確かめ), nocap (`CLQEXT_CAP=0`)}
× 種 1 × 60 秒 (4T は def と nocap だけ)。`ENOMOTO_MIP_LOG=1` (行を出すだけ) をつけ、クリーク行の拡張の行 (拡張した行・足した非零・上限で止めたか) を拾う。
結果は res_cmpc.jsonl。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 60
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
CFG = {"def": {}, "def2": {}, "nocap": {"ENOMOTO_MIP_CLQEXT_CAP": "0"}}
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
th = job[1:]
OUT = D / "res_cmpc.jsonl"
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **CFG[c])
    t0 = time.time()
    clq = []
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        for l in pr.stderr.splitlines():
            if l.startswith("MIP: clique extension: ") and "rows extended" in l:
                w = l.split()
                clq.append([int(w[3]), int(w[6]), "CLQEXT_CAP" in l, float(l.rsplit(", ", 1)[-1].split("s)")[0])])
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "clq": clq, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, res.get("status"), res.get("time"), clq, flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c) for p in PROBS for c in CFG if not (th != "1" and c == "def2") and (p, c, th) not in done]))
