"""cutgap の集計: 根の LP と カット後の下界から closed gap を出し、当方と HiGHS を並べる。

使い方: python analyze.py [res.jsonl]
closed gap = (root_bound - LP) / (z* - LP)。最小化に正規化して計算する。
"""
import json, sys, os
here = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "res.jsonl")
solu = json.load(open(os.path.join(here, "../rel240c_20261204/solu.json")))
rows = {}
for l in open(src):
    r = json.loads(l); rows[(r["problem"], r["arm"])] = r

def zstar(p):
    v = solu.get(p)
    if isinstance(v, dict): v = v.get("value", v.get("opt"))
    return v

def cg(lp, rb, z, solved):
    if solved: return 1.0
    if lp is None or rb is None or z is None: return None
    d = z - lp
    if abs(d) <= 1e-9 * max(1, abs(z)): return None  # LP が既に最適値
    return max(-0.5, min(1.5, (rb - lp) / d))

def solved(r):
    s = str((r.get("result") or {}).get("status", "")).lower()
    return s == "optimal"

out = []
for p in sorted({k[0] for k in rows}):
    o, h = rows.get((p, "ours")), rows.get((p, "highs"))
    if not o or not h: continue
    z = zstar(p)
    co = cg(o.get("root_lp_value"), o.get("root_bound"), z, solved(o))
    ch = cg(h.get("root_lp_value"), h.get("root_bound"), z, solved(h))
    # 共通の基準 (二つの LP の小さい方) で測る閉じ方
    lps = [x for x in (o.get("root_lp_value"), h.get("root_lp_value")) if x is not None]
    lp0 = min(lps) if lps else None
    co2 = cg(lp0, o.get("root_bound"), z, solved(o))
    ch2 = cg(lp0, h.get("root_bound"), z, solved(h))
    out.append(dict(p=p, z=z, lp_o=o.get("root_lp_value"), rb_o=o.get("root_bound"),
                    lp_h=h.get("root_lp_value"), rb_h=h.get("root_bound"),
                    cg_o=co, cg_h=ch, cg2_o=co2, cg2_h=ch2,
                    st_o=(o.get("result") or {}).get("status"), st_h=(h.get("result") or {}).get("status"),
                    rs_h=h.get("restarts"), w_o=o["wall"], w_h=h["wall"]))
json.dump(out, open(os.path.join(here, "summary.json"), "w"), indent=0)
f = lambda x: "  -  " if x is None else f"{x:5.2f}"
print(f"{'problem':32s} cg_o  cg_h  diff  cg2o  cg2h  st_o / st_h")
worse = [r for r in out if r["cg_o"] is not None and r["cg_h"] is not None and r["cg_h"] - r["cg_o"] >= 0.2]
better = [r for r in out if r["cg_o"] is not None and r["cg_h"] is not None and r["cg_o"] - r["cg_h"] >= 0.2]
for r in sorted(out, key=lambda r: -((r["cg_h"] or 0) - (r["cg_o"] or 0))):
    d = None if r["cg_o"] is None or r["cg_h"] is None else r["cg_h"] - r["cg_o"]
    print(f"{r['p']:32s} {f(r['cg_o'])} {f(r['cg_h'])} {f(d)} {f(r['cg2_o'])} {f(r['cg2_h'])}  {r['st_o']} / {r['st_h']}")
both = [r for r in out if r["cg_o"] is not None and r["cg_h"] is not None]
print(f"\n対: {len(out)}, 両方測れる: {len(both)}, 当方が 0.2 以上少ない: {len(worse)}, 当方が 0.2 以上多い: {len(better)}")
if both:
    import statistics as st
    print("中央値 cg_o", st.median(r["cg_o"] for r in both), "cg_h", st.median(r["cg_h"] for r in both))
