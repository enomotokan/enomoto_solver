#!/usr/bin/env python3
"""数えに出た問題 (連続あり・整数 2 割以下) を、木の比べ (bnb.py の full と 1 周、LP の秒 60) にかける。3 列で並べ、同じ問題の 2 腕は続けて流す。→ sweep.jsonl (済みは飛ばす)
最適値は miplib2017-v37.solu (opt・best)。なければ打ち切りなし"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; T = 60; O = {}
for l in open(D / "../instsets_20261203/raw/miplib2017-v37.solu"):
    w = l.split()
    if w and w[0] in ("=opt=", "=best=") and len(w) > 2: O[w[1]] = w[2]
C = [c for c in map(json.loads, open(D / "count.jsonl")) if c.get("comps", 0) >= 1 and 0 < c["ints"] <= 0.2 * c["n"]]; C.sort(key=lambda c: c["nnz"])
out = D / "sweep.jsonl"; done = {(json.loads(l)["problem"], json.loads(l)["how"]) for l in open(out)} if out.exists() else set()


def one(ic):
    i, c = ic; p = c["problem"]
    for how in (("full", "1") if i % 2 else ("1", "full")):
        if (p, how) in done: continue
        try:
            r = subprocess.run([sys.executable, str(D / "bnb.py"), f"/home/user/bdpre/{p}.mps.gz", how, O.get(p, "inf"), str(T)], capture_output=True, text=True, timeout=420, env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1"))
            R = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else dict(problem=p, how=how, error=(r.stderr or "")[-200:])
        except subprocess.TimeoutExpired: R = dict(problem=p, how=how, error="timeout")
        with open(out, "a") as f: f.write(json.dumps(R) + "\n")


with ThreadPoolExecutor(3) as ex: list(ex.map(one, enumerate(C)))
