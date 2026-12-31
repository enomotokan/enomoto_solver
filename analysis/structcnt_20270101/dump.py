"""前処理の後の問題を書き出す: python3 dump.py <置く所> [並列]。<置く所>/mps/*.mps.gz → <置く所>/pre/*.mps と pre.jsonl"""
import gzip, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
S = Path(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 4
W = Path(__file__).resolve().parents[2]; P = json.load(open(W / "analysis/structheur_20261218/probs.json"))["all"]
LIM = 240
HP = """import highspy,sys
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('time_limit',200.0); h.readModel(sys.argv[1]); h.presolve()
g=highspy.Highs(); g.setOptionValue('output_flag',False); g.passModel(h.getPresolvedLp()); g.writeModel(sys.argv[2])"""
def go(p):
    d = S / "pre" / f"{p}.mps"
    if d.exists(): return
    f = S / "w" / f"{p}.mps"; t = time.time()
    with gzip.open(S / "mps" / f"{p}.mps.gz", "rb") as a, open(f, "wb") as b: shutil.copyfileobj(a, b)
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; tmp = S / "w" / f"{p}.pre.mps"
    e.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(tmp), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", ENOMOTO_MIP_THREADS="1", PYTHONPATH=str(W / "python"), OPENBLAS_NUM_THREADS="1")
    r = dict(problem=p, src="ours", offset=None)
    try:
        q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "900", "--threads", "1"], cwd=W, env=e, capture_output=True, text=True, timeout=LIM)
        l = [x for x in q.stderr.splitlines() if "presolve finished in" in x]; r["log"] = l[-1][:160] if l else q.stderr[-160:] + q.stdout[-160:]
        m = re.search(r"offset ([-\d.e+]+)", r["log"]); r["offset"] = float(m.group(1)) if m else None
    except subprocess.TimeoutExpired: r["log"] = "timeout"
    if not (tmp.exists() and tmp.stat().st_size): 
        r["src"] = "highs"
        try: subprocess.run([sys.executable, "-I", "-c", HP, str(f), str(tmp)], timeout=LIM)
        except subprocess.TimeoutExpired: pass
    if tmp.exists() and tmp.stat().st_size: tmp.rename(d)
    else: r["src"] = "none"
    f.unlink(); r["sec"] = round(time.time() - t, 1)
    with open(S / "pre.jsonl", "a") as o: o.write(json.dumps(r, ensure_ascii=False) + "\n")
P.sort(key=lambda p: (S / "mps" / f"{p}.mps.gz").stat().st_size)
with ThreadPoolExecutor(N) as ex: list(ex.map(go, P))
