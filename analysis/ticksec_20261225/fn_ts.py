"""関数ごとの標本 (perf) を LU とそれ以外の双対に分け、手間の LU の分 (lu + lum)・LP の分 (lp + lpit) と比べる。python3 fn_ts.py 結果.jsonl ... [--top 問題]"""
import json, re, sys
a = sys.argv[1:]; top = None
if "--top" in a:
    i = a.index("--top"); top = a[i + 1]; del a[i:i + 2]
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
BUILD = re.compile(r"Markowitz|factorize|FtLu::new|RowOwners|find_best|Bucket|eliminate")
LU = re.compile(r"FtLu|LuFactors|EtaFile|Markowitz|SegCol|lu::|RowOwners|basis_kernel")
LP = re.compile(r"slope_intercept_dual|DseState|simplex::(?!lu|mip_lp|crossover)|update_after_pivot")
rows = []
for f in a:
    for l in open(f):
        r = json.loads(l)
        if not r["tk"]:
            continue
        d = [0.0] * 9; cpu = 0.0
        for k, v in r["tk"].items():
            if k.split(":")[-1] in ("dual", "primal", "dse"):
                cpu += v[1]
                for i in range(9):
                    d[i] += v[5][i]
        s = {"build": 0.0, "lu": 0.0, "lp": 0.0}
        for k, v in r["fn"].items():
            s["build" if BUILD.search(k) else "lu" if LU.search(k) else "lp" if LP.search(k) else "x"] = s.get("build" if BUILD.search(k) else "lu" if LU.search(k) else "lp" if LP.search(k) else "x", 0) + v
        t = [W[i] * d[i] * 1e-9 for i in range(9)]
        if cpu > 1:
            rows.append((r["problem"], cpu, s["lu"] + s["build"], s["build"], t[7] + t[8], s["lp"], t[0] + t[6], d[6], r))
if top:
    r = next(x[-1] for x in rows if x[0] == top)
    for k, v in list(r["fn"].items())[:32]:
        print(f"{v:8.2f}  {'LU' if LU.search(k) or BUILD.search(k) else 'LP' if LP.search(k) else '-'}  {k}")
    sys.exit()
print("| 問題 | 単体法の CPU 秒 | LU の秒 (うち組み立て) | LU の手間 | 比 | LU 以外の秒 | その手間 | 比 | µs/反復 |\n|---|---|---|---|---|---|---|---|---|")
for p, c, l, b, tl, s, ts, it, _ in sorted(rows, key=lambda e: -e[5] / max(e[6], 1e-9)):
    print(f"| {p} | {c:.1f} | {l:.1f} ({b:.1f}) | {tl:.1f} | {l / max(tl, 1e-9):.2f} | {s:.1f} | {ts:.1f} | {s / max(ts, 1e-9):.2f} | {1e6 * c / max(it, 1):.0f} |")
