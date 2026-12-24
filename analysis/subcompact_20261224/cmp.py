"""切と入の比べ: python3 cmp.py res.jsonl スレッド数 [問題の一覧.json]
比は (秒+10) の入/切の相乗平均。種をまたいで問題ごとに平均した対数の比で 95% 区間 (t 分布) を出す。
同じ道筋 = 状態・ノード数・目的値が同じ組。時間切れ・解けなかったものは上限の秒で数える。"""
import json, math, sys
from collections import defaultdict
from scipy.stats import t as tdist
T = int(sys.argv[2]); only = set(json.load(open(sys.argv[3]))) if len(sys.argv) > 3 else None
NOISY = {"mc11", "timtab1", "noswot"}; D = {}
for r in map(json.loads, open(sys.argv[1])):
    if r["threads"] == T and (only is None or r["problem"] in only): D[r["problem"], r["seed"], r["tag"]] = r
ok = lambda r: r["result"].get("status") == "optimal"
sec = lambda r: min(r["result"].get("time") or r["wall"], r["tl"]) if ok(r) else r["tl"]
P = [(p, s) for (p, s, g) in D if g == "off" and (p, s, "on") in D]
L, S1, bad, detail = defaultdict(list), defaultdict(list), [], defaultdict(list); sv = [0, 0]; same = 0
for p, s in P:
    a, b = D[p, s, "off"], D[p, s, "on"]; x, y = sec(a), sec(b); g = math.log((y + 10) / (x + 10))
    sm = all(a["result"].get(k) == b["result"].get(k) for k in ("status", "nodes", "objective")); same += sm
    L[p].append(g); S1[p].append(0.0 if sm else g); sv[0] += ok(a); sv[1] += ok(b)
    u, v = a["result"].get("objective"), b["result"].get("objective")
    if ok(a) and ok(b) and abs(u - v) > 1e-4 * max(1, abs(u)) * 1.01: bad.append((p, s, u, v))
    for g2, r in (("off", a), ("on", b)):
        if r["result"].get("status") in ("crash", "error", None): bad.append((p, s, g2, r["result"].get("status")))
    detail[p].append(f"{x:.1f}{'' if ok(a) else '*'} → {y:.1f}{'' if ok(b) else '*'}" + ("=" if sm else ""))
def ci(d):
    m = [sum(v) / len(v) for v in d.values()]; n = len(m)
    if n < 2: return "-"
    u = sum(m) / n; h = tdist.ppf(.975, n - 1) * math.sqrt(sum((q - u) ** 2 for q in m) / (n - 1) / n)
    return f"{math.exp(u):.3f} [{math.exp(u - h):.3f}, {math.exp(u + h):.3f}] ({n} 問)"
print("| 問題 | 比 | 秒 切 → 入 (種の順、* 未解決、= 同じ道筋) |\n|---|---|---|")
for p in sorted(L, key=lambda p: sum(L[p]) / len(L[p])): print(f"| {p} | {math.exp(sum(L[p]) / len(L[p])):.3f} | {'、'.join(detail[p])} |")
print(f"\n{T}T、{len(P)} 組\n比: {ci(L)}\n同じ道筋を 1 とした比: {ci(S1)} (同じ道筋 {same} 組)\nmc11・timtab1・noswot 抜き: {ci({p: v for p, v in L.items() if p not in NOISY})}")
print(f"解けた数: 切 {sv[0]} / 入 {sv[1]}\n値の食い違い・異常終了: {bad or 'なし'}")
