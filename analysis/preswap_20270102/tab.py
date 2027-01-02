"""段 1 の判定と表: python3 tab.py s1.jsonl [全部] → 候補の表。隙間 = |最適 − 下界| ÷ max(1, |最適|)。秒は並列なので出さない。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
S = {}
for l in open(D.parents[1] / "scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="): S[t[1]] = (t[0][1:-1], float(t[2]))
    elif len(t) >= 2: S[t[1]] = (t[0].strip("="), None)
S |= {p: (v["kind"], v.get("value")) for p, v in json.load(open(D.parent / "rel240g_20261228/solu.json")).items() if p not in S}
H = {r["p"]: r for r in map(json.loads, open(D / "mkb.jsonl"))}
def load(f):
    R = {}
    for r in map(json.loads, open(f)): R[r["p"], r["arm"], r["seed"]] = r
    return R
def ref(p, rs):
    v = S.get(p, (None, None))[1]
    o = [r["objective"] for r in rs if r.get("objective") is not None]
    return v if v is not None else (o[0] if o else None)
solved = lambda r: r["status"] in ("optimal", "infeasible")
def gap(r, o): return None if o is None or r.get("bound") is None else abs(o - r["bound"]) / max(1, abs(o))
def judge(p, a, b):
    """+1 = b が良い、-1 = b が悪い、0 = 差なし"""
    o = ref(p, [a, b])
    if solved(a) != solved(b): return 1 if solved(b) else -1
    if solved(a):
        x, y = a.get("work"), b.get("work")
        return 0 if x is None or y is None or max(x, y) < 3 else 1 if y <= x * .67 else -1 if x <= y * .67 else 0
    x, y = gap(a, o), gap(b, o)
    if x is None or y is None: return 0 if (x is None) == (y is None) else (1 if x is None else -1)
    return 0 if abs(x - y) < 1e-3 else 1 if y <= .8 * x else -1 if x <= .8 * y else 0
if __name__ == "__main__":
    R = load(sys.argv[1]); P = sorted({k[0] for k in R}); n = {1: [], 0: [], -1: []}; bad = []
    for p in P:
        a, b = R.get((p, "a", 1)), R.get((p, "b", 1))
        if not a or not b: continue
        o = ref(p, [a, b])
        for r in (a, b):
            if solved(r) and r.get("objective") is not None and o is not None and abs(r["objective"] - o) > 2e-4 * max(1, abs(o)) + 1e-6: bad.append((p, r["arm"], r["objective"], o))
            if r["status"] not in ("optimal", "infeasible", "time_limit", "feasible"): bad.append((p, r["arm"], r["status"], str(r.get("err"))[-80:]))
        n[judge(p, a, b)].append((p, a, b, o))
    f = lambda v: "—" if v is None else f"{v:.6g}"
    def cell(r, o):
        z = r.get("size1") or ("—",) * 3
        return (f"{f(r.get('work'))} / {r.get('nodes')}節" if solved(r) else f"TL 隙間 {f(gap(r, o))} / {r.get('nodes')}節") + f" | {z[0]}×{z[1]}・{z[2]} | {f(r.get('lp0'))} → {f(r.get('cut0'))}"
    print(f"組 {sum(map(len, n.values()))}: b が良い {len(n[1])}、b が悪い {len(n[-1])}、差なし {len(n[0])}。解けた数 a {sum(solved(x[1]) for v in n.values() for x in v)}、b {sum(solved(x[2]) for v in n.values() for x in v)}")
    for k, t in ((1, "b が良い候補"), (-1, "b が悪い候補")) + (((0, "差なし"),) if len(sys.argv) > 2 else ()):
        print(f"\n### {t}\n\n| 問題 | 腕 | 手間 (tick 秒) / 節 | 最後の根の LP の大きさ | 根の LP → カットの後 |\n|---|---|---|---|---|")
        for p, a, b, o in n[k]: print(f"| {p} | a | {cell(a, o)} |\n| | b ({H[p]['pre_s']}秒) | {cell(b, o)} |")
    print("\n値の食い違い・落ち:", bad)
