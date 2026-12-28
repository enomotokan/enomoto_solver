#!/usr/bin/env python3
"""数えに出た問題のうち 240 問にあるものを、直した後の bnb.py で並べ替え 2 通り (BD_PERM = 1・2) にかけ直す。full と 1 周、LP の秒 60、3 列。同じ (問題, 種) の 2 腕は続けて流し、順は入れ替える。→ sweep2.jsonl (済みは飛ばす)"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; T = 60; O = {}
for l in open(D / "../instsets_20261203/raw/miplib2017-v37.solu"):
    w = l.split()
    if w and w[0] in ("=opt=", "=best=") and len(w) > 2: O[w[1]] = w[2]
S240 = {l.strip().split(".mps")[0] for l in open(D / "../instsets_20261203/raw/benchmark-v2.test")}
C = [(c, q) for q in (1, 2) for c in sorted((c for c in map(json.loads, open(D / "count.jsonl")) if c.get("comps", 0) >= 1 and 0 < c["ints"] <= 0.2 * c["n"] and c["problem"] in S240), key=lambda c: c["nnz"])]
out = D / "sweep2.jsonl"; done = {(json.loads(l)["problem"], json.loads(l)["how"], json.loads(l)["perm"]) for l in open(out)} if out.exists() else set()


def one(ic):
    i, (c, q) = ic; p = c["problem"]
    for how in (("full", "1") if (i + q) % 2 else ("1", "full")):
        if (p, how, q) in done: continue
        try:
            r = subprocess.run([sys.executable, str(D / "bnb.py"), f"/home/user/bdpre/{p}.mps.gz", how, O.get(p, "inf"), str(T)], capture_output=True, text=True, timeout=420, env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", BD_PERM=str(q)))
            R = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else dict(problem=p, how=how, error=(r.stderr or "")[-200:])
        except subprocess.TimeoutExpired: R = dict(problem=p, how=how, error="timeout")
        R["perm"] = q
        with open(out, "a") as f: f.write(json.dumps(R) + "\n")


with ThreadPoolExecutor(3) as ex: list(ex.map(one, enumerate(C)))
