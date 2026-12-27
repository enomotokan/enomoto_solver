"""4T の切 (off) と 1p (p) の並べ: python3 tab4.py [res_t4.jsonl]"""
import json, sys
R = {(r["problem"], r["seed"], r["arm"]): r for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else "res_t4.jsonl"))}
def f(r):
    if not r: return "-"
    i = r["incs"][0] if r["incs"] else None
    return f"{r['status']} {r['time']:.0f}s 初 {f'{i[0]:.0f}s [{i[2]}]' if i else 'なし'} 値 {r['objective']} 下界 {r['bound']} ノード {r['nodes']}"
for p, s in sorted({k[:2] for k in R}, key=lambda k: (k[1], k[0])):
    print(f"{p} 種{s}\n  切: {f(R.get((p, s, 'off')))}\n  p : {f(R.get((p, s, 'p')))}"); r = R.get((p, s, "p"))
    if r: print("     ", " / ".join(x[:110] for x in r["side"] if "tree thread" not in x))
