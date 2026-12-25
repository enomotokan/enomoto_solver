"""`n` の待つ長さから初めの k ラウンドの手間を除く形の机上 (SWEEP-CUTS の案 (2))。割合 0.5 の走の CUTTK に当てる。python3 progsim2.py <ログの場所>
待つ長さ = (最後に上がった時 − 初めの k ラウンドの終わり)。k = 0 が今の `n`。"""
import glob, gzip, re, sys
from collections import defaultdict
from statistics import mean
TL = 300.0; R = re.compile(r"^CUTTK round (\d+) obj (\S+) tk (\d+) rows .* total_tk (\d+) secs ([\d.]+)"); runs = []
for f in sorted(g for h in ("tq_h", "tn_h") for g in glob.glob(f"{sys.argv[1]}/{h}_*_ours*.log.gz")):
    a = [(float(m[2]), int(m[3]) * 1e-9, int(m[4]) * 1e-9, float(m[5])) for l in gzip.open(f, "rt", errors="replace") if (m := R.match(l))]
    k = next((i for i in range(1, len(a)) if a[i][2] < a[i - 1][2]), len(a)); a = a[:k]
    if len(a) > 2: runs.append((re.search(r"t[qn]_h_(.*?)_ours", f)[1], a))
print(len(runs), "走 (上限に着いた走だけ数える)\n| 除くラウンド | 着いた走 | 得の残り (問題ごとの平均) | 半分以上残る問題 | 延長の手間 | 1 回も延びない走 | 残らない問題 |\n|---|---|---|---|---|---|---|")
for k in (0, 1, 2):
    Q, ex, full, n, z = defaultdict(list), 0, 0, 0, 0
    for p, a in runs:
        base = next((i for i, x in enumerate(a) if x[1] > .1 * TL), None)
        if base is None or base == len(a) - 1: continue
        n += 1; best, last = a[0][0], a[0][1]; off = a[min(k, len(a) - 1)][1] if k else 0.0
        for i, x in enumerate(a):
            if x[0] - best > 1e-9 * max(1, abs(x[0])): best, last = x[0], x[1]
            if i >= base and (x[1] - last >= max(last - off, 0) or x[1] > .5 * TL or x[3] > .9 * TL): break
        z += i == base; ex += a[i][1] - a[base][1]; full += a[-1][1] - a[base][1]; den = a[-1][0] - a[base][0]
        if den > 1e-3 * (a[-1][0] - a[0][0]): Q[p].append((a[i][0] - a[base][0]) / den)
    M = {p: mean(q) for p, q in Q.items()}
    print(f"| {k} | {n} | {mean(M.values()):.0%} | {sum(m >= .5 for m in M.values())} / {len(M)} | {ex / full:.0%} | {z} | {'・'.join(f'{p} {m:.0%}' for p, m in M.items() if m < .5)} |")
r = [(p, a[1][1] - a[0][1], (a[-1][1] - a[1][1]) / max(1, len(a) - 2)) for p, a in runs]
print("初めの 1 ラウンドの手間が以後の平均の 3 倍を超える走:", sorted({(p, round(x, 1), round(y, 1)) for p, x, y in r if x > 3 * y})[:12])
