"""根のカットのループの進み: python3 cutloop.py 腕 HiGHSの腕 問題... → 当方: ラウンドごとの本数・LP に残った本数・秒・止まった理由、HiGHS: 5 秒ごとの行の InLp"""
import gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
for p in sys.argv[3:]:
    for q in (0, 1, 2):
        try: t = gzip.open(D / f"logs/{p}_q{q}_{sys.argv[1]}.log.gz", "rt", errors="replace").read().split("TRSTAT: tree start")[0]
        except OSError: continue
        r = re.findall(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep ([\d.]+)s, LP (\d+) iters\), LP rows (\d+) .*?obj ([-\d.e+]+) \(([\d.]+)s\)", t)
        lp = re.search(r"MIP: root LP ([-\d.e+]+) \((\d+) iters, ([\d.]+)s", t); done = re.findall(r"MIP: cut loop done: .*", t); stop = re.findall(r"CUTSTOP.*|MIP: (?:CUTSTOP|cut loop stop|root cut loop stopped).*", t); pr = re.findall(r"cut selection probe.*->.*", t)
        print(f"== {p} q{q}: 根の LP {lp and lp.groups()} ラウンド {len(r)}"); [print("   ", x[:230]) for x in done[:2] + stop[:2] + pr[:1]]
        for x in (r[:4] + r[4::max(1, len(r) // 5)])[:10]: print("    r%s 足した %s / 候補 %s 分離 %ss LP %s 反復 行 %s obj %s (%ss)" % x)
        h = gzip.open(D / f"logs/{p}_q{q}_{sys.argv[2]}.log.gz", "rt").read(); L = [x.split() for x in h.splitlines() if re.match(r"\s+0\s+0\s+0\s+0\.00%", x)]
        print("    HiGHS (秒, 下界, LP の中のカット):", [(x[-1], x[4], x[-4]) for x in L[1:]][:6], "...", (L[-1][-1], L[-1][4], L[-1][-4]) if L else None)
