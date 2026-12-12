"""PRESAIGIO: 試作 ENOMOTO_MIP_FORCEQ_INT が効く問題を探す (P の 58 問 ∪ 240 問 = 256 問)。
1 スレッド・種 1・ENOMOTO_MIP_LOG=1 で、根の LP の大きさの行 (`MIP: root LP size`) が出るか 120 秒までの間に出た
`FORCEQ_INT added N` の N (前処理の各回) と、前処理の最初の回の `presolve: rows` の行を記録する。
出力: screen.jsonl (1 問 1 行、済んだ問題は飛ばす)。キャッシュになかった MPS は測った後に消す。"""
import json, os, re, subprocess, sys, time, threading
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
OUT = D / "screen.jsonl"
TL = 120
probs = list(dict.fromkeys(list(PROBS) + json.load(open(WT / "analysis/combo3_20261126/s2/problems.json"))["all"]))
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()

def run(mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_FORCEQ_INT="1")
    t0 = time.time(); r = {"fqi": [], "pre": []}
    pr = subprocess.Popen([sys.executable, "-u", str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    killer = threading.Timer(TL + 30, pr.kill); killer.start()
    for line in pr.stdout:
        m = re.search(r"FORCEQ_INT added (\d+)", line)
        if m: r["fqi"].append(int(m.group(1)))
        if line.startswith("MIP: presolve: rows"): r["pre"].append(line.strip()[len("MIP: presolve: "):][:160])
        m = re.match(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", line)
        if m:
            r.update(rows=int(m.group(1)), cols=int(m.group(2)), nnz=int(m.group(3))); break
        if line.startswith("{"):
            try: r["final"] = json.loads(line)
            except ValueError: pass
    killer.cancel(); pr.kill(); pr.wait()
    r["t"] = round(time.time() - t0, 2)
    return r

for p in probs:
    if p in done: continue
    cached = (WT / ".miplib_cache" / f"{p}.mps").exists()
    try: mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "error": str(e)[:200]}) + "\n")
        continue
    rec = {"problem": p, **run(mps)}
    with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
    if not cached: Path(mps).unlink(missing_ok=True)
    print(p, rec["fqi"], rec.get("rows"), rec.get("cols"), flush=True)
