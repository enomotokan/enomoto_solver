"""当方の既定 (ours)・1e-14 未満を捨てる形 (tiny)・HiGHS (hph) の、反復・秒・µs/反復・x_B の更新で触った非零の表。python3 tinytab.py"""
import gzip, json, os, re
D = os.path.dirname(os.path.abspath(__file__)); R = {}
for l in open(D + "/screen.jsonl"): r = json.loads(l); R.setdefault(r["p"], {})[r["arm"]] = r
def nz(p, a):
    t = gzip.open(f"{D}/logs/{p}_{a}.log.gz", "rt").read(); s = n = 0
    for w, x in zip(re.findall(r"PROF_PHASES_EXT wall=\S+ iters=(\d+)", t), re.findall(r"xb_alpha_nnz/iter=([\d.]+)", t)): s += int(w) * float(x); n += int(w)
    return s / max(n, 1)
print("| 問題 | 反復 既定 / 捨てる / HiGHS | 秒 (*は時間切れ) | µs/反復 | FTRAN の結果の非零 既定 → 捨てる |\n|---|---|---|---|---|")
for p, v in R.items():
    if "tiny" not in v: continue
    L = [v[a] for a in ("ours", "tiny", "hph")]
    print(f"| {p} | " + " / ".join(str(r["iters"]) for r in L) + " | " + " / ".join(f"{r['secs']:.1f}{'' if r['status']=='Optimal' else '*'}" for r in L) + " | " + " / ".join(f"{r['us']:.0f}" for r in L) + f" | {nz(p,'ours'):.0f} → {nz(p,'tiny'):.0f} |")
