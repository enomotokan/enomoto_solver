"""内点法の収束の道筋 (反復ごとの、許容に対する残差の倍率) を集める: python3 reest_trace.py <出力.jsonl> <python/ の写し> <秒> <同時の数> 問題…
MIP の整数の指定を外した LP を ipm_crossover (1T) で解き、内点法が終わった行 (IPM end) で止める。反復の数だけを使い、秒は使わない (同時に走らせるので)"""
import json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; out, PY, TL, NJ = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = 'import sys, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); s = M.solve(threads=1, time_limit=float(sys.argv[2]), lp_solver="ipm_crossover", log=False); print("RES", s.status, file=sys.stderr, flush=True)'
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; E.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_DEBUG_IPM="1")
done = {json.loads(l)["p"] for l in open(out)} if Path(out).exists() else set()
def run(p):
    if p in done: return
    with tempfile.TemporaryDirectory() as d:
        f = d + "/a.mps"; subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), f], check=True, timeout=1200, stdout=subprocess.DEVNULL)
        q = subprocess.Popen([sys.executable, "-c", C, f, str(TL)], env=E, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace"); r = dict(p=p, rel=[], raw=[], end=None)
        for l in q.stderr:
            if m := re.search(r"it=\s*(\d+) pobj=(\S+) pres=(\S+) dres=(\S+) gap=(\S+) .* rel=(\S+)", l): r["rel"].append([int(m[1])] + [float(x) for x in m[6].split(",")]); r["raw"].append([float(m[i]) for i in (2, 3, 4, 5)])
            elif l.startswith("IPM end"): r["end"] = l.strip()[:200]; q.kill(); break
            elif l.startswith("RES"): r["end"] = l.strip()
        q.stderr.close(); q.wait()
    open(out, "a").write(json.dumps(r) + "\n"); print(p, len(r["rel"]), r["end"], flush=True)
with ThreadPoolExecutor(NJ) as ex: list(ex.map(run, sys.argv[5:]))
