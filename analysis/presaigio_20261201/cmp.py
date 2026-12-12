"""PRESAIGIO: FORCEQ_INT が働いた 9 問で、既定と試作を 4 スレッド・600 秒・種 1 で 1 回ずつ解き比べる。
出力: cmp.jsonl (問題・設定ごとに 1 行、済んだ組は飛ばす)。根の LP の大きさ・秒は `MIP: root LP size`・`MIP: root LP <値> (<反復> iters, <秒>s)` から。"""
import json, os, re, subprocess, sys, time, threading
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "cmp.jsonl"
TL = 600
PROBS = ["highschool1-aigio", "brazil3", "academictimetablesmall", "bab2", "bab6", "cryptanalysiskb128n5obj14", "cryptanalysiskb128n5obj16", "gfd-schedulen180f7d50m30k18", "lectsched-5-obj"]
CFG = {"def": {}, "fqi": {"ENOMOTO_MIP_FORCEQ_INT": "1"}}
done = {(json.loads(l)["problem"], json.loads(l)["cfg"]) for l in open(OUT)} if OUT.exists() else set()

def run(mps, extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="4", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", **extra)
    t0 = time.time(); r = {}
    pr = subprocess.Popen([sys.executable, "-u", str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "4"],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    killer = threading.Timer(TL + 120, pr.kill); killer.start()
    for line in pr.stdout:
        m = re.match(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", line)
        if m and "rows" not in r: r.update(rows=int(m.group(1)), cols=int(m.group(2)), nnz=int(m.group(3)))
        m = re.match(r"MIP: root LP (\S+) \((\d+) iters, ([\d.]+)s\)", line)
        if m and "rootlp" not in r: r.update(rootlp=float(m.group(1)), rootit=int(m.group(2)), rootsecs=float(m.group(3)), rootat=round(time.time() - t0, 1))
        if line.startswith("{"):
            try: r["final"] = json.loads(line)
            except ValueError: pass
    killer.cancel(); pr.wait()
    r["t"] = round(time.time() - t0, 2)
    return r

for p in PROBS:
    cached = True
    for c, extra in CFG.items():
        if (p, c) in done: continue
        cached = (WT / ".miplib_cache" / f"{p}.mps").exists()
        mps = rb.fetch(p, WT / ".miplib_cache")
        rec = {"problem": p, "cfg": c, **run(mps, extra)}
        with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
        f = rec.get("final") or {}
        print(p, c, rec.get("rows"), rec.get("cols"), rec.get("rootsecs"), f.get("status"), f.get("objective"), f.get("bound"), f.get("time"), flush=True)
    if not cached: Path(mps).unlink(missing_ok=True)
