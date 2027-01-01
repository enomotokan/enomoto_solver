"""13.10 節: 「木の残りが c / p より短ければ回さない」を木の始めから全部の試しに効かせたら、を今ある記録に後から当てはめる (python3 ut4fix.py)。
木の重みはログにないので、残りの手間は既定の実際の残り 4 × (既定の秒 − 試しの始め) で代える = 見積もりが完全に当たる場合。時間切れの既定は残り無限大。
最初の c は記録にないので、上の限り min(木の始めの秒, 最初の試しまでの木の手間) を使う (省く側に甘い)。一度省けば残りは減る一方で c・p は変わらないので、その後も全部省く。"""
import collections, json, math, re
P = re.compile(r"-> (no proof|proved|stopped) at stage (.), work [\d.]+ \(([\d.]+)s\).*?tries (\d+) hits (\d+) spent ([\d.]+) of ([\d.]+),.*\(([\d.]+)s\)\s*$", re.M)
ok = lambda r: r["status"] in ("optimal", "infeasible"); lt = lambda t: math.log(t + 10)
def load(f):
    G = collections.defaultdict(dict)
    for r in map(json.loads, open(f)): G[r["problem"], r["perm"], r["seed"]][r["arm"]] = r
    return {k: g for k, g in G.items() if "1" in g and "off" in g}
def sim(k, g, mul=1.0):
    """試しの列 [(結果, 秒, 始めの秒, 省くか, 余裕 = 残り ÷ (c/p))]"""
    if not g["1"]["tries"] and not g["1"]["secs"]: return []
    try: M = P.findall(open("log/ut4/%s_%s_s%d_1.txt" % k).read())
    except FileNotFoundError: return []
    O = [g[a] for a in ("off", "off2") if a in g]; T = math.exp(sum(map(lt, (r["time"] for r in O))) / len(O)) - 10 if all(map(ok, O)) else math.inf
    out, n, h, c, cut = [], 0, 0, None, False
    for res, _, s, n2, h2, sp, now, end in M:
        s, now, t = float(s), float(now), float(end) - float(s)
        if c is None: c = min((g["1"]["tree"] or [4, t])[1], now)
        m = 4 * max(T - t, 0) * mul / max(c * (n + 2) / (h + 1), 1e-9); cut = cut or m < 1; out.append((res, s, t, cut, m))
        if res != "stopped": c = max(s, 1e-9)
        n, h = int(n2), int(h2)
    return out
for f, nm in (("ut4_b2.jsonl", "b2"), ("ut4_b.jsonl", "b")):
    G = load(f); print("==", nm, len(G)); tot = collections.defaultdict(lambda: [0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0]); E = collections.Counter(); bad = 0
    for k, g in G.items():
        S = sim(k, g); bad += len(S) != g["1"]["tries"]; O = [g[a] for a in ("off", "off2") if a in g]; b = sum(lt(r["time"]) for r in O) / len(O); T = math.exp(b) - 10
        c = "時間切れ" if not all(map(ok, O)) else "<30" if T < 30 else "30-300"; v = tot[c]; v[10] += bool(S)
        for i, x in enumerate(S):
            j = i > 0
            if x[0] == "proved": v[8] += 1; v[9] += x[3]
            else: v[2 * j] += 1; v[2 * j + 1] += x[3]; v[4 + 2 * j] += x[1]; v[5 + 2 * j] += x[1] * x[3]
        cut = sum(x[1] for x in S if x[3]); al = bool(S) and all(x[3] for x in S); t1 = g["1"]["time"]
        E["実測"] += lt(t1) - b
        for a in (0.25, 1.0): E[f"省いた秒 × {a} だけ縮む"] += lt(max(t1 - a * cut, 0)) - b; E[f"同 × {a}、全部省いた走は 1"] += 0 if al else lt(max(t1 - a * cut, 0)) - b
        for a in (0.25, 1.0): E[f"試しの秒を全部 × {a} 引くと"] += lt(max(t1 - a * sum(x[1] for x in S), 0)) - b
        E["省いた走の数"] += any(x[3] for x in S); E["全部省いた走の数"] += al
    print("数違いの走", bad)
    for c, v in tot.items(): print(c, "走", v[10], "| 1 回目の外れ", v[0], "省", v[1], "秒", round(v[4], 1), "省", round(v[5], 1), "| 後の外れ", v[2], "省", v[3], "秒", round(v[6], 1), "省", round(v[7], 1), "| 当たり", v[8], "省", v[9])
    N = 174; B = globals().setdefault('B', {}); B[nm] = E
    for q, e in E.items(): print(" ", q, round(math.exp(e / N), 4) if "数" not in q else e)
print("6 並びの平均", *(f"{q} {math.exp((B['b'][q] + B['b2'][q]) / 348):.4f} /" for q in B["b"] if "数" not in q))
G = load("ut4_a.jsonl"); print("== a", len(G)); H = []
for k, g in G.items():
    S = sim(k, g); i = next((i for i, x in enumerate(S) if x[0] == "proved"), None)
    if i is not None: H.append((min(x[4] for x in S[: i + 1]), k, S[i][3], sum(x[0] == "proved" for x in S), sum(x[0] == "proved" and x[3] for x in S)))
print("当たりのある走", len(H), "最初の当たりがなくなる", sum(h[2] for h in H), "当たり", sum(h[3] for h in H), "なくなる", sum(h[4] for h in H))
for h in sorted(H)[:8]: print(h)
