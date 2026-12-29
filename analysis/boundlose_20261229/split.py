"""負けの元の分け: python3 split.py 結果.jsonl [当方の腕=def] [HiGHS の腕=highs] → 表 (標準出力)。
各走から: 根の LP の値、根の終わり (木の始まり) の秒と g、終わりの g、木のノード数・ノード/秒・LP の反復/ノード、木の中の再スタートの回数。
差 D = g当 − gH を「根 = 根の終わりの g の差」と「木 = 木での g の縮みの差 (H − 当)」に分ける (足すと D)。
g = |z − 下界| / max(1, |z|)。z は最適値 (solu.json)、なければ rel240g の一番良い解。
当方の大域の下界 (1T): `TRSTAT`・木の行の lb は、潜りの途中では待ち行列の値なので、終わりの下界は結果の bound を使う。根の終わりは最後のカットの LP の値 (最初の木の前)。
HiGHS の根の終わりは、ノードが進む前の最後の行 (Proc. ≤ 1) の BestBound。"""
import collections, gzip, json, math, re, sys, statistics as st
from pathlib import Path
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "boundgap_20261224"))
import logparse as L  # noqa: E402
solu = json.load(open(D.parent / "rel240g_20261228/solu.json"))
Z = {p: v["value"] for p, v in solu.items() if v.get("kind") == "opt"}
for l in open(D / "lose.md"):
    m = re.match(r"\| (\S+) \| (\S+)\* \|", l)
    if m: Z[m.group(1)] = float(m.group(2))
def g(p, b): return math.inf if b is None or abs(float(b)) > 1e29 else abs(Z[p] - float(b)) / max(1, abs(Z[p]))
def ours(p, f, bound):
    t = gzip.open(f, "rt", errors="replace").read(); d = dict(nr=0, lp=None, root=None, t=None)
    i = t.find("TRSTAT: tree start"); head = t if i < 0 else t[:i]
    m = re.search(r"TRSTAT: tree start outer ([\d.]+)", t); d["t"] = float(m.group(1)) if m else None
    lp = [float(a) for a, n in re.findall(r"MIP: root LP ([-\d.e+]+) \((\d+) iters", head) if int(n) > 0]
    cr = [float(a) for a in re.findall(r"MIP: cut round \d+: \d+ cuts .*obj ([-\d.e+]+) \(", head)]
    s = 1  # 向き: ログは最小化の向き。値の近いほう
    ref = (cr or lp or [None])[-1]
    if ref is not None and bound is not None and abs(-ref - Z[p]) < abs(ref - Z[p]): s = -1
    d["lp"] = s * lp[0] if lp else None; d["root"] = s * max(cr[-1:] + lp[-1:]) if cr or lp else None
    d["nr"] = len(re.findall(r"TRSTAT: tree start", t)) - 1 if i >= 0 else 0; return d
def highs(p, f):
    h = L.highs(f); pts = h["pts"]; d = dict(nr=0, lp=None, root=None, t=None)
    v = [x for x in pts if abs(x[1]) < 1e29]; tr = next((x for x in pts if x[3] > 1), None); pre = [x for x in v if tr is None or x[0] <= tr[0] and x[3] <= 1]
    it = h["lpit"]; d["lp"] = next((x[1] for x, n in zip(pts, it) if n and n > 0 and abs(x[1]) < 1e29), None)
    if pre: d["root"] = pre[-1][1]; d["t"] = pre[-1][0] if tr else None
    d["nr"] = sum(1 for r in h["restarts"] if d["t"] is not None and r >= d["t"]); d["nroot"] = len(re.findall("inactive integer", gzip.open(f, "rt", errors="replace").read())); return d
if __name__ == "__main__":
    A, B = (sys.argv[2:4] + ["def", "highs"][len(sys.argv[2:4]):]); R = {(r["p"], r["q"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}
    print("| 問題 | 並び | 終わりの g 当/H | 根の LP の g 当/H | 根の終わりの g 当/H | 根の秒 当/H | ノード 当/H | ノード/秒 当/H | 木での縮み 当/H | 再スタート (木) 当/H (H の根) | D = 根 + 木 | 解の g 当/H |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    S = collections.defaultdict(list)
    f4 = lambda x: "-" if x is None or not math.isfinite(x) else f"{x:.4g}"  # noqa: E731
    for (p, q, a), r in R.items():
        if a != A or (p, q, B) not in R: continue
        h = R[p, q, B]; X = [ours(p, D / f"logs/{p}_q{q}_{A}.log.gz", r.get("bound")), highs(p, D / f"logs/{p}_q{q}_{B}.log.gz")]
        E = [g(p, r.get("bound")), g(p, h.get("bound"))]; LPg = [g(p, x["lp"]) for x in X]; RT = [g(p, x["root"]) for x in X]; N = [r.get("nodes", 0), h.get("nodes", 0)]
        TT = [(y["time"] - x["t"]) if x["t"] else 0 for x, y in zip(X, (r, h))]; sp = [n / t if t > 0 else 0 for n, t in zip(N, TT)]; tree = [a - b for a, b in zip(RT, E)]
        S[p].append((E[0] - E[1], RT[0] - RT[1]))
        print(f"| {p} | {q} | {f4(E[0])} / {f4(E[1])} | {f4(LPg[0])} / {f4(LPg[1])} | {f4(RT[0])} / {f4(RT[1])} | " + " / ".join(f"{x['t']:.0f}" if x["t"] else "未" for x in X) + f" | {N[0]} / {N[1]} | {sp[0]:.3g} / {sp[1]:.3g} | {f4(tree[0])} / {f4(tree[1])} | {X[0]['nr']} / {X[1]['nr']} ({X[1]['nroot']}) | {f4(E[0]-E[1])} = {f4(RT[0]-RT[1])} + {f4(E[0]-E[1]-RT[0]+RT[1])} | {f4(g(p, r.get('objective')))} / {f4(g(p, h.get('objective')))} |")
    print("\n| 問題 | 組 | D の平均 | うち根 | うち木 | 負けた組 |\n|---|---|---|---|---|---|")
    for p, v in S.items():
        d, ro = st.mean(x[0] for x in v), st.mean(x[1] for x in v); print(f"| {p} | {len(v)} | {f4(d)} | {f4(ro)} | {f4(d-ro)} | {sum(x[0] > 1e-6 for x in v)} |")
