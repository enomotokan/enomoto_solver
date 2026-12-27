"""確かめ用の標準の組 (P58 の ×1・q1・q2、1T・種 1・60 秒) で、新しい版を基準の版と比べる (README.md の頭)。
python3 qstd.py 新しい版の res.jsonl [札 (既定 qstd_new)]
基準: a378c588fe + 006e1c4a6c の ALNSSR の差分 (README.md の 4) の既定 (×1 は res_os_t1.jsonl の種 1・札 os_def、q1・q2 は res_oq_t1.jsonl)。HiGHS 1.16.1 は res_hg_t1.jsonl。
比は (秒+10) の幾何平均 (時間切れは上限の秒)、95% は問題を 10000 回引き直した bootstrap (種 1、3 通りのときは同じ問題の 3 本を一緒に引く)。"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent
def load(f, tag=None, seed=1):
    return {r["problem"]: r for r in map(json.loads, open(D / f if not Path(f).is_absolute() else f)) if r["seed"] == seed and (tag is None or r["tag"] == tag)}
ok = lambda r: r["result"]["status"] in ("optimal", "Optimal")
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
base = load("res_os_t1.jsonl", "os_def"); base.update(load("res_oq_t1.jsonl"))
hg = load("res_hg_t1.jsonl"); new = load(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "qstd_new")
ps = sorted({p.split("__")[0] for p in hg})
def ratio(pairs):
    # 引き直しは問題ごと (3 通りをまとめるときも、同じ問題の ×1・q1・q2 は一緒に引く)
    g = {}
    for a, c in pairs: g.setdefault(a["problem"].split("__")[0], []).append(math.log((sec(c) + 10) / (sec(a) + 10)))
    ks = sorted(g); n = sum(len(v) for v in g.values()); rnd = random.Random(1); bs = []
    for _ in range(10000):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s) / len(s)))
    bs.sort(); return math.exp(sum(x for v in g.values() for x in v) / n), bs[249], bs[9749], n
for name, ref in [("基準 (a378c588fe+ALNSSR)", base), ("HiGHS 1.16.1", hg)]:
    allp = []
    for v in ["", "__q1", "__q2"]:
        pairs = [(ref[p + v], new[p + v]) for p in ps if p + v in new and p + v in ref]; allp += pairs
        if pairs:
            g, lo, hi, n = ratio(pairs)
            print(f"新 / {name} {v or '×1'}: {g:.3f} [{lo:.3f}, {hi:.3f}] n={n} 解けた {sum(ok(a) for a, _ in pairs)}→{sum(ok(c) for _, c in pairs)}")
    if allp:
        g, lo, hi, n = ratio(allp); print(f"新 / {name} 3 通り: {g:.3f} [{lo:.3f}, {hi:.3f}] n={n}")
bad = [(k, base[k]["result"]["objective"], r["result"]["objective"]) for k, r in new.items() if k in base and ok(r) and ok(base[k])
       and abs(base[k]["result"]["objective"] - r["result"]["objective"]) > 1e-6 * max(1, abs(base[k]["result"]["objective"]))]
print("目的値の食い違い (両方解けた):", bad)
