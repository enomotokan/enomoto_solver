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
