"""深さごとの「式の一番 ÷ 列の一番」。mix の数え (浅い 31 節、全部の候補を解いた値) と、あれば深い木の記録 (上位 40 本の中) から"""
import json, math, statistics as st, collections, os
from probs import GROUP
def q(a, b): f = lambda g: math.sqrt(max(g[0], 1e-4) * max(g[1], 1e-4)); m = lambda g: max(min(g), 1e-4); return f(b) / f(a), m(b) / m(a)
def show(D, t):
    print(f"\n{t}\n| 問題 | " + " | ".join(f"深さ {k}" for k in sorted({k for v in D.values() for k in v})) + " |"); KS = sorted({k for v in D.values() for k in v}); print("|---" * (len(KS) + 1) + "|")
    for p, v in D.items(): print(f"| {p} | " + " | ".join(f"{st.median(a for a, _ in v[k]):.2f} / {st.median(b for _, b in v[k]):.2f} ({100 * sum(a > 1.0001 for a, _ in v[k]) / len(v[k]):.0f}%、{len(v[k])})" if v.get(k) else "—" for k in KS) + " |")
    for nm, f in (("積の根の比の幾何平均", lambda v: math.exp(st.mean(math.log(st.median(a for a, _ in x)) for x in v))), ("小さい側の比の幾何平均", lambda v: math.exp(st.mean(math.log(st.median(b for _, b in x)) for x in v))), ("式が勝つ節の割合の平均 %", lambda v: 100 * st.mean(st.mean(a > 1.0001 for a, _ in x) for x in v)), ("問題の数", len)):
        print(f"| **{nm}** | " + " | ".join(f"{f(v):.2f}" if (v := [D[p][k] for p in D if D[p].get(k)]) else "—" for k in KS) + " |")
M = {}
for r in map(json.loads, open("gub_mix.jsonl")):
    d = collections.defaultdict(list)
    for v in r.get("nodes", []):
        c = [e[1:3] for e in v["mix"] if e[0] == "列"]; o = [e[1:3] for e in v["mix"] if e[0] != "列"]
        if c and o: pr = lambda g: max(g[0], 1e-6) * max(g[1], 1e-6); d[v["d"]].append(q(max(c, key=pr), max(o, key=pr)))
    if sum(map(len, d.values())) >= 10: M[r["problem"]] = d
show(M, "浅い木 (mix): 積の根の比 / 小さい側の比の中央値 (式が勝つ節の割合、節の数)")
if os.path.exists("gub_tree_deep.jsonl"):
    for arm in ("MIX",):
        M = {}; B = (0, 3, 6, 10, 15, 20, 30, 50, 80)
        for r in map(json.loads, open("gub_tree_deep.jsonl")):
            if r.get("arm") != arm: continue
            d = collections.defaultdict(list)
            for v in r["deep"]:
                if len(v) > 7 and v[6] and v[7]: d[next(b for b in reversed(B) if v[0] >= b)].append(q(v[6], v[7]))
            M[r["problem"]] = d
        show(M, "深い木: 深さの区切り (この値以上)")
