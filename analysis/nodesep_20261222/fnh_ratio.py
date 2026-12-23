"""fnh の P58 1T の時間の比を 3 通りに出す (HEAD5 の依頼 2026-12-23): python3 fnh_ratio.py res_p58fnh_Fnaw.jsonl ...
sg10 の比 = 問題ごとの (fnh の秒 + 10) / (def の秒 + 10) の幾何平均 (時間切れは 300 秒)。区間は問題を引き直すブートストラップの 95% (2 万回、種 0)。
- 動いた N 問: def と fnh でノード数が違う問題だけ。
- 58 問 (実測): 全問の実測の比 (道筋が同じ問題の揺れも入る)。
- 道筋が同じ組を 1: ノード数が同じ問題の比を 1 にして 58 問で平均。"""
import json, math, random, sys
TL = 300


def ci(l):
    r = random.Random(0); b = sorted(math.exp(sum(r.choice(l) for _ in l) / len(l)) for _ in range(20000))
    return f"{math.exp(sum(l) / len(l)):.3f} [{b[500]:.3f}, {b[19499]:.3f}] (n {len(l)})"


t = lambda x: min(x["time"], TL) if x["status"] == "optimal" else TL
for f in sys.argv[1:]:
    by = {(r["problem"], r["arm"]): r["result"] for r in map(json.loads, open(f))}
    P = sorted({p for p, a in by if (p, "def") in by and (p, "fnh") in by})
    lr = {p: math.log((t(by[(p, "fnh")]) + 10) / (t(by[(p, "def")]) + 10)) for p in P}
    mv = [p for p in P if by[(p, "def")].get("nodes") != by[(p, "fnh")].get("nodes")]
    print(f"{f}: 動いた {len(mv)} 問 {ci([lr[p] for p in mv])}; {len(P)} 問の実測 {ci(list(lr.values()))}; 道筋が同じ組を 1 {ci([lr[p] if p in mv else 0.0 for p in P])}")
    print("  道筋が同じ問題の実測の比の幾何平均:", f"{math.exp(sum(lr[p] for p in P if p not in mv) / max(1, len(P) - len(mv))):.3f}")
