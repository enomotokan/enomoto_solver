"""9 節のまとめ: python3 sum9.py 札...: 既定 d に対する n (count)・g (1)・t (top) の秒の比 (+1 秒)。問題ごとに並べ替えの平均を取り、問題の上でならす。P58 全体は、測っていない問題を比 1 と置いて 58 で割る。道筋の一致は、目的値・下界・ノード数が既定と同じ組の数で見る"""
import json, math, sys
from collections import defaultdict
NM = dict(n="count", g="1", t="top")
def f(L): m = sum(L) / len(L); s = (sum((x - m) ** 2 for x in L) / max(len(L) - 1, 1) / len(L)) ** .5; return f"{math.exp(m):.3f} (±1 誤差 {math.exp(m - s):.3f}〜{math.exp(m + s):.3f})"
for tag in sys.argv[1:]:
    T = defaultdict(dict)
    for l in open(tag + ".jsonl"): r = json.loads(l); T[r["problem"], r["var"]][r["arm"]] = r
    arms = [a for a in "ngt" if any(a in v for v in T.values())]; print("##", tag, len(T), "組", {a: sum(v[a]["time"] for v in T.values() if a in v).__round__(1) for a in ["d"] + arms})
    print(" 既定と状態が違う・誤答の候補", [(k, a) for k, v in T.items() for a in arms if v[a]["status"] != v["d"]["status"] or (v[a]["status"] == "optimal" and abs(v[a]["objective"] - v["d"]["objective"]) > 1.01e-4 * max(1, abs(v["d"]["objective"])))])
    PP = {}
    for a in arms:
        pp = defaultdict(list); vv = defaultdict(list); same = 0
        for (p, q), v in T.items():
            x = math.log((v[a]["time"] + 1) / (v["d"]["time"] + 1)); pp[p].append(x); vv[q].append(x); same += all(v[a][s] == v["d"][s] for s in ("objective", "bound", "nodes"))
        PP[a] = {p: sum(L) / len(L) for p, L in pp.items()}; M = list(PP[a].values())
        print(f" {NM[a]:5} 問題平均の平均 {f(M)}  P58 全体 {math.exp(sum(M) / 58):.4f}  結果が既定と同じ {same}/{len(T)}  並びごと", " ".join(f"{q} {math.exp(sum(L) / len(L)):.3f}" for q, L in vv.items()))
    for p in PP[arms[0]]: print(f"   {p:22}", "  ".join(f"{NM[a]} {math.exp(PP[a][p]):.3f}" for a in arms), " 既定の秒", " ".join("%.1f" % v["d"]["time"] for (q, _), v in T.items() if q == p))
