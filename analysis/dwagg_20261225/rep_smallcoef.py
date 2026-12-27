"""fuzz_smallcoef の 1 つの種を同じプロセスで何度も解き、4T でまれに出る誤答を数える: python3 rep_smallcoef.py 回数 種の始め 種の数 [秒の上限 5]
例 (種 54 の誤答): ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1 PYTHONPATH=<版>/python python3 rep_smallcoef.py 1500 54 1 2>/dev/null
**台が混んでいるときだけ出る誤りがある** (種 54: 同じ台で 4 本同時なら約 13%、1 本だけなら 300 回で 0)。4 コアの台で 4 本同時に回すこと。
判定は fuzz_smallcoef.py の strict と同じ (作った点と、行を満たす HiGHS の解の良い方より悪い「最適」・行を満たさない解・「実行不能」が BAD)。
1 種 1 行の JSON: 種、BAD の回数、結論なしの回数、値ごとの回数、BAD が最初に出た回、調べ済みの覚え書き。求解のログは標準エラーと標準出力に混じるので、行頭が {"seed" の行だけ拾う。"""
import collections, json, sys
from pathlib import Path
src = (Path(__file__).resolve().parents[1] / "highsfix_20261211/fuzz_smallcoef.py").read_text()
exec(src[:src.index("\nif len(sys.argv) > 3")])
N, s0, K = map(int, sys.argv[1:4]); tl = float(sys.argv[4]) if len(sys.argv) > 4 else 5.0
J = []
for s in range(s0, s0 + K):  # 比べ先は子プロセス (fork) で解くので、こちらの求解より前に全部済ませる
    lp, x0 = gen(s, True); obj = lambda x: sum(a * b for a, b in zip(lp[2], x))
    _, _, hx = highs(lp, True); hx = hx and [round(v) if i else v for v, i in zip(hx, lp[3])]
    J.append((s, lp, min([obj(x) for x in (x0, hx) if x and feasible(lp, x, 1e-9)] or [obj(x0)])))
for s, lp, best in J:
    c = collections.Counter(); bad = uns = 0; first = None
    for i in range(N):
        st, v, x = ours(lp, tl); c[f"{st} {None if v is None else round(v, 7)}"] += 1
        if st == "infeasible" or (st == "optimal" and (not feasible(lp, x) or v > best + 1e-6 * (1 + abs(best)))):
            bad += 1; first = i + 1 if first is None else first
        elif st != "optimal": uns += 1
    print("\n" + json.dumps(dict(seed=s, n=N, bad=bad, unsolved=uns, best=best, values=dict(c.most_common(8)), first=first, known=KNOWN.get(s)), ensure_ascii=False), flush=True)
