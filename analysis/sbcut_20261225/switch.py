"""切り替えの判断の当たり外れ (暫定解の打ち切り値の走)。
真 = 同じ手間 (Rc の 4 倍まで) の後の下界: カットの再開 (a・c のそれぞれ) と 既定の木 (t) のどちらが高いか。差が残りの隙間 (最適 − 始め) の 0.1% 以下は「同」。
予測 (1) 1 回目の強分枝の最良の上がり ÷ その手間 と、1 回目の再開したカットの伸び ÷ 手間。 (2) カットの側を、直前の根のカットのループの伸び ÷ Rc にしたもの。"""
import json
from collections import defaultdict, Counter
from pathlib import Path
import re
R = defaultdict(dict)
for r in map(json.loads, open(Path(__file__).with_name("res.jsonl"))):
    if r["ub"] == "inc": R[r["problem"]][r["arm"]] = r
C = {k: Counter() for k in ("1a", "1c", "2a", "2c", "常にカット a", "常にカット c")}; pr = []
print("| 問題 | 隙間 | 前のループの伸び | 強分枝: 上がり/手間/上がり 0/不明/候補 | 1 回目のカット 伸び/手間 (a) (c) | 終わり a / c / t (隙間の%) | 木は 予測の上がりの何倍 | 真 a, c | 予測 1, 2 |")
for p, q in R.items():
    if any(a not in q or not q[a]["start"] for a in "act") or not q["t"]["tree"]: continue
    s = q["a"]["start"]; z0 = s["z"]; gap = s["sense"] * q["a"]["best"] - z0
    if gap <= 0: continue
    st = lambda a: [x for x in q[a]["steps"] if "work" in x]
    end = {a: (max([x["z1"] for x in st(a)] + [z0]) - z0) / gap * 100 for a in "ac"}; end["t"] = (max([x[1] for x in q["t"]["tree"]] + [z0]) - z0) / gap * 100
    sb = next((x for x in st("c") if x["kind"] == "sb"), None); cc = next((x for x in st("c") if x["kind"] == "cut"), None); ca = next((x for x in st("a")), None)
    if not sb or not ca: print("|", p, "| 手がない"); continue
    i = {k: float(v) for k, v in re.findall(r"(cands|tried|zero|unk|rise): ([\d.e+-]+)", sb["info"])}
    g1 = (ca["z1"] - ca["z0"]) / ca["work"] if ca["work"] else 0
    gc = (cc["z1"] - cc["z0"]) / max(cc["work"] - sb["work"], 1e-9) if cc else 0
    g2 = max(z0 - q["a"]["rootlp"], 0) if q["a"]["rootlp"] is not None else 0
    gs = i["rise"] / sb["work"]; eps = 1e-9 * max(1, abs(z0))
    P = {"1": "木" if gs > max(g1, gc) + eps else "カット" if max(g1, gc) > gs + eps else "同", "2": "木" if gs > g2 + eps else "カット" if g2 > gs + eps else "同"}
    T = {a: "カット" if end[a] > end["t"] + 0.1 else "木" if end["t"] > end[a] + 0.1 else "同" for a in "ac"}
    for a in "ac":
        for k in "12": C[k + a]["同" if T[a] == "同" else "当" if T[a] == P[k] else "外"] += 1
        C["常にカット " + a]["同" if T[a] == "同" else "当" if T[a] == "カット" else "外"] += 1
    r = i["rise"] / gap * 100; pr.append((r, end["t"], p))
    print("|", p, f"| {gap:.4g} | {g2/gap*100:.2f}% | {r:.3f}%/{sb['work']:.2f}/{i['zero']:.0f}/{i['unk']:.0f}/{i['tried']:.0f} | {(ca['z1']-ca['z0'])/gap*100:.2f}%/{ca['work']:.2f} {(cc['z1']-cc['z0'])/gap*100 if cc else 0:.2f}%/{(cc['work']-sb['work']) if cc else 0:.2f} | {end['a']:.2f} / {end['c']:.2f} / {end['t']:.2f} | {end['t']/r if r>1e-7 else float('nan'):.2f} | {T['a']}, {T['c']} | {P['1']}, {P['2']} |")
for k, v in C.items(): print(k, dict(v))
rank = lambda v: {i: sum(y < x for y in v) + (sum(y == x for y in v) - 1) / 2 for i, x in enumerate(v)}
a, b = rank([x[0] for x in pr]), rank([x[1] for x in pr]); n = len(pr); m = (n - 1) / 2
c = sum((a[i] - m) * (b[i] - m) for i in range(n)) / (sum((a[i] - m) ** 2 for i in a) * sum((b[i] - m) ** 2 for i in b)) ** .5
print("強分枝の上がりと木の伸びの順位相関", n, round(c, 2), "強分枝の上がりが 0 なのに木は伸びた", [x[2] for x in pr if x[0] < 1e-6 and x[1] > 0.1], "上がりがあるのに木は伸びない", [x[2] for x in pr if x[0] > 0.1 and x[1] < x[0] * 0.1])
