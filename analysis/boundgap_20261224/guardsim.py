"""守りの置き方の机上: 割合 0.5 の走 (tf_h、300 秒) の CUTTK から、伸びている間だけ延ばす形がどこで止まるかを、守りの位置と台の遅さごとに出す。
python3 guardsim.py <ログの場所>
守り W: 実時間 (ログの秒 × 遅さ) が W × 制限を越えたら止める。手間の止め (求解の始めから 0.5 × 制限 tick 秒) はいつもある。
伸びの残り = (止まった所の LP の値 − 既定の上限で止まった所) / (0.5 の走の終わり − 既定の上限で止まった所)。"""
import glob, gzip, re, sys
from statistics import mean, median
TL = 300.0; R = re.compile(r"^CUTTK round (\d+) obj (\S+) tk (\d+) rows .* total_tk (\d+) secs ([\d.]+)")
runs = []
for f in sorted(glob.glob(sys.argv[1] + "/tf_h_*_ours*.log.gz")):
    a = [(float(m[2]), int(m[3]) * 1e-9, int(m[4]) * 1e-9, float(m[5])) for l in gzip.open(f, "rt", errors="replace") if (m := R.match(l))]
    k = next((i for i in range(1, len(a)) if a[i][2] < a[i - 1][2]), len(a)); a = a[:k]
    if len(a) > 1: runs.append((re.search(r"tf_h_(.*)_ours(.*)\.log", f), a))
def stop(a, W, slow):
    base = None
    for i, (o, tk, tot, s) in enumerate(a):
        if tk <= 0.1 * TL: continue
        if base is None: base = i
        prog = any(a[j][0] - a[j - 1][0] > 1e-4 * max(1, abs(a[j][0])) for j in range(max(1, i - 4), i + 1))
        if not prog or tot > 0.5 * TL or s * slow > W * TL: return base, i
    return base, len(a) - 1
print(f"{len(runs)} 走。実/手間の比 (最後のラウンド): 中央 {median(a[-1][3] / a[-1][2] for _, a in runs):.2f}、最大 {max(a[-1][3] / a[-1][2] for _, a in runs):.2f}")
print("| 台の遅さ | 守り W | 上限を越える走 | 延長 0 の走 | 伸びの残り 平均 | 止まった時の実時間 / 制限: 中央・最大 | 木に 1 割も残らない走 |\n|---|---|---|---|---|---|---|")
for slow in (1.0, 1.5, 1.9):
    for W in (0.5, 0.6, 0.7, 0.8, 0.9, 9.0):
        q, z, t = [], 0, []
        for _, a in runs:
            b, i = stop(a, W, slow)
            if b is None: continue
            t.append(a[i][3] * slow / TL); z += i == b; den = a[-1][0] - a[b][0]
            if den > 1e-4 * max(1, abs(a[b][0])): q.append((a[i][0] - a[b][0]) / den)
        print(f"| {slow} | {W if W < 5 else 'なし'} | {len(t)} | {z} | {mean(q):.0%} ({len(q)} 走) | {median(t):.2f}・{max(t):.2f} | {sum(x > .9 for x in t)} |")
print("\n次のラウンドを見込む守り: 今の実時間 + 直前のラウンドの実時間 > (1 − r) × 制限 で止める")
print("| 台の遅さ | r | 延長 0 の走 | 伸びの残り 平均 | 守りで止まった走 (止まる場所が台の速さで変わる) | 止まった時の実時間 / 制限: 最大 | 木に 1 割も残らない走 |\n|---|---|---|---|---|---|---|")
for slow in (1.0, 1.5, 1.9):
    for r, ahead in ((0.5, False), (0.3, True), (0.2, True), (0.1, True)):
        q, z, t, g = [], 0, [], 0
        for _, a in runs:
            base = None
            for i, (o, tk, tot, s) in enumerate(a):
                if tk <= 0.1 * TL: continue
                if base is None: base = i
                prog = any(a[j][0] - a[j - 1][0] > 1e-4 * max(1, abs(a[j][0])) for j in range(max(1, i - 4), i + 1))
                w = (s + (s - a[i - 1][3] if ahead and i else 0)) * slow > (1 - r) * TL
                if not prog or tot > 0.5 * TL or w: g += prog and tot <= 0.5 * TL; break
            if base is None: continue
            t.append(a[i][3] * slow / TL); z += i == base; den = a[-1][0] - a[base][0]
            if den > 1e-4 * max(1, abs(a[base][0])): q.append((a[i][0] - a[base][0]) / den)
        print(f"| {slow} | {'今の形 (0.5、見込まない)' if not ahead else r} | {z} | {mean(q):.0%} | {g} / {len(t)} | {max(t):.2f} | {sum(x > .9 for x in t)} |")
