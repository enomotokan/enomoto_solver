"""cutgap の集計: 根の LP と カット後の下界から closed gap を出し、当方と HiGHS を並べる。

使い方: python analyze.py [res.jsonl]
closed gap = (根の下界 - LP) / (z* - LP)。
当方の結果の root_lp_value・root_bound は、前処理で問題が成分に分かれると、成分ひとつの値 (定数・ほかの成分を含まない) になる
(seymour1・uccase9 などで確かめた。README 2 節)。そこで次の二つを出す。
- cg_o / cg_h: 共通の基準。LP は HiGHS の根の LP (無いときは当方の LP)、当方の下界は best_bound (ノード 1 で止めた後の全体の下界、
  整数の目的なら切り上げ込み)、HiGHS の下界は根の最後の行。
- cgc_o: 当方自身の LP からの閉じ方 (カットの効き)。root_bound の欄が全体の値と合う (成分に分かれない) 問題だけ。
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

def rootdone(r):
    """当方が根を終えたか (時間の上限で根の途中に止まった回は best_bound が根の下界でない)。"""
    res = r.get("result") or {}
    return res.get("status") != "time_limit" or (res.get("nodes") or 0) >= 1

def solved(r):
    s = str((r.get("result") or {}).get("status", "")).lower()
    return s == "optimal"

out = []
for p in sorted({k[0] for k in rows}):
    o, h = rows.get((p, "ours")), rows.get((p, "highs"))
    if not o or not h: continue
    z = zstar(p)
    res = o.get("result") or {}
    bb_o = res.get("best_bound")
    if bb_o is not None and abs(bb_o) == float("inf"): bb_o = None
    base = h.get("root_lp_value") if h.get("root_lp_value") is not None else o.get("root_lp_value")
    rbh = h.get("root_bound")
    # 当方は目的が整数なら下界を切り上げて報告する。HiGHS の表の下界は切り上げないので、当方が切り上げている問題では HiGHS も切り上げて比べる
    import math
    rb0 = o.get("root_bound")
    if rbh is not None and bb_o is not None and rb0 is not None and abs(bb_o - round(bb_o)) < 1e-6 and abs(rb0 - round(rb0)) > 1e-6:
        rbh = math.ceil(rbh - 1e-6)
    co = cg(base, bb_o, z, solved(o))
    ch = cg(base, rbh, z, solved(h))
    # 当方自身の LP からの閉じ方: root_bound が全体の下界と食い違う (成分に分かれた) 問題は外す
    rb, lpo = o.get("root_bound"), o.get("root_lp_value")
    whole = rb is not None and bb_o is not None and lpo is not None and z is not None and abs(bb_o - rb) <= 0.05 * max(abs(z - lpo), 1e-9) + 1.0
    co2 = cg(lpo, rb, z, solved(o)) if whole else None
    ch2 = cg(h.get("root_lp_value"), h.get("root_bound"), z, solved(h))
    out.append(dict(p=p, z=z, lp_o=o.get("root_lp_value"), rb_o=o.get("root_bound"), bb_o=bb_o,
                    lp_h=h.get("root_lp_value"), rb_h=h.get("root_bound"),
                    cg_o=co, cg_h=ch, cgc_o=co2, cgc_h=ch2,
                    st_o=(o.get("result") or {}).get("status"), done_o=rootdone(o), st_h=(h.get("result") or {}).get("status"),
                    rs_h=h.get("restarts"), w_o=o["wall"], w_h=h["wall"]))
# 既定の res.jsonl のときだけ summary.json に書く (皆が HiGHS の根の LP の基準として読む。2026-12-14 に一部の問題の集計で上書きした事故の後)。
# 別の結果ファイルの集計は summary_<その名前>.json に書く
out_name = "summary.json" if os.path.abspath(src) == os.path.join(here, "res.jsonl") else "summary_" + os.path.splitext(os.path.basename(src))[0] + ".json"
json.dump(out, open(os.path.join(here, out_name), "w"), indent=0)
f = lambda x: "  -  " if x is None else f"{x:5.2f}"
print(f"{'problem':32s} cg_o  cg_h  diff  cgco  cgch  st_o / st_h")
worse = [r for r in out if r["cg_o"] is not None and r["cg_h"] is not None and r["cg_h"] - r["cg_o"] >= 0.2 and r["done_o"]]
undone = [r["p"] for r in out if not r["done_o"]]
better = [r for r in out if r["cg_o"] is not None and r["cg_h"] is not None and r["cg_o"] - r["cg_h"] >= 0.2]
for r in sorted(out, key=lambda r: -((r["cg_h"] or 0) - (r["cg_o"] or 0))):
    d = None if r["cg_o"] is None or r["cg_h"] is None else r["cg_h"] - r["cg_o"]
    print(f"{r['p']:32s} {f(r['cg_o'])} {f(r['cg_h'])} {f(d)} {f(r['cgc_o'])} {f(r['cgc_h'])}  {r['st_o']}{'' if r['done_o'] else '(根の途中)'} / {r['st_h']}")
both = [r for r in out if r["cg_o"] is not None and r["cg_h"] is not None]
print("当方が 300 秒で根を終えなかった:", undone)
print(f"\n対: {len(out)}, 両方測れる: {len(both)}, 当方が 0.2 以上少ない: {len(worse)}, 当方が 0.2 以上多い: {len(better)}")
if both:
    import statistics as st
    print("中央値 cg_o", st.median(r["cg_o"] for r in both), "cg_h", st.median(r["cg_h"] for r in both))
