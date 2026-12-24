"""highspy のない台で tier.py を回すための、固定する列の一覧: python3 fixlist.py [問題...] → fixlist.json.gz {問題: {cols: [[名前, 値]], fixed, cost, at, classes}}
tier.py の MAKE と同じ決め方。作った後、by_list の gap のファイルを highspy で読み直し、境界が MAKE の gap と全列で同じことを確かめる (食い違えば error)。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; S2 = "supportcase42 uccase7 rmatr200-p10 supportcase34 neos-555424 neos-4306827-ravan nursesched-sprint-late03 s250r10 sing326".split()
W = '''
import json, sys, numpy as np
from pathlib import Path
sys.path.insert(0, sys.argv[1]); p = sys.argv[2]; sys.argv = [sys.argv[0], "1"]
import tier as T, subprocess, highspy, os
W = T.V.FULL / "fixl"; W.mkdir(exist_ok=True); A, G, O2, G2 = (W / f"{p}_{k}.mps" for k in ("org", "gap", "o2", "g2"))
r = next(x for x in map(json.loads, open(T.D / "scan.jsonl")) if x["problem"] == p); m, tmp = T.V.fetch(p)
q = subprocess.run([sys.executable, "-c", T.MAKE, str(m), str(r["bad"]), str(A), str(G)], capture_output=True, text=True, cwd="/"); d = json.loads(next(l for l in q.stdout.splitlines() if l.startswith("RES "))[4:])
def rd(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); l = h.getLp(); return list(l.col_names_), np.array(l.col_lower_), np.array(l.col_upper_), h
n, l0, u0, h0 = rd(m); _, l1, u1, _ = rd(G); J = np.where((l0 != l1) | (u0 != u1))[0]
if not n: n = [h0.getColName(j)[1] for j in range(len(l0))]
d["cols"] = [[n[j], float(l1[j])] for j in J]; F = T.D / "fixlist.json.gz"
import fcntl, gzip
with open(W / "lock", "w") as k:
    fcntl.flock(k, fcntl.LOCK_EX); a = json.loads(gzip.decompress(F.read_bytes())) if F.exists() else {}; a[p] = d; F.write_bytes(gzip.compress(json.dumps(a).encode(), 9, mtime=0))
T.by_list(m, p, O2, G2); _, l2, u2, _ = rd(G2); same = bool(np.array_equal(l1, l2) and np.array_equal(u1, u2)); print(p, d["fixed"], len(J), "same" if same else "DIFFERENT", flush=True)
for f in (A, G, O2, G2): f.unlink(missing_ok=True)
if tmp: m.unlink(missing_ok=True)
'''
if __name__ == "__main__":
    B = [r["problem"] for r in map(json.loads, open(D / "scan.jsonl")) if r["r"].get("at", 0) > 0 and r["r"]["at_cont"] + r["r"]["at_genint"] == 0]
    def job(a): q = subprocess.run([sys.executable, "-c", W, str(D), a[0]], env=dict(os.environ, BIN=a[1], OPENBLAS_NUM_THREADS="1"), capture_output=True, text=True); print(q.stdout.strip().split("\n")[-1] or (a[0], q.stderr[-400:]), flush=True)
    with ThreadPoolExecutor(4) as ex: list(ex.map(job, [a for a in [(p, "0") for p in S2] + [(p, "1") for p in B] if not sys.argv[1:] or a[0] in sys.argv[1:]]))
