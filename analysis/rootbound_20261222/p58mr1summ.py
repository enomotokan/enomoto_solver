"""ENOMOTO_T_CUTSEL_MIN_REL=0 (腕 p58mr1_0) と既定 (p58mr1_def) の P58 の比べ: python3 p58mr1summ.py [種 ...] → 標準出力 (表と要約)。
res_p58mr1.jsonl を読む。秒は時間切れを 300 秒として数え、shifted geometric mean (shift 10 秒) の比 (mr0 / def) を出す。
根の下界 (root_bound) が同じ (相対 1e-9) 問題でノード数が一致するかも見る。"""
import json, math, sys
from collections import defaultdict
R = defaultdict(dict)
for l in open("res_p58mr1.jsonl"):
    r = json.loads(l); R[(r["problem"], r["seed"])][r["tag"]] = r["result"]
seeds = [int(s) for s in sys.argv[1:]] or sorted({s for _, s in R})
rows, lg, solved = [], [], {"p58mr1_def": 0, "p58mr1_0": 0}
same_root = same_root_nodes = 0; diff_list = []
for (p, s), d in sorted(R.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    if s not in seeds or "p58mr1_def" not in d or "p58mr1_0" not in d: continue
    a, b = d["p58mr1_def"], d["p58mr1_0"]
    ta = a.get("time") or 300.0; tb = b.get("time") or 300.0
    if a.get("status") != "optimal": ta = 300.0
    if b.get("status") != "optimal": tb = 300.0
    for k, x in (("p58mr1_def", a), ("p58mr1_0", b)): solved[k] += x.get("status") == "optimal"
    lg.append(math.log((tb + 10) / (ta + 10)))
    ra, rb_ = a.get("root_bound"), b.get("root_bound")
    sr = ra is not None and rb_ is not None and abs(ra - rb_) <= 1e-9 * max(1.0, abs(ra))
    if sr:
        same_root += 1
        if a.get("nodes") == b.get("nodes"): same_root_nodes += 1
        else: diff_list.append(p)
    rows.append(f"| {p} | {s} | {a.get('status')} {ta:.1f} | {b.get('status')} {tb:.1f} | {tb/ta if ta else float('nan'):.2f} | {ra} | {rb_} | {a.get('nodes')} | {b.get('nodes')} | {'同' if sr else ''} |")
print("| 問題 | 種 | def (状態 秒) | MIN_REL=0 (状態 秒) | 比 | def 根の下界 | MIN_REL=0 根の下界 | def ノード | MIN_REL=0 ノード | 根が同じ |")
print("|---|---|---|---|---|---|---|---|---|---|")
print("\n".join(rows))
n = len(lg)
print(f"\n- 組 {n}、解けた数 def {solved['p58mr1_def']}・MIN_REL=0 {solved['p58mr1_0']}、秒の sgm 比 (shift 10、時間切れは 300 秒) {math.exp(sum(lg)/n) if n else float('nan'):.3f}")
print(f"- 根の下界が同じ組 {same_root}、うちノード数も同じ {same_root_nodes}。ノード数が違う: {', '.join(diff_list) or 'なし'}")
