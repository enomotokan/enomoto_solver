"""ab.py の AB の結果のまとめ: python3 rcsum.py <jsonl ...>。問題ごとに、組の数、最適の数 (既定・札)、時間の比 (札 ÷ 既定、1 秒ずらしの幾何平均。時間切れは上限の秒のまま)、札の勝ち・負け (10% と 1 秒を超える差)、打ち切った従の数 ÷ 従の数"""
import json, math, sys
from collections import defaultdict
for f in sys.argv[1:]:
    d = defaultdict(dict)
    for l in open(f):
        r = json.loads(l); d[r["p"], r["q"], r["sd"]][r["arm"]] = r
    g = defaultdict(list)
    for (p, q, s), v in d.items():
        if len(v) == 2: g[p].append((q, s, v["A"], v["B"]))
    print(f.split("/")[-1], sum(map(len, g.values())), "組"); al = []
    for p, x in sorted(g.items()):
        L = [math.log((b["t"] + 1) / (a["t"] + 1)) for _, _, a, b in x]; al.append(sum(L) / len(L))
        w = sum(b["t"] < a["t"] / 1.1 and a["t"] - b["t"] > 1 for _, _, a, b in x); m = sum(b["t"] > a["t"] * 1.1 and b["t"] - a["t"] > 1 for _, _, a, b in x)
        tr = [h for *_, b in x for h in b["tr"]]
        bad = [(q, s, a["st"], b["st"], a["z"], b["z"]) for q, s, a, b in x if a["st"] == b["st"] == "optimal" and abs(a["z"] - b["z"]) > 1e-4 * max(1, abs(a["z"])) or {a["st"], b["st"]} - {"optimal", "time_limit"}]
        print(f"{p:28s} {len(x)} 最適 {sum(a['st'] == 'optimal' for _, _, a, _ in x)}→{sum(b['st'] == 'optimal' for *_, b in x)} 比 {math.exp(al[-1]):.3f} 勝 {w} 負 {m} 打切 {sum(h[1] for h in tr)}/{len(tr)}", bad or "")
    print("問題ごとの比の幾何平均", round(math.exp(sum(al) / len(al)), 3))
