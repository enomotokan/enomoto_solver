"""class.jsonl から型の割合を作り、問題の数と、負けた問題の型を出す。"""
import json, sys
from collections import defaultdict, Counter
S = sys.argv[1]
R = {}
for l in open(f"{S}/class.jsonl"):
    r = json.loads(l)
    if "error" in r: continue
    R.setdefault(r["problem"], {})[r["kind"]] = r
pr = json.load(open(f"{S}/probs.json")); F = json.load(open(f"{S}/fails_rel240d.json"))
G = {"setppc": ("set partitioning", "set packing", "set covering", "cardinality", "invariant knapsack"),
     "knap": ("knapsack", "equation knapsack", "bin packing", "integer knapsack", "binary general"),
     "vb": ("variable bound", "precedence", "aggregation", "singleton"),
     "gen": ("mixed binary", "general linear", "general integer")}
def tv(r):
    s = r["share"]; g = {k: sum(s.get(c, 0) for c in v) for k, v in G.items()}
    nn = max(1, r["n"])
    t = {
        "被覆・分割・詰め": g["setppc"],
        "割り当て (分割行に 1 回)": r["assign_share"],
        "一般化割り当て (分割 + 容量)": r["gap_share"],
        "施設配置 (y が複数の x を縛る)": r["fl_x_share"],
        "流れの保存 (弧の列)": r["arc_share"],
        "ナップサック・ビンパッキング": g["knap"],
        "大 M の離接 (2 連続 + 1 値)": r["bigm_rows_share"],
        "グラフ (2 列の詰めの行)": r["edge_rows_share"],
        "min-max (目的が 1 列)": r["obj_rows_share"] if r["obj_nnz"] == 1 else 0.0,
        "変数の上下限・優先 (vb 行)": g["vb"],
        "一般の線形 (混合)": g["gen"],
    }
    return t
T = {}
for p, d in R.items():
    r = d.get("pre")
    if not r or r.get("n", 0) == 0: r = d.get("orig")
    if not r: continue
    T[p] = (tv(r), r is d.get("pre"))
names = list(next(iter(T.values()))[0].keys())
def dom(t):
    return max(t, key=lambda k: t[k]) if any(v > 0 for v in t.values()) else "-"
sets = {"240": pr["A"], "P58": pr["P"], "lcgproof": pr["L"], "全 256": pr["all"]}
print("| 型 | " + " | ".join(f"{k} (>0 / 最大)" for k in sets) + " |")
for nm in names:
    row = []
    for k, ps in sets.items():
        a = sum(1 for p in ps if p in T and T[p][0][nm] > 0); b = sum(1 for p in ps if p in T and dom(T[p][0]) == nm)
        row.append(f"{a} / {b}")
    print(f"| {nm} | " + " | ".join(row) + " |")
def short(p):
    t = T.get(p, ({}, False))[0]
    if not t: return "(分類なし)"
    top = sorted(((v, k) for k, v in t.items() if v > 0), reverse=True)[:4]
    return ", ".join(f"{k} {v:.2f}" for v, k in top)
print("\n解なし (def、他が解を出した)")
for th in ("t1", "t4"):
    for p, st, who in F["nosol"][th]:
        print(th, p, who, "|", short(p))
print("\n主ギャップで負け (上位 25)")
for th in ("t1", "t4"):
    for p, st, g, who in F["gaplose"][th][:25]:
        print(th, p, g, "|", short(p))
json.dump({p: v[0] for p, v in T.items()}, open(f"{S}/types.json", "w"), ensure_ascii=False, indent=0)
