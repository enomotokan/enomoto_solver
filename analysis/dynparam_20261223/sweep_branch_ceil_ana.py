"""天井の比べの集計: python3 sweep_branch_ceil_ana.py <候補: est|lcg|...> <半分の腕> <2 倍の腕> res.jsonl...
値は (秒 + 10)、時間切れは上限の秒。比は 腕 / def。
- 種ごとの比・まとめの比と 95% 区間 (問題で引き直す bootstrap)・道筋が同じ組 (ノード数と目的値が同じ) を 1 と数えた比。
- 問題ごとの良い値: 種ごとに最小の腕 (次の腕との差が 5% 以内・全部時間切れなら「-」)。3 種のうち何種で同じ向きかを出す。
- 同じ道筋の組の散らばり (時間の比の最小・最大) も出す (これより小さい差は得とも損とも言わない、README §4)。"""
import json, math, random, sys
from pathlib import Path
name, H, D = sys.argv[1:4]
P = json.load(open(Path(__file__).with_name("sweep_branch_ceil_probs.json")))[name]
R = {}
for f in sys.argv[4:]:
    for l in open(f):
        r = json.loads(l)
        if r["tag"].startswith("ceil_"): R[r["problem"], r["seed"], r["tag"][5:]] = r
def t(r):
    x = r["result"]; return (min(x["time"], r["tl"]) if x["status"] in ("optimal", "infeasible") else r["tl"]) + 10
def same(a, b):
    a, b = a["result"], b["result"]
    return a["status"] == b["status"] == "optimal" and a["nodes"] == b["nodes"] and a["objective"] == b["objective"]
gm = lambda v: math.exp(sum(v) / len(v))
arms = [H, "def", D]; seeds = (1, 2, 3)
print("| 問題 | " + " | ".join(f"{a} 秒 (種 1/2/3)" for a in arms) + f" | {H}/def | {D}/def | 種ごとの良い値 |\n|---|---|---|---|--:|--:|---|")
L = {H: {}, D: {}}; win = {}; spread = []
for p in P:
    if any((p, s, a) not in R for s in seeds for a in arms): print("欠け", p); continue
    for a in (H, D):
        L[a][p] = [(math.log(t(R[p, s, a]) / t(R[p, s, "def"])), same(R[p, s, a], R[p, s, "def"])) for s in seeds]
        spread += [math.exp(x) for x, k in L[a][p] if k]
    w = []
    for s in seeds:
        v = sorted((t(R[p, s, a]), a) for a in arms)
        w.append(v[0][1] if v[1][0] > 1.05 * v[0][0] else "-")
    win[p] = w
    c = lambda a: "/".join(("TL" if R[p, s, a]["result"]["status"] != "optimal" else f"{t(R[p, s, a]) - 10:.1f}") + ("=" if a != "def" and same(R[p, s, a], R[p, s, "def"]) else "") for s in seeds)
    print(f"| {p} | " + " | ".join(c(a) for a in arms) + f" | {gm([x for x, _ in L[H][p]]):.3f} | {gm([x for x, _ in L[D][p]]):.3f} | {' '.join(w)} |")
random.seed(1)
def ci(B):
    ps = list(B); b = sorted(gm([x for q in random.choices(ps, k=len(ps)) for x in B[q]]) for _ in range(4000)); return b[100], b[3899]
print("\n| 腕 | 種 1 | 種 2 | 種 3 | まとめ [95% 区間] | 同じ道筋を 1 とした比 [95% 区間] | 同じ道筋の組 | 解けた数 (腕/def) |\n|---|--:|--:|--:|---|---|--:|---|")
for a in (H, D):
    B = {p: [x for x, _ in v] for p, v in L[a].items()}; C = {p: [0. if k else x for x, k in v] for p, v in L[a].items()}
    f = lambda Q: f"{gm([x for v in Q.values() for x in v]):.3f} [{ci(Q)[0]:.3f}, {ci(Q)[1]:.3f}]"
    ok = lambda b: sum(R[p, s, b]["result"]["status"] == "optimal" for p in B for s in seeds)
    print(f"| {a} | " + " | ".join(f"{gm([v[i] for v in B.values()]):.3f}" for i in range(3)) + f" | {f(B)} | {f(C)} | {sum(k for v in L[a].values() for _, k in v)}/{3 * len(B)} | {ok(a)}/{ok('def')} |")
print("\n3 種そろって同じ腕が良い問題:", {a: [p for p, w in win.items() if w == [a] * 3] for a in arms})
print("半分・2 倍の向きが種の間で食い違う問題 (def 比の対数の符号、5% 超だけ):", [(a, p) for a in (H, D) for p, v in L[a].items() if max(x for x, _ in v) > math.log(1.05) and min(x for x, _ in v) < -math.log(1.05)])
if spread: print(f"同じ道筋の組の時間の比の散らばり: {min(spread):.3f}〜{max(spread):.3f} ({len(spread)} 組)")
