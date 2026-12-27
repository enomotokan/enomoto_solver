"""STARTMAP の計測の集計: python3 sum.py 結果.jsonl... 。(スレッド, 秒の上限) ごとに on/off の (秒+10) の比 (幾何平均)・95% 区間 (問題ごとに並びの対数比を平均し、t の代わりに 1.96)、
解けた数、時間切れの解と下界 (元の問題の向きのまま。違いのある走だけ)、最大メモリの比を出す"""
import json, math, sys, collections
D = {}
for f in sys.argv[1:]:
    for d in map(json.loads, open(f)):
        if d["rc"] != -15: D[d["t"], d["lim"], d["v"], d["p"], d["arm"]] = d  # -15 は自分で止めた走
def gm(L):  # L: 問題 -> 対数比の並び
    a = [sum(x) / len(x) for x in L.values()]; n = len(a)
    if not n: return "-"
    m = sum(a) / n; s = math.sqrt(sum((x - m) ** 2 for x in a) / (n - 1) / n) if n > 1 else 0
    return f"{math.exp(m):.3f} [{math.exp(m-1.96*s):.3f}, {math.exp(m+1.96*s):.3f}] ({n} 問)"
fm = lambda x: "-" if x is None else f"{x:.8g}"
for t, lim in sorted({k[:2] for k in D}, key=lambda k: (int(k[0]), int(k[1]))):
    K = sorted({k[2:4] for k in D if k[:2] == (t, lim)}); K = [k for k in K if (t, lim, *k, "off") in D and (t, lim, *k, "on") in D]
    T, M, B = (collections.defaultdict(list) for _ in range(3)); V = collections.defaultdict(dict); sv = collections.Counter(); bad, diff, both, same = [], [], 0, 0
    for v, p in K:
        a, b = D[t, lim, v, p, "off"], D[t, lim, v, p, "on"]; x, y = a["res"], b["res"]
        for d in (a, b):
            if d["rc"] or d["panic"] or d["fail"]: bad.append((p, v, d["arm"], d["rc"], d["panic"], d["fail"]))
        if a["rss"] and b["rss"]: M[p].append(math.log(b["rss"] / a["rss"]))
        if not x or not y: continue
        ox, oy = x["st"] == "optimal", y["st"] == "optimal"; sv["off"] += ox; sv["on"] += oy
        l = math.log((min(y["secs"], float(lim)) + 10) / (min(x["secs"], float(lim)) + 10)); T[p].append(l); V[v][p] = [l]
        if ox and oy:
            B[p].append(l); both += 1
            if abs(x["obj"] - y["obj"]) > 1e-4 * max(1, abs(x["obj"])): bad.append((p, v, "値が違う", x["obj"], y["obj"]))
        eq = all(x[k] == y[k] for k in ("st", "obj", "best_bound", "nodes")); same += eq
        if not eq or a["rss"] and abs(b["rss"] / a["rss"] - 1) > .15:
            diff.append(f"| {p} {v} | {b['kept'][0]}/{b['kept'][1]} | {x['st'][:4]} {x['secs']:.1f} | {y['st'][:4]} {y['secs']:.1f} | {math.exp(l):.2f} | {fm(x['obj'])} → {fm(y['obj'])} | {fm(x['best_bound'])} → {fm(y['best_bound'])} | {x['nodes']} → {y['nodes']} | {a['rss']} → {b['rss']} |")
    print(f"\n## {t}T {lim} 秒: 組 {len(K)}、結果が全く同じ組 {same}\n\n- 比 on/off (全部): {gm(T)}\n- 比 (両方解けた {both} 組): {gm(B)}\n- 解けた数 off {sv['off']} / on {sv['on']}\n- 最大メモリの比: {gm(M)}\n- 異常: {bad or 'なし'}\n")
    for v, L in sorted(V.items()): print(f"- {v}: 比 {gm(L)}")
    print("\n| 問題 | kept 主/サブ | off | on | 比 | 解 off → on | 下界 off → on | 節 | メモリ MB |\n|---|---|---|---|---:|---|---|---|---|"); print("\n".join(diff))
