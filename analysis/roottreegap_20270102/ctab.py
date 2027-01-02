"""C の表: python3 ctab.py → ctab.md。sciptree.jsonl (力を 1 つ渡した SCIP の木)、logs/tree1_* (当方の木 1T、最適値つき)、ts.json (COPT)。
腕の終わり (節 n、下界 z) について:
  base の節 = base が z に着く節 (着かなければ、base の終わりの節より大きい、の意味で >)。比 = base の節 / n。COPT の節 = COPT が z に着く節 (根なら 0)。
  埋め% = (z − base の節 n での下界) / (COPT の節 n での下界 − base の節 n での下界)。同じ節の数での差のうち、この力で埋まった分。COPT が base より下なら「—」。
木の上がり = 節 n までに、自分の根の終わりの残りの隙間の何 % を木で閉じたか (腕 / 同じ節の数の COPT)。根の差を除いて木だけを比べる。
見積もり = 後ろ半分 (節の数の対数で) の行の、下界 対 log2(節) の傾きから、最適値に着く節の数。"""
import gzip, json, math, re
from common import *
from shape import T, pct
R = {}
for r in map(json.loads, open(D / "sciptree.jsonl")): R[r["problem"], r["arm"]] = r
CP = {p: [(r[1], r[3]) for r in T[p]["copt"] if r[3] is not None] for p in B + C}
def at(c, n): v = [z for m, z in c if m <= n]; return max(v) if v else None
def to(c, z, e): return next((m for m, y in c if y >= z - e), None)
def est(c, o):
    N = c[-1][0]
    if N < 8: return None
    c = [(math.log2(max(m, 1)), z) for m, z in c if m >= math.sqrt(N)]
    if len(c) < 3 or c[-1][1] >= o: return None
    a = sum(x for x, _ in c) / len(c); b = sum(z for _, z in c) / len(c); s = sum((x - a) ** 2 for x, _ in c); k = sum((x - a) * (z - b) for x, z in c) / s if s > 0 else 0
    return 2 ** ((o - c[-1][1]) / k + c[-1][0]) if k > 1e-12 * max(1, abs(o)) and (o - c[-1][1]) / k < 300 else math.inf
def ours(p):
    f = D / f"logs/tree1_{p}.log.gz"
    if not f.exists(): return []
    L = [l for l in gzip.open(f, "rt", errors="replace")]; j = next((json.loads(l) for l in L if l.startswith("{")), None); H = [m.groups() for l in L if (m := re.match(r"TCTRACE outer \S+ solve \S+ restarts (\d+) nodes (\d+) open (\d+) glb (\S+) ub (\S+)", l))]
    if not H or not j: return []
    off = float(H[-1][4]) - j["objective"] if j["objective"] is not None and H[-1][4] != "inf" else float(H[-1][3]) - j["bound"]; return [(int(n), min(float(g) - off, j["bound"])) for r, n, o, g, u in H if r == H[-1][0]] + [(j["nodes"], j["bound"])]
A = ["base", "bfs", "prop", "fsb", "cut", "scut", "hrow"]; A += sorted({a for _, a in R} - set(A)); f = lambda v: "∞" if v == math.inf else "—" if v is None else f"{v:.2g}" if v < 1e9 else f"1e{math.log10(v):.0f}"
if __name__ == "__main__":
    L = ["| 問題 | 腕 | 節 n | 閉じ % | base の節 n | COPT の節 n | 埋め % | base が着く節 (比) | COPT が着く節 | 木の上がり 腕 / COPT | 見積もり (節) |", "|---|---|---|---|---|---|---|---|---|---|---|"]; G = {}; TGW = {}
    for p in C + ["supportcase42"]:
        if (p, "base") not in R: continue
        b = [(t[0], t[1]) for t in R[p, "base"]["tr"]]; o = OPT[p]; e = 1e-7 * max(1, abs(o))
        for a in A + ["当方"]:
            c = ours(p) if a == "当方" else [(t[0], t[1]) for t in R[p, a]["tr"]] if (p, a) in R else []
            if not c: continue
            n, z = c[-1]; zb, zc = at(b, n), at(CP[p], n); bn = to(b, z, e); cn = to(CP[p], z, e); g = (z - zb) / (zc - zb) if zc is not None and zb is not None and zc > zb + e else None; x = bn / n if bn else b[-1][0] / n
            r0 = c[0][1]; k0 = [y for m, y in CP[p] if m == 0][-1]; w = lambda a_, b_: 100 * (min(b_, o) - a_) / (o - a_) if o - a_ > e else float("nan"); tg = (w(r0, z), w(k0, zc)); TGW.setdefault(a, {})[p] = (n,) + tg
            if a != "base": G.setdefault(a, {})[p] = (g, x, bn is not None, z, n)
            L.append(f"| {short(p)} | {a} | {n} | {pct(p, z):.1f} | {pct(p, zb) if zb is not None else float('nan'):.1f} | {pct(p, zc):.1f} | " + ("—" if g is None or a == "base" else f"{100 * g:.0f}") + f" | {bn or '>' + str(b[-1][0])} ({'' if bn else '>'}{x:.2g}) | {'根' if cn == 0 else cn} | {tg[0]:.1f} / {tg[1]:.1f} | {f(est(c, o))} |")
    L += ["", "## 数え", "", "| 腕 | 問 | 埋め 50% 以上 | その問題 | 節の比 2 以上 |", "|---|---|---|---|---|"]
    for a, v in G.items(): w = [p for p, q in v.items() if q[0] is not None and q[0] >= .5]; L.append(f"| {a} | {len(v)} | {len(w)} | {'・'.join(map(short, w))} | {'・'.join(short(p) for p, q in v.items() if q[1] >= 2)} |")
    L += ["", "## 根の差を除いた木の上がり: 腕 ÷ COPT (節 5 以上の問題だけ)", "", "| 腕 | 問 | COPT 以上 | 半分以上 | 中央 |", "|---|---|---|---|---|"]
    for a, v in TGW.items():
        q = sorted(x / y for n, x, y in v.values() if n >= 5 and y > .05 and x == x)
        if q: L.append(f"| {a} | {len(q)} | {sum(x >= 1 for x in q)} | {sum(x >= .5 for x in q)} | {q[len(q) // 2]:.2f} |")
    (D / "ctab.md").write_text("\n".join(L) + "\n"); print("\n".join(L))
