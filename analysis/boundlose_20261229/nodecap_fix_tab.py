"""NODECAP_FIX の表 (python3 nodecap_fix_tab.py res14.jsonl): 腕ごとに、切られた LP の手間の割合・終わりの下界の g・解の g。良い・悪いは既定との g の差が 0.001 を超えたもの"""
import gzip, json, re, sys
from collections import defaultdict
import split
for _p, _v in json.load(open("../rel240g_20261228/solu.json")).items():  # 最適値が知られていない問題 (supportcase22) は、知られている最良の値を基準にする
    if _v.get("value") is not None: split.Z.setdefault(_p, float(_v["value"]))
PRE = sys.argv[2] if len(sys.argv) > 2 else "n14"
R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["p"], r["q"], r["env"].get("ENOMOTO_T_MIP_SEED", "1"), r["arm"].split("@")[0][len(PRE):]] = r
def g(p, v):
    try: v = float(v)
    except (TypeError, ValueError): return None
    return None if v != v or abs(v) == float("inf") else split.g(p, v)
def cap(r):
    L = [l for l in gzip.open(f"logs/{r['p']}_q{r['q']}_{r['arm']}.log.gz", "rt", errors="replace") if l.startswith("NODECAP")]
    N = [json.loads(l[8:]) for l in L if l.startswith("NODECAP ")]
    f = {c: sum(1 for l in L if re.search(f" fix {c} ", l)) for c in "rb"}
    return (N[-1] if N else None), f
s = lambda x: "—" if x is None else f"{x:.4f}"
print("| 問題 | 並び・種 | 腕 | 切られた (最長の列) | 飛ばした・戻した | 切られた LP の手間% | 下界の g | 解の g | ノード | 状態・秒 |\n|---|---|---|---|---|---|---|---|---|---|")
F = defaultdict(list); W = defaultdict(lambda: [0] * 4); PP = defaultdict(lambda: defaultdict(list))
for p, q, sd in sorted({k[:3] for k in R}):
    if not all((p, q, sd, a) in R for a in ("def", "r", "rb") if any(k[3] == a for k in R)): continue
    base = None
    for a in ("def", "r", "rb"):
        if (p, q, sd, a) not in R: continue
        r = R[p, q, sd, a]; c, f = cap(r); pc = 100 * c["w_cut"][0] / c["total"][0] if c else 0.0
        gb, gi = g(p, r["bound"]), g(p, r["objective"]); v = tuple(9 if x is None else x for x in (gb, gi))
        F[a].append(pc); PP[p][a].append(pc)
        if a == "def": base = v
        else:
            for i in (0, 1): W[a][2 * i] += v[i] < base[i] - 1e-3; W[a][2 * i + 1] += v[i] > base[i] + 1e-3
        print(f"| {p} | q{q}・{sd} | {a} | {c['cut'] if c else '—'} ({c['longest'] if c else '—'}) | {f['r']}・{f['b']} | {pc:.1f} | {s(gb)} | {s(gi)} | {r.get('nodes')} | {r['status']} {r.get('time', 0):.0f} |")
print()
for a in F: print(f"- {a}: {len(F[a])} 組、切られた LP の手間の平均 {sum(F[a])/len(F[a]):.1f}%" + ("" if a == "def" else f"、下界 良い {W[a][0]}・悪い {W[a][1]}、解 良い {W[a][2]}・悪い {W[a][3]}"))
print("\n| 問題 | " + " | ".join(F) + " |\n|---|" + "---|" * len(F))
for p in PP: print(f"| {p} | " + " | ".join(f"{sum(PP[p][a])/len(PP[p][a]):.1f}%" for a in F) + " |")
