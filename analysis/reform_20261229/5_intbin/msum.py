"""meas.py の結果のまとめ: python msum.py 出力.jsonl [腕,..]。閉じた割合 = (腕 − base) / (最適 − base)。書き出しは最小化に直してあるので最大化の問題は符号を変える"""
import collections, json, os, statistics as S, sys
D = os.path.dirname(os.path.abspath(__file__)); RT = D + "/../../../"; opt = {}
for l in open(RT + "analysis/coll2017_20261219/raw/miplib2017-v38.solu"):
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="): opt[t[1]] = float(t[2])
R = collections.defaultdict(dict)
for l in open(sys.argv[1]): r = json.loads(l); R[r["p"]].setdefault(r["arm"], {})[r["seed"]] = r
arms = sys.argv[2].split(",") if len(sys.argv) > 2 else sorted({a for v in R.values() for a in v} - {"base"})
def cell(v, base, o):
    v = [r for r in v.values()]
    if not v: return "-"
    if any(r.get("skip") for r in v): return "対象なし"
    if any("bound" not in r for r in v): return "err"
    b = [r["bound"] for r in v]; t = S.median(r["time"] for r in v); s = "/".join(r["status"][:3] for r in v)
    if None in b: return f"None {t:.1f}s {s}"
    c = ""
    if base is not None and o is not None and abs(o - base) > 1e-6 * max(1, abs(o)): c = f" {100 * (S.median(b) - base) / (o - base):+.1f}%"
    return f"{S.median(b):.7g}{'' if len(b) == 1 else f' [{min(b):.6g},{max(b):.6g}]'}{c} {t:.1f}s {s} n{S.median(r['nodes'] for r in v):g}"
print("問題 | 最適 | base | " + " | ".join(arms))
for p, v in sorted(R.items()):
    o = opt.get(p); bs = [r["bound"] for r in v.get("base", {}).values() if r.get("bound") is not None]; b = S.median(bs) if bs else None
    ob = [r["objective"] for a in v.values() for r in a.values() if r.get("objective") is not None]
    if o is not None and ob and min(abs(x + o) for x in ob) < min(abs(x - o) for x in ob): o = -o
    print(p, o, cell(v.get("base", {}), None, o), *(cell(v.get(a, {}), b, o) for a in arms), sep=" | ")
