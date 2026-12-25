"""keep.txt・p58cmp.txt の集計: 問題ごとに腕の秒と幾何平均の比、LCG の役・木の役にいた秒 (LCGTHREAD の t_lcg・t_tree の和) と木へ渡した節の数。python keepsum.py ファイル [問題...]"""
import sys, json, math, collections, gzip, re, os
W = os.path.dirname(os.path.abspath(__file__)); d = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    a = l.split(" ", 1)[0]; j = json.loads(l[l.index("{"):l.index("}") + 1])
    f = f"{W}/log_run/{j['name']}_t{j['th']}_s{j['seed']}_{a}.log.gz"; r = [0, 0, 0, 0]
    if os.path.exists(f):
        for m in re.findall(r"LCGTHREAD: (\{.*\})", gzip.open(f, "rt", errors="replace").read()):
            k = json.loads(m); r = [r[0] + k["t_lcg"], r[1] + k["t_tree"], r[2] + k["tree_clauses"], r[3] + 1]
    d[j["name"]][int(j["seed"]), a] = (j, r)
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x))
for n, v in d.items():
    if sys.argv[2:] and n not in sys.argv[2:]: continue
    arms = sorted({a for _, a in v}); seeds = sorted({s for s, _ in v}); print("==", n)
    for s in seeds: print(s, " | ".join(f"{a} {v[s,a][0]['time']:7.2f} {v[s,a][0]['status'][:4]} {v[s,a][0]['obj']} lcg {v[s,a][1][0]:.1f} tree {v[s,a][1][1]:.0f} cl {v[s,a][1][2]} seg {v[s,a][1][3]}" for a in arms if (s, a) in v))
    for a in arms:
        c = [s for s in seeds if (s, a) in v and (s, "a0") in v]
        print("  ", a, "gm", round(gm([v[s, a][0]["time"] for s in c]), 1), "比", round(gm([(v[s, a][0]["time"] + 1) / (v[s, "a0"][0]["time"] + 1) for s in c]), 3), "lcg比", round(sum(v[s, a][1][0] for s in c) / max(1e-9, sum(v[s, "a0"][1][0] for s in c)), 2))
