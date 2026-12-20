#!/usr/bin/env python3
"""cmp_objlat.jsonl を count_sets.json の集合ごとに数える。

(a) 元の問題での ObjLat 刻み、(b) 前処理後に実際に使う刻み。b は OBJLAT_DIAG の lat_s (ObjLat)・hnf_s
(Hermite 標準形、既定の OBJINT `l` で lat より粗ければ置き換える)・step (表の形の刻み、あれば優先) の最大。
b が出ない行 (前処理で解けた・失敗・時間切れ) は比べず別に数える。
"""
import json, sys, os
D = os.path.dirname(os.path.abspath(__file__))
sets = json.load(open(os.path.join(D, "count_sets.json")))
rows = {}
for l in open(os.path.join(D, "cmp_objlat.jsonl")):
    r = json.loads(l); rows[r["problem"]] = r

def rel(x, y):
    return x is not None and y is not None and x > y * (1 + 1e-9)

for k, ns in sets.items():
    c = dict(n=len(ns), missing=0, error=0, b_none=0, both_none=0, a_none_b=0,
             same=0, a_coarser=0, a_only=0, b_coarser=0, b_only=0)
    det = []
    for n in ns:
        r = rows.get(n)
        if r is None: c["missing"] += 1; continue
        if "error" in r: c["error"] += 1; det.append((n, "error", r["error"])); continue
        if "b_none" in r: c["b_none"] += 1; continue
        a = r["a"]
        bs = [v for v in (r["b_lat"], r["b_hnf"], r["b_step"]) if v]
        b = max(bs) if bs else None
        if a is None and b is None: c["both_none"] += 1
        elif a is None: c["b_only"] += 1; det.append((n, "b_only", b))
        elif b is None: c["a_only"] += 1; det.append((n, "a_only", a, r["a_exact"], r["a_rat"]))
        elif rel(a, b): c["a_coarser"] += 1; det.append((n, "a_coarser", a, b))
        elif rel(b, a): c["b_coarser"] += 1; det.append((n, "b_coarser", a, b))
        else: c["same"] += 1
    print(k, json.dumps(c))
    for d in det: print("   ", *d)
