"""縮みの集計: python3 tab.py [all]。大きさは (行 + 列) と非零。足した目的の行 1 本・その非零も数に入る。
縮み = 腕 ÷ a。1 割以上 = 行・列・非零のどれかが a の 0.9 以下 (かつ行の増えは別に見る)。前処理で終わった問題は縮み 0 とする"""
import json, sys, collections
R = {}
for r in map(json.loads, open("res.jsonl")): R[r["p"], r["arm"]] = r
P = sorted({k[0] for k in R}); K = ("rows", "cols", "nz"); LU = json.load(open("lu.json"))
def rat(p, a, b="a"):
    x, y = R.get((p, a)), R.get((p, b))
    if not x or not y or y["st"] != "ok": return None
    if x["st"].startswith("前処理で終わる"): return (0, 0, 0)
    return tuple(x[k] / max(1, y[k]) for k in K) if x["st"] == "ok" else None
S = collections.OrderedDict(b="上限 U", c="両方", f="上限 F")
for a, n in S.items():
    V = {p: rat(p, a) for p in P if rat(p, a)}; print(n, "数えた", len(V), "| 1 割以上縮む", sum(min(v) <= .9 for v in V.values()), "| 半分以下", sum(min(v) <= .5 for v in V.values()), "| 変わらない (0.1% 以内)", sum(all(abs(x - 1) <= 1e-3 for x in v) for v in V.values()), "| 非零が 1 割以上増える", sum(v[2] >= 1.1 for v in V.values()))
V = [p for p in P if rat(p, "c", "b")]; w = [p for p in V if min(rat(p, "c", "b")) <= .9]; print("両方が上限だけより 1 割以上縮む", len(w), "/", len(V), w)
print("ok でない", [(p, a, r["st"]) for (p, a), r in R.items() if r["st"] != "ok"])
f = lambda p, a: "-" if (p, a) not in R else R[p, a]["st"] if R[p, a]["st"] != "ok" else "{rows}/{cols}/{nz} ({sec:.1f})".format(**R[p, a])
print("| 問題 | 目的の列 | L | U (60 秒) | F | 何もなし 行/列/非零 (秒) | 上限 U | 両方 | 上限 F |\n|---|---|---|---|---|---|---|---|---|")
key = lambda p: min([min(rat(p, a)) for a in S if rat(p, a)] or [9])
for p in sorted(P, key=key):
    if len(sys.argv) < 2 and key(p) > .9: continue
    q = LU[p]; print("|", p, "|", R[p, "a"]["ncost"], "|", " | ".join(f"{q[k]:.6g}" for k in "LUF"), "|", " | ".join(f(p, a) for a in "abcf"), "|")
