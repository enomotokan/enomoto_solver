"""PRESAIGIO: FORCEQ_INT が働く 8 問で、既定 (def) と試作 (fqi、ENOMOTO_MIP_FORCEQ_INT=1) を種 2・3・4 で解き比べる (4T・600 秒)。
使い方: python analysis/presaigio_20261201/seeds.py K   (K = 分担 0・1・2。同じ問題は同じ機械で)
出力: res_s<K>.jsonl (問題・設定・種ごとに 1 行、済んだ組は飛ばす)、logs/<問題>_<設定>_s<種>.log.gz (当方のログ)。
キャッシュになかった MPS は、その問題を回し終えた後に消す。"""
import gzip, json, os, re, subprocess, sys, time, threading
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
SHARDS = {0: ["academictimetablesmall", "brazil3", "lectsched-5-obj"],
          1: ["cryptanalysiskb128n5obj14", "cryptanalysiskb128n5obj16", "gfd-schedulen180f7d50m30k18"],
          2: ["bab2", "bab6"]}
K = int(sys.argv[1])
OUT = D / f"res_s{K}.jsonl"
TL = 600
SEEDS = [2, 3, 4]
CFG = {"def": {}, "fqi": {"ENOMOTO_MIP_FORCEQ_INT": "1"}}
done = {(r["problem"], r["cfg"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
(D / "logs").mkdir(exist_ok=True)

def run(mps, extra, seed, logname):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="4", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1", **extra)
    t0 = time.time(); r = {}
    pr = subprocess.Popen([sys.executable, "-u", str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "4"],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    killer = threading.Timer(TL + 120, pr.kill); killer.start()
    with gzip.open(D / "logs" / logname, "wt") as lg:
        for line in pr.stdout:
            lg.write(line)
            m = re.match(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", line)
            if m and "rows" not in r: r.update(rows=int(m.group(1)), cols=int(m.group(2)), nnz=int(m.group(3)))
            m = re.match(r"MIP: root LP (\S+) \((\d+) iters, ([\d.]+)s\)", line)
            if m and "rootlp" not in r: r.update(rootlp=float(m.group(1)), rootit=int(m.group(2)), rootsecs=float(m.group(3)))
            if line.startswith("{"):
                try: r["final"] = json.loads(line)
                except ValueError: pass
    killer.cancel(); pr.wait()
    r["t"] = round(time.time() - t0, 2)
    return r

for p in SHARDS[K]:
    cached = (WT / ".miplib_cache" / f"{p}.mps").exists()
    mps = None
    for seed in SEEDS:
        for c, extra in CFG.items():
            if (p, c, seed) in done: continue
            mps = mps or rb.fetch(p, WT / ".miplib_cache")
            rec = {"problem": p, "cfg": c, "seed": seed, **run(mps, extra, seed, f"{p}_{c}_s{seed}.log.gz")}
            with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
            fi = rec.get("final") or {}
            print(p, c, seed, rec.get("rootsecs"), fi.get("status"), fi.get("objective"), fi.get("bound"), round(fi.get("time") or 0, 1), flush=True)
    if mps and not cached: Path(mps).unlink(missing_ok=True)
