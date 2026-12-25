"""「進」の決まり (直近 W ラウンドに相対 e を超える伸びがあれば続ける) の W・e の効き方。progdesk.py と同じログ・同じ始まり。
python3 progsens.py <ログの場所> <res.jsonl...>
伸びる組 = 0.5 の腕で上限の後に相対 1e-4 を超えて伸びた (問題, 種)。取れる割合は伸びる組の平均、余分の秒は伸びない組の合計 (0.5 の腕の合計を併記)。"""
import json, sys
from pathlib import Path
from balance_lib import rd
K = {}
for f in sys.argv[2:]:
    for l in open(f):
        r = json.loads(l)
        if r["tl"] == 300: K.setdefault((r["problem"], r["seed"]), set()).add(r["tag"][-1])
d = Path(sys.argv[1]); X = []
for (p, s), t in sorted(K.items()):
    if len(t) < 2: continue
    q = "" if s == 1 else f"_s{s}"; _, cd = rd(d / f"tf_d_{p}_ours{q}.log.gz"); P, c = rd(d / f"tf_h_{p}_ours{q}.log.gz")
    if not cd or not c or not P: continue
    X.append((p, s, P, next((i for i, x in enumerate(P) if x[0] >= cd["rounds"] - 1), len(P) - 1)))
rel = lambda P, i, j: (P[j][1] - P[i][1]) / max(1, abs(P[j][1]))
G = [x for x in X if rel(x[2], x[3], -1) > 1e-4]; N = [x for x in X if rel(x[2], x[3], -1) <= 1e-4]
def go(P, i, W, e, kind):
    while i < len(P) - 1:
        a = max(0, i - W)
        ok = any(rel(P, k - 1, k) > e for k in range(a + 1, i + 1)) if kind == "どれか" else rel(P, a, i) > e
        if not ok: break
        i += 1
    return i
print(f"伸びる組 {len(G)} 対・伸びない組 {len(N)} 対 (0.5 の腕の余分 {sum(x[2][-1][4] - x[2][x[3]][4] for x in N):.0f} 秒)\n\n| 見方 | W | e | 伸びる組で取れる割合 平均・最低 | 伸びない組の余分の秒 |\n|---|---|---|---|---|")
for kind in ("どれか", "合計"):
    for W in (2, 3, 5, 10):
        for e in (1e-3, 1e-4, 1e-5):
            r = [(P[go(P, i, W, e, kind)][1] - P[i][1]) / (P[-1][1] - P[i][1]) for _, _, P, i in G]
            print(f"| {kind} | {W} | {e:g} | {sum(r) / len(r):.0%}・{min(r):.0%} | {sum(P[go(P, i, W, e, kind)][4] - P[i][4] for _, _, P, i in N):.0f} |")
