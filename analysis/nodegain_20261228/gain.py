"""同じノード数での界の伸び: python3 gain.py  → 問題ごとの表と符号検定。b(N) は「N ノード以下で最後に出た界」。全部最小化の問題か、符号をそろえて見る"""
import gzip, json, re, os, math, statistics as st
K = ["dws008-01"] + json.load(open("pick.json"))["pick"]; S = json.load(open("../rel240g_20261228/solu.json")); G = {}
# 目的値の刻みが 1 の問題 (最後の JSON の界が切り上がる): 両者の界を同じように切り上げる
INT = {"assign1-5-8", "comp21-2idx", "cvs16r128-89", "glass-sc", "opm2-z10-s4", "peg-solitaire-a3", "ns1952667"}
def up(p, v): return math.ceil(v - 1e-6) if p in INT else v
def tr(s, p):
    f = f"logs/{s}_{p}.log.gz"
    if not os.path.exists(f): return None
    V = []; J = None; off = 0; last = None; cl = []; c0 = None
    for l in gzip.open(f, "rt"):
        if s == "o" and (m := re.match(r"MIP: +([\d.]+)s nodes +(\d+) open +(\d+) lb (\S+)", l)):
            t, n = float(m[1]), int(m[2]); c0 = c0 or (cl[-1] if cl else None)
            if last and (t < last[0] - .01 or n < last[1]): off += last[1]  # 木の再スタートで時刻とノードが 0 から数え直される
            last = (t, n); V.append((t, n + off, float(m[4])))
        elif s == "o" and "cut loop done" in l: cl.append(float(l.split()[-1]))
        elif s == "h" and l.startswith("H "): t = l.split(); V.append((float(t[1]), int(t[2]), float(t[3])))
        elif l.startswith("{"): J = json.loads(l)
    V = [v for v in V if math.isfinite(v[2]) and abs(v[2]) < 1e25]
    if J: V.append((J["time"], J["nodes"], J["bound"]))
    # 根の終わり: 最初のノードの前の界。当方は最初の木の前のカットの輪の終わり (定数は最後の根の界との差で足す)
    b0 = J["root_bound"] + (c0 - cl[-1] if c0 is not None and cl else 0) if s == "o" and J else [v[2] for v in V if v[1] <= 1][-1]
    if J: V = [v for v in V if v[2] <= J["bound"] + 1e-6 * max(1, abs(J["bound"]))]  # 途中の待ち行列だけの値 (最後の界より上) は捨てる
    m = b0; W = []
    for t, n, x in V: m = max(m, x); W.append((t, n, up(p, m)))
    return up(p, b0), W, J
def at(V, b0, N): w = [v[2] for v in V if 1 < v[1] <= N]; return w[-1] if w else b0
def hi(V, b0, N): w = [v[2] for v in V if v[1] >= N and v[1] > 1]; return w[0] if w else V[-1][2]  # N を越えた最初の記録 (上から挟む)
print("| 問題 | 参照 | 根の終わり 当方 / HiGHS | 総ノード 当方 / HiGHS | N | b(N) 当方 / HiGHS | 伸び g 当方 / HiGHS | 残りの比 |\n|---|---|---|---|---|---|---|---|"); D = {}
for p in K:
    a, b = tr("o", p), tr("h", p)
    if not a or not b or not a[2] or not b[2]: print("|", p, "| 欠け |"); continue
    r = S[p]["value"] if S.get(p) else None
    if r is None: r = min(a[2]["objective"] or 1e30, b[2]["objective"] or 1e30)
    nm = min(a[1][-1][1], b[1][-1][1])
    for N in [x for x in (100, 300, 1000) if x < nm] + [nm]:
        x, y = at(a[1], a[0], N), at(b[1], b[0], N); g = lambda v, z: (v - z) / (r - z) if abs(r - z) > 1e-9 * max(1, abs(r)) else float("nan")
        xh = hi(a[1], a[0], N); ga, gb, gh = g(x, a[0]), g(y, b[0]), g(xh, a[0]); q = (r - x) / (r - y) if abs(r - y) > 1e-9 * max(1, abs(r)) else float("nan")
        print(f"| {p} | {r:.7g} | {a[0]:.7g} / {b[0]:.7g} | {a[1][-1][1]} / {b[1][-1][1]} | {N}{'*' if N == nm else ''} | {x:.7g} / {y:.7g} | {ga:.3f}〜{gh:.3f} / {gb:.3f} | {q:.3f} |"); D.setdefault(N if N != nm else "最大", []).append((p, ga, gb, q, gh))
def sign(w, l): n = w + l; return min(1, 2 * sum(math.comb(n, k) for k in range(min(w, l) + 1)) / 2 ** n) if n else 1
print()
for N, v in D.items():
    v = [x for x in v if x[0] != "dws008-01"]; w = sum(x[1] > x[2] + .005 for x in v); l = sum(x[1] < x[2] - .005 for x in v); e = [x[3] for x in v if x[3] == x[3] and x[3] > 0]
    w2 = sum(x[4] > x[2] + .005 for x in v); l2 = sum(x[4] < x[2] - .005 for x in v); print(f"   当方に有利に読む (N を越えた最初の記録) と: 大 {w2}・小 {l2} (p={sign(w2, l2):.3f}), 差の中央値 {st.median(x[4]-x[2] for x in v if x[4]==x[4] and x[2]==x[2]):+.3f}")
    print(f"N={N}: {len(v)} 問、伸びが当方 大 {w}・小 {l}・同じ {len(v)-w-l} (符号検定 p={sign(w,l):.3f})、差の中央値 {st.median(x[1]-x[2] for x in v if x[1]==x[1] and x[2]==x[2]):+.3f}、残りの比の幾何平均 {math.exp(st.mean(map(math.log,e))):.3f} ({len(e)} 問)")
