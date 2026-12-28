"""問題の選び方 (結果を見る前に決めた): rel240g の 600 秒 (元の並び・相対ギャップ 1e-4) で、当方も HiGHS も時間切れ、両者の下界が有限、
両者のノードが 200 以上、solu.json に参照値がある問題を母集団とし、random.Random("nodegain") で 15 問を引く。dws008-01 は調べ済みなので母集団から外し、別に載せる。
4T の回を使う (1T はまだ全部そろっていない)。下界の大小は選びに使わない。"""
import json, glob, random, collections
D = collections.defaultdict(dict)
for f in sorted(glob.glob("../rel240g_20261228/res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["perm"] == 0 and r["gap"] == 1e-4 and r["th"] == 4: D[r["problem"]][r["solver"]] = r
S = json.load(open("../rel240g_20261228/solu.json")); P = []
for p, v in sorted(D.items()):
    if p == "dws008-01" or len(v) < 2 or S.get(p) is None: continue
    if all(r["status"] == "time_limit" and r["bound"] is not None and abs(r["bound"]) < 1e20 and (r["nodes"] or 0) >= 200 for r in v.values()): P.append(p)
random.Random("nodegain").shuffle(P); K = sorted(P[:15]); json.dump(dict(pool=sorted(P), pick=K), open("pick.json", "w"), indent=0)
print("240 問のうち両方そろった", sum(len(v) == 2 for v in D.values()), "母集団", len(P)); [print(p, S[p], {k: (r["bound"], r["nodes"]) for k, r in D[p].items()}) for p in K]
