"""scan.jsonl のまとめ: 当てはまる問題と LP の伸び。検算: 書き換えた LP の値が最適値を越えたら「誤り」"""
import json, os, re
D = os.path.dirname(os.path.abspath(__file__)); opt = {}
for l in open(D + "/../../../scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) > 2 and t[0] in ("=opt=", "=best="): opt[t[1]] = (float(t[2]), t[0])
R = {}
for l in open(D + "/scan.jsonl"): r = json.loads(l); R[r["p"]] = r
app = [r for r in R.values() if r.get("gain+", 0) + r.get("gain-", 0)]; L = []
for r in app:
    o = opt.get(r["p"], (None, ""))[0]; b = r.get("lp"); v = [(r[k], s) for k, s in (("lp+", "+"), ("lp-", "-")) if k in r]
    if b is None or not v: L.append((-1, r, None, "")); continue
    sg = -1 if o is not None and o < b - 1e-6 * abs(b) and max(x for x, _ in v) <= b + 1e-6 * abs(b) else 1
    x, s = max(v, key=lambda t: sg * t[0]); cl = None if o is None or abs(o - b) < 1e-9 else (x - b) / (o - b)
    L.append((cl if cl is not None else -.5, r, x, s))
    if cl is not None and cl > 1 + 1e-6: print("誤り?", r["p"], b, x, o)
print("見た問題", len(R), "当てはまる", len(app), "LP が 1% 以上伸びた", sum(1 for c, *_ in L if c >= .01), "未完", [r["p"] for r in R.values() if r.get("err")])
print("| 問題 | 元の LP | 分けた LP | 最適 | 閉じた割合 | 向き | 列 | 秒 |\n|---|---|---|---|---|---|---|---|")
for c, r, x, s in sorted(L, key=lambda t: -t[0]):
    if c >= .001 or c in (-1, -.5): print(f"| {r['p']} | {r.get('lp', float('nan')):.7g} | {x if x is None else format(x, '.7g')} | {opt.get(r['p'], ('?',))[0]} | {c:.1%} | {s} | {r.get('col+', 0)}/{r.get('col-', 0)} | {r.get('t' + s, '')}{'*' if 'limit' in r.get('st' + s, '') else ''} |" if x is not None else f"| {r['p']} | - | 大きすぎるか LP が未完 | | | | {r.get('col+', 0)}/{r.get('col-', 0)} | |")
