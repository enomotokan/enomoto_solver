"""screen.jsonl とログから、1 反復あたりの秒の比の表と、問題ごとの段の内訳 (当方 / HiGHS、µs/反復) を出す。使い方: python3 tab.py [問題 ...]"""
import gzip, json, re, sys, os
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D + "/../lpiter_20261127"); import phtab
R = {}
for l in open(D + "/screen.jsonl"): r = json.loads(l); R.setdefault(r["p"], {})[r["arm"]] = r
def ours(p):
    ph = {}; it = 0; w = 0
    for l in gzip.open(f"{D}/logs/{p}_ours.log.gz", "rt"):
        m = re.match(r"\s+([a-z_0-9()]+)\s+([\d.]+)ms\s+[\d.]+% of wall", l)
        if m: ph[m[1]] = ph.get(m[1], 0) + float(m[2]) / 1e3
        m = re.match(r"PROF_PHASES_EXT wall=([\d.]+)ms iters=(\d+)", l)
        if m: w += float(m[1]) / 1e3; it += int(m[2])
    return ph, it, w
if len(sys.argv) > 1:
    for p in sys.argv[1:]: o, i, w = ours(p); h = R[p]["hph"]; phtab.table(o, i, h["phases"], h["iters"], p); print(f"(当方の計時外 {1e6*(w-sum(o.values()))/i:.0f} µs/反復)\n")
else:
    L = [(a["us"] / h["us"], p, a, h) for p, v in R.items() if (a := v.get("ours")) and (h := v.get("hph")) and "us" in a and "us" in h]
    print("| 問題 | 行 × 列 (非零) | 当方 反復・秒・状態 | HiGHS 反復・秒・状態 | µs/反復 当方 / HiGHS | 比 |\n|---|---|---|---|---|---:|")
    for q, p, a, h in sorted(L, key=lambda t: -t[0]): print(f"| {p} | {a['m']} × {a['n']} ({a['nnz']}) | {a['iters']}・{a['secs']:.1f}・{a['status']} | {h['iters']}・{h['secs']:.1f}・{h['status']} | {a['us']:.0f} / {h['us']:.0f} | {q:.2f} |")
    print("取れていない:", [p for p in R if p not in {t[1] for t in L}])
