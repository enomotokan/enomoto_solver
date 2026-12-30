"""標本の節の先で木が使った手間と、拡張の LP の手間を深さごとに比べる (README 10.1): python3 subsum.py ログ ...  (tree_sub.patch の版、DBG_TREEPS=64)
節は「実行不能か、値が刈り取りの上限以上」なら閉じたとする。元の LP の値だけで刈れる標本は除く。重みは抜いた割合の逆数。"""
import re, sys, collections
for f in sys.argv[1:]:
    S = {}; sub = collections.Counter(); cnt = collections.Counter(); tot = n = 0; left = set(); last = {}
    for l in open(f):
        if l.startswith("N "):
            t = l.split(); w = float(t[3]); tot += w; n += 1
            for i in t[4:]: sub[i] += w; cnt[i] += 1; last[i] = n
        elif l.startswith("TREEPS restart"): S and print("再スタート: 前の木の標本", len(S), "は捨てる"); S = {}; sub.clear(); cnt.clear(); tot = n = 0
        elif l.startswith("TREEPS node"):
            i = l.split()[2]; g = lambda p: float(re.search(p + r" (\S+)", l)[1]); v0, lim = g("v0"), g("limit"); m = re.search(r"glob (None|Some\(([^)]*)\))", l)
            v = float("inf") if m[1] == "None" else float(m[2]); tl = False
            if v0 < lim - 1e-9 * abs(lim): S[i] = dict(d=int(g("depth")), r=int(g("rate")), c=v >= lim, v=min(1, max(0, (v - v0) / (lim - v0))) if lim < 1e29 else 0, w=g("work glob"), n0=n, last=0)
    print(f"{f.split('/')[-1]}: 節の LP {n}、木の手間 {tot:.2e}、節 1 つ {tot / max(n, 1):.2e}、標本 {len(S)}")
    print("  深さ | 標本 | 閉じた | 拡張 LP の手間の平均 | 閉じた節の先の手間の平均 (節数の中央) | 閉じない節の先の平均 | 比")
    for a, b in ((0, 5), (6, 8), (9, 12), (13, 16), (17, 20), (21, 30), (31, 50), (51, 9999), (0, 9999)):
        q = [(i, s) for i, s in S.items() if a <= s["d"] <= b]
        if not q: continue
        c = [(i, s) for i, s in q if s["c"]]; o = [(i, s) for i, s in q if not s["c"]]; W = sum(s["w"] * s["r"] for _, s in q); G = sum(sub[i] * s["r"] for i, s in c); m = sorted(cnt[i] for i, _ in c)
        av = lambda e: sum(sub[i] for i, _ in e) / len(e) if e else 0
        print(f"  {a}-{b} | {len(q)} | {len(c)} | {sum(s['w'] for _, s in q) / len(q):.2e} | {av(c):.2e} ({m[len(m) // 2] if m else '-'}) | {av(o):.2e} | {G / W:.2f}")
