"""木の中の大域的な固定 (手元のログだけの見積もり): python3 gfix_log.py res.jsonl ログの置き場 札 種 スレッド数
木に入った後の暫定解ごとの `global fixed integers X of N (newly K since the root LP)` から、最後の再スタートの後の木で最初と最後の固定の割合を出す。
最後の暫定解の後に進む固定は見えない。整数列だけ。"""
import gzip, json, re, sys
f, L, tag, sd, T = sys.argv[1:6]; rows = []; none = []
for r in map(json.loads, open(f)):
    if r["tag"].replace("sc_", "") != tag or r["seed"] != int(sd) or r["result"]["nodes"] < 50: continue
    h = None; a = []; dim = None
    for l in gzip.open(f"{L}/{r['tag']}_{r['problem']}_s{sd}_t{T}.log.gz", "rt", errors="replace"):
        if m := re.search(r"SHRINK root LP end:.*free columns (\d+) of (\d+)", l): dim = (int(m[1]), int(m[2])); a = []
        elif m := re.search(r"global fixed integers (\d+) of (\d+) \(newly (\d+)", l): h = tuple(map(int, m.groups()))
        elif (m := re.search(r"new incumbent \S+ at node (\d+) \(([\d.]+)s\)", l)) and h:
            a.append((int(m[1]), float(m[2])) + h); h = None
    t = r["result"]["time"]; w = [x for x in a if x[0] > 0] or a
    (rows if w else none).append((r["problem"], t, r["result"]["nodes"], dim, w))
print("| 問題 | 秒 | ノード | 根の LP の時の固定列 | 木の始めの整数の固定 | 最後の暫定解での固定 (ノード) |\n|---|---|---|---|---|---|")
g = lambda x: x[2] / max(1, x[3])
for p, t, n, d, w in sorted(rows, key=lambda x: -g(x[4][-1])):
    print(f"| {p} | {t:.0f} | {n} | {1 - d[0] / d[1] if d else float('nan'):.2f} | {g(w[0]):.2f} | {g(w[-1]):.2f} ({w[-1][0]}) |")
print(f"\n木のある問題 {len(rows) + len(none)}、暫定解の行のないもの {len(none)}: {' '.join(x[0] for x in none)}")
v = [g(x[4][-1]) for x in rows]; tt = sum(x[1] for x in rows)
print(f"最後の固定の割合: 問題の平均 {sum(v) / len(v):.3f}、秒で重みを付けた平均 {sum(g(x[4][-1]) * x[1] for x in rows) / tt:.3f}")
# 上限: 木の手間のうち割合 c が列に比例し、固定された分 (最後の暫定解での割合) が木の始めから全部消えるとしたときの (秒+10) の比 (木のない問題は 1)
import math
allp = {r["problem"] for r in map(json.loads, open(f)) if r["tag"].replace("sc_", "") == tag and r["seed"] == int(sd)}
print("| 列に比例する手間の割合 c | (秒+10) の比の上限 (全問) |\n|---|---|")
for c in (1, .5, .3, .2, .1, .05):
    print(f"| {c:.0%} | {math.exp(sum(math.log((x[1] * (1 - c * g(x[4][-1])) + 10) / (x[1] + 10)) for x in rows) / len(allp)):.4f} |")
