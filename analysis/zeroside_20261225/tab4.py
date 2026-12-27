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
print("\n解き終わる問題の秒 (切 → p、! は時間切れ) と、子が働いた秒 / 子の始まりの時刻")
import re, math
for p in ("csched008", "bnatt500", "bnatt400", "neos859080", "triptim1", "neos-1354092"):
    G = []; out = []
    for s in sorted({k[1] for k in R if k[0] == p}, key=int):
        a, b = R.get((p, s, "off")), R.get((p, s, "p"))
        if not a or not b: continue
        t = lambda r: f"{r['time']:.1f}" + ("!" if r["status"] == "time_limit" else "")
        x = " ".join(b["side"]); m = re.search(r"stopped in [\d.]+s \(([\d.]+)s\)", x); l = re.search(r"left ([\d.]+)s", x)
        out.append(f"{s}: {t(a)}→{t(b)} (子 {m[1] if m else '-'}s、始 {300 - float(l[1]) if l else float('nan'):.0f}s)"); G.append(math.log(b["time"] / a["time"]))
    print(p, f"幾何平均の比 {math.exp(sum(G) / len(G)):.3f}  " if G else "", "  ".join(out))
