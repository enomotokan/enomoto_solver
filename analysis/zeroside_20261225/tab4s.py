"""res_t4s.jsonl (切・1p・1ps) の並べ: python3 tab4s.py [問題...]"""
import json, re, sys
R = {(r["problem"], r["seed"], r["arm"]): r for r in map(json.loads, open("res_t4s.jsonl"))}
for p, s in sorted({k[:2] for k in R}):
    if sys.argv[1:] and p not in sys.argv[1:]: continue
    print(p, "種" + s)
    for a in ("off", "p", "ps"):
        r = R.get((p, s, a))
        if not r: continue
        x = " ".join(r["side"]); m = re.search(r"child .*?work ([\d.]+)s \(([\d.]+)s\)", x); i = r["incs"][0] if r["incs"] else None; b = r["bound"]
        print(f"  {a:3s} {r['status']} {r['time']:.1f}s 初 {f'{i[0]:.0f}s [{i[2]}]' if i else 'なし'} 値 {r['objective'] if r['objective'] is None else round(r['objective'], 3)} 下界 {b if b is None else round(b, 3)} 子 {f'手間 {m[1]}s 終 {m[2]}s' if m else ('始まった' if 'started' in x else '始まらず' if a != 'off' else '-')}")
import math
print("\n切と ps の組 (同じ種)")
for p in sorted({k[0] for k in R}):
    S = [s for s in "123456789" if (p, s, "off") in R and (p, s, "ps") in R]
    if not S: continue
    P = [(R[p, s, "off"], R[p, s, "ps"]) for s in S]; g = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
    print(p, len(S), "組  秒の比", round(g([b["time"] / a["time"] for a, b in P]), 3), " ".join(f"{s}:{a['time']:.0f}→{b['time']:.0f}" for s, (a, b) in zip(S, P)))
    V = [(a["objective"], b["objective"]) for a, b in P if a["objective"] is not None and b["objective"] is not None]
    if V and V[0][0]: print("    値の比", [round(b / a, 3) for a, b in V], round(g([b / a for a, b in V if b / a > 0]), 3), "解あり", sum(a["objective"] is not None for a, _ in P), "→", sum(b["objective"] is not None for _, b in P))
    B = [(a["bound"], b["bound"]) for a, b in P if a["bound"] and b["bound"] and math.isfinite(a["bound"]) and math.isfinite(b["bound"])]
    if B: print("    下界の比", [round(b / a, 3) for a, b in B])
    print("    最初の解", [(round(a["incs"][0][0]), round(b["incs"][0][0])) for a, b in P if a["incs"] and b["incs"]])
