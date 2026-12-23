"""候補 N (強分枝の子の LP の反復の上限 SB_ITERMULT) の段 1 の集計 (sbiter_n.md)。python3 sbiter_n_ana.py
読むもの: res_sbiter_n_FinV.jsonl (札 N_half = ITERMULT 2・N_def = 4・N_dbl = 8、15 問 × 種 1〜3、1T・300 秒、48c820c887)。
比 = (腕の秒 + 10) / (def 秒 + 10) の相乗平均 (時間切れは 300 秒、README 4 節)。区間は問題で引き直す bootstrap (2000 回)。
- 道筋が同じ組を 1 とみた比: ノード数が def と同じで両方 optimal の組を 1 とする。
- 問題ごとの最良の腕 (上限の見積もり): 種ごとに、その種を除いた 2 種の平均で腕を選び、選んだ腕の比を使う (一つ抜き)。
  これが 1 に近ければ、問題ごとに上限を変える形の得はあっても測れない大きさ。
- 止まった子: 結果の sbcaplb の行の capped children (上限で止まった子の数、当たる頻度)。"""
import json, math, random, re, collections
from pathlib import Path
D = Path(__file__).resolve().parent
TL = 300.0
R = {}
for l in open(D / "res_sbiter_n_FinV.jsonl"):
    r = json.loads(l)
    R[(r["problem"], r["seed"], r["tag"])] = r
t = lambda res: min(res.get("time") or TL, TL) if res["status"] in ("optimal", "infeasible") else TL
cap = lambda r: int(m.group(1)) if (m := re.search(r"capped children (\d+)", r.get("sbcaplb") or "")) else 0
gm = lambda x: math.exp(sum(math.log(v) for v in x) / len(x))


def boot(byp):
    ps = list(byp); v = []
    for _ in range(2000):
        v.append(gm([x for p in random.choices(ps, k=len(ps)) for x in byp[p]]))
    v.sort(); return v[50], v[1949]


random.seed(1)
probs = sorted({p for p, _, _ in R})
seeds = sorted({s for _, s, _ in R})
ARMS = ["N_half", "N_dbl"]
q = lambda p, s, a: (t(R[(p, s, a)]["result"]) + 10) / (t(R[(p, s, "N_def")]["result"]) + 10)
same = lambda p, s, a: (lambda x, y: x["status"] == y["status"] == "optimal" and x.get("nodes") == y.get("nodes"))(R[(p, s, a)]["result"], R[(p, s, "N_def")]["result"])
fmt = lambda byp: f"{gm([x for v in byp.values() for x in v]):.3f} [{boot(byp)[0]:.3f}, {boot(byp)[1]:.3f}]"
out = ["| 腕 / def | 比 [95%] | 道筋が同じ組を 1 とみた比 [95%] | 道筋が同じ組 | 解けた (def → 腕) |", "|---|---|---|---|---|"]
for a in ARMS:
    m = {p: [q(p, s, a) for s in seeds] for p in probs}
    m1 = {p: [1.0 if same(p, s, a) else q(p, s, a) for s in seeds] for p in probs}
    ns = sum(same(p, s, a) for p in probs for s in seeds)
    sd = sum(R[(p, s, "N_def")]["result"]["status"] == "optimal" for p in probs for s in seeds)
    sa = sum(R[(p, s, a)]["result"]["status"] == "optimal" for p in probs for s in seeds)
    out.append(f"| {a} | {fmt(m)} | {fmt(m1)} | {ns} | {sd} → {sa} |")
# 問題ごとの最良の腕 (一つ抜き)
best = {}
for p in probs:
    best[p] = []
    for s in seeds:
        oth = [x for x in seeds if x != s]
        sc = {a: gm([(t(R[(p, x, a)]["result"]) + 10) for x in oth]) for a in ["N_half", "N_def", "N_dbl"]}
        a = min(sc, key=sc.get)
        best[p].append(1.0 if a == "N_def" else q(p, s, a))
out.append(f"| 問題ごとに選ぶ (一つ抜き) | {fmt(best)} | | | |")
out += ["", "| 問題 | 止まった子 def (種平均) | half 比 (種 1・2・3) | dbl 比 (種 1・2・3) | def 秒 (種 1・2・3) |", "|---|---|---|---|---|"]
for p in probs:
    c = sum(cap(R[(p, s, "N_def")]) for s in seeds) / len(seeds)
    out.append(f"| {p} | {c:.0f} | " + " ".join(f"{q(p, s, 'N_half'):.2f}{'=' if same(p, s, 'N_half') else ''}" for s in seeds)
               + " | " + " ".join(f"{q(p, s, 'N_dbl'):.2f}{'=' if same(p, s, 'N_dbl') else ''}" for s in seeds)
               + " | " + " ".join(f"{t(R[(p, s, 'N_def')]['result']):.0f}" for s in seeds) + " |")
print("\n".join(out))
