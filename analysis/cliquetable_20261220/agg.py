#!/usr/bin/env python3
"""census.jsonl を集計して表にする。

使い方: python3 agg.py [census.jsonl]
各問題で m が最大の CLQEXTTAB 行 (本体の成分) を使う。
根の時間は PRETIME total (前処理を終えて根に入るまで)、rel240 は res240_all の root_lp_time も添える。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "census.jsonl")
rows = [json.loads(l) for l in open(path)]
# 閉じた双子の hash の不具合 (8ee14e09b、3a8505993 で直す) の前に数えた問題は、census_twin.jsonl の数え直しで置き換える
tw_path = os.path.join(os.path.dirname(path), "census_twin.jsonl")
twin = {}
if os.path.exists(tw_path):
    for l in open(tw_path):
        r = json.loads(l)
        if r.get("tab"):
            twin[r["problem"]] = r["tab"]
for r in rows:
    if r["problem"] in twin:
        r["tab"] = twin[r["problem"]]
print(f"双子の数え直しで置き換えた問題 {sum(1 for r in rows if r['problem'] in twin)}")

root_lp = {}
rp = os.path.join(HERE, "..", "lpstrong_20261218", "res240_all.jsonl")
if os.path.exists(rp):
    for l in open(rp):
        r = json.loads(l)
        res = r.get("result") or {}
        if res.get("root_lp_time") is not None:
            root_lp[r["problem"]] = res["root_lp_time"]


def clqb(pt):
    v = (pt or {}).get("clq_build")
    return float(v.split("/")[0]) if v else 0.0


recs = []
for r in rows:
    tabs = r.get("tab") or []
    if not tabs:
        recs.append({"problem": r["problem"], "set": r["set"], "none": True,
                     "rc": r["rc"], "killed": r["killed"]})
        continue
    t = max(tabs, key=lambda x: x["m"])
    # 全成分の合計 (辺・時間・上限)
    tot = {k: sum(x[k] for x in tabs) for k in
           ("edges", "tab_lits", "row_pairs", "build_s", "cap_lits", "cap_edges",
            "cap_lost_partial", "crows", "crows_lits", "twin_c_groups", "twin_c_lits",
            "twin_o_groups", "twin_o_lits", "census_s")}
    pt = r.get("pretime") or {}
    total = float(pt["total"]) if pt.get("total") else None
    lens = sorted([v for x in tabs for v in x["cap_len_top"]], reverse=True)[:8]
    rec = dict(problem=r["problem"], set=r["set"], ncomp=len(tabs), m=t["m"],
               n=t["n"], nnz=t["nnz"], n_bin=t["n_bin"], **tot,
               rss=max(x["rss1_mb"] - x["rss0_mb"] for x in tabs),
               rss1=max(x["rss1_mb"] for x in tabs),
               t_main=t["t"], cap_len_top=lens, clq_build=clqb(pt),
               pre_total=total, root_lp=root_lp.get(r["problem"]),
               twin_c_top=t["twin_c_top"], twin_o_top=t["twin_o_top"],
               rc=r["rc"], killed=r["killed"])
    rec["ratio"] = rec["edges"] / rec["tab_lits"] if rec["tab_lits"] else None
    # 根に入るまでの時間に対する、衝突グラフ作り (extend_clique_rows の 1 回) の割合
    den = max(rec["t_main"], 1e-9)
    rec["share"] = rec["build_s"] / den
    recs.append(rec)

ok = [x for x in recs if not x.get("none")]
none = [x for x in recs if x.get("none")]
print(f"問題数 {len(recs)}  CLQEXTTAB あり {len(ok)}  なし {len(none)}"
      f" (打ち切り {sum(1 for x in none if x['killed'])})")
for s in ("p58", "rel240", "coll"):
    xs = [x for x in ok if x["set"] == s]
    if not xs:
        continue
    e = [x for x in xs if x["edges"] > 0]
    print(f"\n== {s}: {len(xs)} 問 (辺あり {len(e)})")
    print(f"  辺の合計 {sum(x['edges'] for x in xs):,}  表の長さの合計 {sum(x['tab_lits'] for x in xs):,}"
          f"  行の対の合計 {sum(x['row_pairs'] for x in xs):,}")
    print(f"  上限に当たる問題 {sum(1 for x in xs if x['cap_lits'] + x['cap_edges'])}"
          f"  行数 lits {sum(x['cap_lits'] for x in xs)} edges {sum(x['cap_edges'] for x in xs)}")
    print(f"  行の形で持つ問題 {sum(1 for x in xs if x['crows'])}  行数 {sum(x['crows'] for x in xs)}")
    print(f"  双子 (開) のある問題 {sum(1 for x in xs if x['twin_o_groups'])}"
          f"  (閉) {sum(1 for x in xs if x['twin_c_groups'])}")
    print(f"  切り捨てた対 (上限に当たる行のうち丸ごとのクリークでないもの) {sum(x['cap_lost_partial'] for x in xs):,}")
    print(f"  メモリ (隣の並び 2*辺*4B) の合計 {sum(x['edges'] for x in xs)*8/2**20:.0f}MB  最大 {max(x['edges'] for x in xs)*8/2**20:.0f}MB"
          f"  表 (文字の数*4B*2) の合計 {sum(x['tab_lits'] for x in xs)*8/2**20:.0f}MB")
    print(f"  辺 > 行の対 (行から来ない辺が多い) の問題 {sum(1 for x in xs if x['edges'] > x['row_pairs'])}")
    print(f"  作る時間の合計 {sum(x['build_s'] for x in xs):.2f}s  根まで {sum(x['t_main'] for x in xs):.1f}s")

def show(title, xs, n=30):
    print(f"\n### {title} ({len(xs)})")
    print("problem set edges tab_lits ratio cap(l/e) lost len_top build_s t share rss crows(lits) twin_o(g/l) twin_c(g/l) root_lp")
    for x in xs[:n]:
        print(f"{x['problem']} {x['set']} {x['edges']} {x['tab_lits']} "
              f"{x['ratio'] and round(x['ratio'], 1)} {x['cap_lits']}/{x['cap_edges']} {x['cap_lost_partial']} "
              f"{x['cap_len_top'][:4]} {x['build_s']:.3f} {x['t_main']:.1f} {x['share']:.1%} {x['rss']} "
              f"{x['crows']}({x['crows_lits']}) {x['twin_o_groups']}/{x['twin_o_lits']} "
              f"{x['twin_c_groups']}/{x['twin_c_lits']} {x['root_lp'] and round(x['root_lp'], 1)}")

big = [x for x in ok if x["edges"] >= 10000 and x["ratio"] and x["ratio"] >= 20]
show("比 (辺/表の長さ) が 20 以上 (辺 1 万以上)", sorted(big, key=lambda x: -x["ratio"]), 60)
cap = [x for x in ok if x["cap_lits"] + x["cap_edges"]]
show("上限に当たる", sorted(cap, key=lambda x: -x["cap_lost_partial"]), 80)
sh = [x for x in ok if x["build_s"] >= 0.5 or (x["share"] >= 0.05 and x["build_s"] >= 0.1)]
show("作る時間が目立つ (0.5s 以上 または 根まで の 5% 以上かつ 0.1s 以上)",
     sorted(sh, key=lambda x: -x["build_s"]), 60)
mem = [x for x in ok if x["rss"] >= 50]
show("メモリ増 50MB 以上", sorted(mem, key=lambda x: -x["rss"]), 40)
tw = [x for x in ok if x["twin_o_lits"] >= 100 or x["twin_c_lits"] >= 100]
show("双子のリテラル 100 以上", sorted(tw, key=lambda x: -(x["twin_o_lits"] + x["twin_c_lits"])), 60)
if none:
    print("\n### CLQEXTTAB が出ない問題")
    print(" ".join(f"{x['problem']}(rc={x['rc']},k={x['killed']})" for x in none))
