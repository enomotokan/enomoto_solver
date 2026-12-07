"""集計: python analysis/prelcgleaf_20261207/summ.py [res2_s0.jsonl] → 標準出力。
問題・スレッド数ごとに pre (PRELCG=1) と preq (=1q) を並べ、解く秒・状態と、前処理の LCG の診断 (PRELCG: の行) を出す:
葉に着いた数 (答え待ち)・葉の LP の数 (証明の行で閉じた / 証明なしで閉じた / 解 / 確かめられない)・葉の LP の秒・学んだ節 (長さ 1 / 2 / それより長い)・
前処理の LCG の解・前処理の中で閉じたか・回ごとの [手間, 成果, 葉の LP, 葉の LP の秒]。最後に誤答 (同じ問題の最適値の食い違い) を数える。"""
import json, sys, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res2_s0.jsonl"):
    r = json.loads(l); R[(r["problem"], r["cfg"])] = r
probs = list(dict.fromkeys(p for p, _ in R))
bad = []
for th in ("t1", "t4"):
    print(f"## {th[1]}T\n")
    print("| 問題 | 腕 | 状態・秒 | 葉 (答え待ち) | 葉の LP: 証明 / 証明なし / 解 / 不明 | 葉の LP 秒 | 学んだ節 1/2/長 | 解 | 閉じた | 回ごとの [予算 / 使った手間, 成果, 葉の LP, 秒] |")
    print("|---|---|---|---|---|---:|---|---|---|---|")
    for p in probs:
        for arm in ("pre", "preq"):
            r = R.get((p, f"{arm}_{th}"))
            if not r: continue
            x = r["result"]; g = x.get("prelcg") or {}
            # 回ごとの記録は [予算, 使った, 成果, 葉の LP, 秒] (直す前の版は予算なしの 4 つ)
            pr = " ".join((f"[{r[0]:.2e} / {r[1]:.2e}, {r[2]:.3f}, {int(r[3])}, {r[4]:.3f}]" if len(r) == 5 else f"[{r[0]:.2e}, {r[1]:.3f}, {int(r[2])}, {r[3]:.3f}]") for r in g.get("per_round", []))
            print(f"| {p} | {arm} | {x['status']} {x['time']:.1f} | {g.get('leaves')} ({g.get('pending')}) | {g.get('leaf_lps')}: {g.get('leaf_proofs')} / {g.get('leaf_closed_noproof')} / {g.get('leaf_sols')} / {g.get('leaf_unknown')} | {g.get('leaf_lp_secs', 0):.3f} | {'/'.join(map(str, g.get('learned', [])))} | {g.get('sol')} | {g.get('closed_opt') or g.get('infeasible')} | {pr} |")
        a, b = R.get((p, f"pre_{th}")), R.get((p, f"preq_{th}"))
        if a and b and a["result"]["status"] == b["result"]["status"] == "optimal":
            oa, ob = a["result"]["objective"], b["result"]["objective"]
            if abs(oa - ob) > 1e-6 * max(1, abs(oa)): bad.append((p, th, oa, ob))
    ks = [p for p in probs if (p, f"pre_{th}") in R and (p, f"preq_{th}") in R]
    t = lambda r: r["result"]["time"] if r["result"]["status"] == "optimal" else r["tl"]
    m = sum(math.log((t(R[(p, f'preq_{th}')]) + 10) / (t(R[(p, f'pre_{th}')]) + 10)) for p in ks) / len(ks)
    print(f"\n- ずらし 10 秒の幾何平均比 preq / pre ({len(ks)} 問): {math.exp(m):.3f}\n")
print(f"誤答・食い違い {len(bad)}: {bad}")
