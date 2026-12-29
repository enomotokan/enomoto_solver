"""4T・ipm_crossover 明示での試しの切・入: python3 t4.py <出力.jsonl> <python/ の写し> <作業の置き場> <走りの数> [問題…] (1 問ずつ、順を回して直列、上限 900 秒)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; W = Path(sys.argv[3]); W.mkdir(exist_ok=True)
import atexit
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat rootheavy t4\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = 'import sys, time, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=4, time_limit=900, lp_solver="ipm_crossover"); print("RES", s.status, repr(s.objective), round(time.time() - t, 2))'
P = sys.argv[5:] or "cryptanalysiskb128n5obj14 cryptanalysiskb128n5obj16 neos-4722843-widden chromaticindex1024-7 neos-631710 savsched1".split()
for i, p in enumerate(P):
    f = W / f"{p}.mps"; src = R / f".miplib_cache/{p}.mps"
    if src.exists(): subprocess.run([sys.executable, "-c", REL, str(src), str(f)], check=True)
    else: subprocess.run(f"bzcat {W.parent}/mittlp/{p}.mps.bz2 > {f}", shell=True, check=True)
    for k in range(int(sys.argv[4])):
        for a in (("0", "1") if (i + k) % 2 == 0 else ("1", "0")):
            e = {x: v for x, v in os.environ.items() if not x.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[2], ENOMOTO_XO_PUSH_TRIAL=a, ENOMOTO_DEBUG_CROSSOVER="1")
            q = subprocess.run([sys.executable, "-c", C, str(f)], env=e, capture_output=True, text=True, errors="replace")
            r = dict(p=p, k=k, trial=a, res=q.stdout[q.stdout.find("RES"):].strip(), L=[x[:260] for x in q.stderr.splitlines() if re.search(r"push trial|giving up|leftover|megiddo pivots", x)])
            open(sys.argv[1], "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, k, a, r["res"], [x[10:200] for x in r["L"] if "superbasics left" in x], flush=True)
    f.unlink()
