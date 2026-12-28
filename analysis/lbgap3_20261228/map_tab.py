"""地図 (res_map.jsonl): 既定 lbmdef_1T と組 lbmcmb_1T (DFSBB=0 + 再スタートの守りなし) の比べ。
解けた組は (秒+10) の比、両方時間切れの組は相対ギャップ (|解−下界| / max(|解|,1)) の比べ、最大メモリの比。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open(D / "res_map.jsonl"))}
X = set(open(D / "lbstall19.txt").read().split())
P = list(dict.fromkeys(r[1] for r in R))
def gap(s):
    o, b = s.get("objective"), s.get("bound")
    if o is None or b is None: return float("inf")
    return abs(o - b) / max(abs(o), 1.0)
rows, lr, lx = [], [], []
for p in P:
    a, b = R.get(("lbmdef_1T", p)), R.get(("lbmcmb_1T", p))
    if not a or not b: continue
    sa, sb = a["result"], b["result"]
    t = lambda s: s["time"] if s["status"] == "optimal" else 60.0
    x = math.log((t(sb) + 10) / (t(sa) + 10)); (lx if p in X else lr).append(x)
    ga, gb = gap(sa), gap(sb)
    rows.append((p in X, p, sa["status"][:3], round(t(sa), 1), sb["status"][:3], round(t(sb), 1), ga, gb, sa.get("bound"), sb.get("bound"), a["rss_kb"] // 1024, b["rss_kb"] // 1024))
gm = lambda v: math.exp(sum(v) / len(v)) if v else float("nan")
print(f"P58 (19 問を除く) (秒+10) 比 組/既定: {gm(lr):.3f} ({len(lr)} 問)、19 問: {gm(lx):.3f} ({len(lx)} 問)")
print("\n| 群 | 問題 | 既定 | 組 | 既定 ギャップ | 組 ギャップ | 既定 下界 | 組 下界 | MB 既定/組 |"); print("|---|---|---|---|---|---|---|---|---|")
for g, p, s1, t1, s2, t2, ga, gb, ba, bb, ma, mb in sorted(rows, key=lambda r: (not r[0], r[1])):
    mark = ""
    if s1 == "opt" and s2 == "opt":
        if (t2 + 10) / (t1 + 10) > 1.2: mark = " 害"
        elif (t2 + 10) / (t1 + 10) < 1 / 1.2: mark = " 得"
    elif s1 == "opt" and s2 != "opt": mark = " 害 (解けなくなる)"
    elif s1 != "opt" and s2 == "opt": mark = " 得 (解ける)"
    elif gb < ga * 0.8: mark = " 得"
    elif gb > ga * 1.25: mark = " 害"
    print(f"| {'19' if g else 'P58'} | {p}{mark} | {s1} {t1} | {s2} {t2} | {ga:.4g} | {gb:.4g} | {ba!s:.9} | {bb!s:.9} | {ma}/{mb} |")
