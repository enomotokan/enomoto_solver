"""python3 count58sum.py [count58.jsonl]: 札が働いた走 (締め・境界の外の暫定解を切るカット・根の証明のどれか > 0) と、1T で解けたのにノード数の違う走"""
import json, sys
D = {(r["p"], r["T"], r["arm"]): r for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else "count58.jsonl"))}
for (p, T, a), r in sorted(D.items(), key=lambda x: (x[0][1], x[0][0])):
    if a != "on": continue
    d = D.get((p, T, "def")); act = tuple(r.get(k) or 0 for k in ("objcol", "outside", "cutinf"))
    if any(act) or r["status"] in ("kill", None) or (d and d["status"] == r["status"] == "optimal" and d["nodes"] != r["nodes"]):
        print(f"{T}T {p}: 締め {act[0]} 外 {act[1]} 根 {act[2]}、ノード {d and d['nodes']} → {r.get('nodes')}、{r['status']}")
print(len(D), "走")
