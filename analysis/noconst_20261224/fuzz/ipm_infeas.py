"""lp_fuzz_vs_highs.py の `interior` の誤りの確かめ: python3 ipm_infeas.py <作業木> <回数> → 誤る種ごとに HiGHS の状態・その点の破れ・当方の simplex と auto・interior の状態。
種の番号は lp_fuzz_vs_highs.py と同じ。"""
import collections, contextlib, os, sys
W = sys.argv[1]; REP = int(sys.argv[2]); sys.path[:0] = [W + "/python", W + "/scripts"]
sys.argv = ["x", "0"]
import lp_fuzz_vs_highs as F, highspy
@contextlib.contextmanager
def quiet():
    a, b, n = os.dup(1), os.dup(2), os.open("/dev/null", 1); os.dup2(n, 1); os.dup2(n, 2)
    try: yield
    finally: os.dup2(a, 1); os.dup2(b, 2); [os.close(x) for x in (a, b, n)]
def viol(lp):
    """目的を 0 にして HiGHS に点を出させ、境界と行の破れの最大を返す (点があれば実行可能)"""
    lo, up, c, rows, rlo, rup = lp; h = highspy.Highs(); h.setOptionValue("output_flag", False); I = highspy.kHighsInf
    for l, u in zip(lo, up): h.addVar(max(l, -I), min(u, I))
    for r, l, u in zip(rows, rlo, rup): h.addRow(max(l, -I), min(u, I), len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); x = h.getSolution().col_value
    v = [max(l - y, y - u) for l, u, y in zip(lo, up, x)]
    for r, l, u in zip(rows, rlo, rup): a = sum(k * x[j] for j, k in r); v += [l - a, a - u]
    return h.modelStatusToString(h.getModelStatus()), max(v)
tot = collections.Counter()
for s in range(500):
    lp = F.gen(s)
    if any(len(r) == 0 for r in lp[3]): continue
    hs, _ = F.highs(lp)
    if hs not in ("Optimal", "Unbounded"): continue
    with quiet(): o = [F.ours(lp, "interior")[0] for _ in range(REP)]
    if "infeasible" in o:
        with quiet(): e = [F.ours(lp, k)[0] for k in ("simplex", "auto", "ipm_crossover")]
        print(s, "HiGHS", hs, "目的 0 の点", *viol(lp), "| interior", dict(collections.Counter(o)), "| simplex・auto・ipm_crossover", *e, flush=True); tot[tuple(e)] += 1
print("誤る種の数", sum(tot.values()), dict(tot))
