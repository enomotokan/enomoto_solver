"""秒 ÷ 手間 の順位 (1T・種 1、診断 ENOMOTO_DEBUG_TICKSUM と perf の標本 199 Hz)。python3 rank.py 秒 並列 出力.jsonl [問題,...]
順位を見るだけなので並べて回す (秒の比べには使わない)。続きから回る。1 スレッドなので、最後の TICKSUM の total が全体の手間。
比は (プロセスの CPU 秒) ÷ (手間の秒)。関数ごとの CPU 秒の上位 25 も残す (perf.data は捨てる)。版は /home/user/es_fp。"""
import json, os, re, resource, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_fp"); sys.path.insert(0, str(M / "scripts"))
import run_miplib_benchmark as rb
tl, par, out = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
probs = sys.argv[4].split(",") if len(sys.argv) > 4 else json.load(open(D / "unsolved.json"))
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_DEBUG_TICKSUM="1", PYTHONPATH=str(W / "python"))
import glob
PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
def one(p):
    try: mps = rb.fetch(p, M / ".miplib_cache")
    except Exception as e: print(p, "ERR", e, flush=True); return
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPD", "/tmp")) as td:
        t0 = time.time()
        pr = subprocess.run([PERF, "record", "-q", "-e", "cpu-clock", "-F", "199", "-o", f"{td}/p", "--", sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
        wall = time.time() - t0
        rep = subprocess.run([PERF, "report", "-i", f"{td}/p", "--stdio", "--no-children", "-n", "--sort", "sym"], capture_output=True, text=True).stdout
    fn = [(int(m[2]) / 199, m[3]) for l in rep.splitlines() if (m := re.match(r"\s+([\d.]+)%\s+(\d+)\s+\[[.k]\]\s+(.+?)\s*$", l))]
    tk = [l for l in pr.stderr.splitlines() if l.startswith("TICKSUM")]
    res = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-300:]})
    tot = float(re.search(r"total=(\S+)", tk[-1])[1]) * 1e-9 if tk else None; cpu = sum(s for s, _ in fn)
    r = {"problem": p, "tl": float(tl), "ratio": tot and round(cpu / tot, 3), "cpu": round(cpu, 1), "tick": tot, "wall": round(wall, 1), "status": res.get("status"), "nodes": res.get("nodes"), "time": res.get("time"), "ticksum": tk[-1:] , "fn": [[round(s, 2), n[:160]] for s, n in fn[:25]]}
    with open(out, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r["status"], r["cpu"], tot and round(tot, 1), r["ratio"], fn[:1], flush=True)
with ThreadPoolExecutor(par) as e: list(e.map(one, probs))
