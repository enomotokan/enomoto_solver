"""数えの集計。python3 sum_c.py res_c.jsonl  (p58.txt があれば P58 の内外を分ける)"""
import collections, json, re, sys
R = [json.loads(l) for l in open(sys.argv[1])]; sys.path.insert(0, "../cbcimpl_20261029")
try: from probs import P58
except Exception:
    P58 = {r["problem"].split("__")[0] for r in map(json.loads, open("../perm_rcmulti_20261227/res_k.jsonl"))}
P58 = set(P58); print("問題", len(R), "終わり方", dict(collections.Counter(r["end"] for r in R)), "| P58 の問題", sum(r["problem"] in P58 for r in R))
gen = [r for r in R if r["a"] or r["b"]]; print("一般の整数列があった問題 (探りが動いた)", len(gen))
def f(r):
    c = [e for e in r["a_cols"] if float(e[1]) != 0]; z = [e for e in r["a_cols"] if float(e[1]) == 0]
    b = [tuple(map(int, re.search(r"one side refuted (\d+), both (\d+), hull bounds (\d+)", l).groups())) for l in r["b"]]
    up = sum(float(m[2]) - float(m[1]) > 1e-6 * max(1, abs(float(m[1]))) for l in r["b"] if (m := re.search(r"LP (\S+) -> (\S+) ", l)))
    return len(c), len(z), sum(x[0] for x in b), sum(x[2] for x in b), up, sum(x[1] for x in b)
for t, S in (("P58", [r for r in gen if r["problem"] in P58]), ("外", [r for r in gen if r["problem"] not in P58])):
    X = [(r, f(r)) for r in S]
    print(f"== {t}: 動いた {len(X)} | a 目的に効く列で締まり {sum(x[0] > 0 for _, x in X)} 問 {sum(x[0] for _, x in X)} 列, 効かない列で {sum(x[1] > 0 for _, x in X)} 問 {sum(x[1] for _, x in X)} 列 | b 片側矛盾 {sum(x[2] > 0 for _, x in X)} 問 {sum(x[2] for _, x in X)} 列, 共通の締め {sum(x[3] > 0 for _, x in X)} 問 {sum(x[3] for _, x in X)} | b で LP 上昇 {sum(x[4] > 0 for _, x in X)} 問")
    for r, x in X:
        if any(x): print("  ", r["problem"], "a費用", x[0], "aほか", x[1], "b片側", x[2], "b共通", x[3], "b上昇", x[4], "両側", x[5], "根LP", r["lp"], "カット後", r["cut"], r["end"])
