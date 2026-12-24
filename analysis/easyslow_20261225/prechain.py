"""最初の FJ + Local-MIP (PRECHAIN L) が解なしで終わった秒と計を並べる: python3 prechain.py 当方のログ.gz ..."""
import gzip, math, re, sys
R = []; n = 0
for f in sys.argv[1:]:
    t = tot = None; bad = False
    for l in gzip.open(f, "rt", errors="replace"):
        if (m := re.match(r"MIP: PRECHAIN L: 1-thread FJ .*? round ([\d.]+)s \(cap [\d.]+s\): (no )?solution", l)) and t is None: t = float(m[1]); bad = bool(m[2])
        elif m := re.match(r"MIP: solve_mip ends ([\d.]+)s", l): tot = max(tot or 0, float(m[1]))
    n += 1
    if bad and tot: R.append((t / tot, t, tot, f.split("/")[-1].removeprefix("on_").removesuffix(".log.gz")))
for r in sorted(R, reverse=True): print("%.0f%% %.2f / %.1f 秒 %s" % (100 * r[0], *r[1:]))
print(f"{n} 本中 解なし {len(R)} 本、全部なくなった時の (秒+10) の比 (全 {n} 本で)", round(math.exp(sum(math.log((b - a + 10) / (b + 10)) for _, a, b, _ in R) / n), 4))
