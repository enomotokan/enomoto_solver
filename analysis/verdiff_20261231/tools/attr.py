"""原因の切り分け: 今の版で既定の札を 1 つずつ切る。attr.py 組/問題/スレッド/秒[/種] [札=値 ...] (札なしは new だけ。old と書けば元の版)。結果は attr.out。"""
import json, os, subprocess, sys, time
V = "/home/user/vd/"; W = "/home/user/enomoto_solver/"; sys.path.insert(0, W + "scripts"); import run_miplib_benchmark as rb
q, p, th, tl, *s = sys.argv[1].split("/"); s = s[0] if s else "1"
from pathlib import Path
f = f"/home/user/p20/m58/{p}.mps.gz" if q == "x1" else f"/home/user/p20/m58q/{p}_q1.mps" if q == "q1" else str(rb.fetch(p, Path(W) / ".miplib_cache"))
for a in sys.argv[2:]:
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(ENOMOTO_T_MIP_SEED=s, OPENBLAS_NUM_THREADS="1"); d = f"{V}old{th}" if a == "old" else V + "new"
    if a not in ("old", "new"): k, v = a.split("=", 1); e["ENOMOTO_" + k] = v
    o = subprocess.run([sys.executable, W + "analysis/verdiff_20261231/tools/w.py", d, f, tl, th], cwd="/", env=e, capture_output=True, text=True, timeout=int(tl) + 300).stdout
    r = json.loads([l for l in o.splitlines() if l.startswith("{")][-1]); l = f"{q} {p} {th}T s{s} {a} {r['status']} {r['time']:.1f} nodes {r['nodes']} obj {r['obj']} bd {r['bound']}"; print(l, flush=True); open(V + "attr.out", "a").write(l + "\n")
