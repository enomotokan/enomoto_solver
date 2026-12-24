"""P58 の比べの集計。python3 ana_p58.py res.jsonl... > ana_p58.md
比 = (pred 秒 + 10)/(def 秒 + 10) の相乗平均 (解けなければ 300 秒)。区間は問題を単位にした再抽出 2000 回。
「同じ道筋」= 状態・ノード数・目的値が同じ組。「1 とみた比」はその組を 1 とした比。"""
import json, math, random, sys
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[(r["seed"], r["problem"], r["tag"])] = r
OK = ("optimal", "infeasible"); random.seed(1)
t = lambda x: min(x.get("time") or 300, 300) if x["status"] in OK else 300
gm = lambda v: math.exp(sum(v) / len(v)); S = {}
print("| 種 | 問題 | 切 状態 秒 ノード | 入 状態 秒 ノード | 比 |\n|---|---|---|---|---|")
for (s, p, a) in sorted(R):
    if a != "pred" or (s, p, "def") not in R: continue
    x, y = R[(s, p, "def")]["result"], R[(s, p, "pred")]["result"]
    same = x["status"] in OK and all(x.get(k) == y.get(k) for k in ("status", "nodes", "objective"))
    mis = x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-6 * max(1, abs(x["objective"]))
    lr = math.log((t(y) + 10) / (t(x) + 10)); S.setdefault(s, []).append((p, lr, same, x["status"] in OK, y["status"] in OK, mis))
    if not same or abs(lr) > .05: print(f"| {s} | {p}{' (同じ道筋)' if same else ''} | {x['status']} {x.get('time') or 0:.1f} {x.get('nodes')} | {y['status']} {y.get('time') or 0:.1f} {y.get('nodes')} | {math.exp(lr):.3f}{' 値が違う' if mis else ''} |")
def line(s, v):
    by = {}
    for q in v: by.setdefault(q[0], []).append(q[1])
    ps = list(by); b = sorted(gm([x for p in random.choices(ps, k=len(ps)) for x in by[p]]) for _ in range(2000))
    print(f"| {s} | {len(v)} ({sum(q[2] for q in v)}) | {sum(q[3] for q in v)} / {sum(q[4] for q in v)} | {gm([q[1] for q in v]):.4f} | {b[50]:.3f}〜{b[1949]:.3f} | {gm([0 if q[2] else q[1] for q in v]):.4f} | {sum(q[5] for q in v)} |")
EX = {"mc11", "timtab1", "noswot"}
for name, ex in (("全部", set()), ("mc11・timtab1・noswot を除く", EX), ("さらに 10teams を除く (参考)", EX | {"10teams"})):
    print(f"\n{name}\n\n| 種 | 組 (同じ道筋) | 解けた 切 / 入 | 比 | 95% 区間 | 同じ道筋を 1 とみた比 | 値の食い違い |\n|---|---|---|---|---|---|---|")
    T = {s: [q for q in v if q[0] not in ex] for s, v in S.items()}
    for s, v in T.items(): line(s, v)
    if len(T) > 1: line("まとめ", [q for v in T.values() for q in v])
sm = [q[1] for v in S.values() for q in v if q[2]]
print(f"\n同じ道筋の組だけの比: {gm(sm):.4f} ({len(sm)} 組)")
