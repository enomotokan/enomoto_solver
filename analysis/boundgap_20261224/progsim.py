"""伸びの測り方と手間の止めの数え方の机上: 割合 0.5 の走の CUTTK に当てる。python3 progsim.py <ログの場所> <札 (tf_h・tq_h)>
測り方 obj: 1 ラウンドの伸び > 1e-4 × |目的値| (今。定数項に左右される)。rise(e): 窓 5 ラウンドの伸び > e × ループの始めからの伸び (定数項・尺度によらない)。
止め start: 求解の始めから 0.5 × 制限 (今)。loop: ループの始めから 0.5 × 制限。実時間の守りはどちらも 0.9 × 制限。"""
import glob, gzip, re, sys
from collections import defaultdict
from statistics import mean
TL = 300.0; R = re.compile(r"^CUTTK round (\d+) obj (\S+) tk (\d+) rows .* total_tk (\d+) secs ([\d.]+)")
runs = []
for f in sorted(glob.glob(f"{sys.argv[1]}/{sys.argv[2]}_*_ours*.log.gz")):
    a = [(float(m[2]), int(m[3]) * 1e-9, int(m[4]) * 1e-9, float(m[5])) for l in gzip.open(f, "rt", errors="replace") if (m := R.match(l))]
    k = next((i for i in range(1, len(a)) if a[i][2] < a[i - 1][2]), len(a)); a = a[:k]
    if len(a) > 1: runs.append((re.search(rf"{sys.argv[2]}_(.*)_ours", f)[1], a))
def prog(a, i, how):
    if how == "obj": return any(a[j][0] - a[j - 1][0] > 1e-4 * max(1, abs(a[j][0])) for j in range(max(1, i - 4), i + 1))
    return a[i][0] - a[max(0, i - 5)][0] > how * (a[i][0] - a[0][0])
print(f"{len(runs)} 走\n| 測り方 | 手間の止め | 伸びの残り: 対の平均 | 問題ごとの平均の平均 | 半分以上残る問題 | 延長の手間 合計 (0.5 の走 = 100%) | 残らない問題 |\n|---|---|---|---|---|---|---|")
for how in ("obj", .2, .1, .05, .02, .01):
    for lim in ("start", "loop"):
        Q, ex, full = defaultdict(list), 0, 0
        for p, a in runs:
            base = next((i for i, x in enumerate(a) if x[1] > .1 * TL), None)
            if base is None: continue
            i = base
            while i < len(a) - 1 and prog(a, i, how) and (a[i][2] if lim == "start" else a[i][1]) <= .5 * TL and a[i][3] <= .9 * TL: i += 1
            ex += a[i][1] - a[base][1]; full += a[-1][1] - a[base][1]; den = a[-1][0] - a[base][0]
            if den > 1e-3 * (a[-1][0] - a[0][0]): Q[p].append((a[i][0] - a[base][0]) / den)
        M = {p: mean(q) for p, q in Q.items()}; A = [x for q in Q.values() for x in q]
        print(f"| {how if how == 'obj' else f'rise({how})'} | {lim} | {mean(A):.0%} ({len(A)}) | {mean(M.values()):.0%} | {sum(m >= .5 for m in M.values())} / {len(M)} | {ex / full:.0%} | {'・'.join(p for p, m in M.items() if m < .5)} |")
# 値の要らない形 (HEAD5): 最後に上がった時までの手間と同じだけ、上がらない手間が続いたら止める。上がりは許容 tol × max(1, 始めからの伸び) を越えたときだけ数える
print("\n| 上がりの許容 | 伸びの残り: 対の平均 | 問題ごとの平均の平均 | 半分以上残る問題 | 延長の手間 | 残らない問題 |\n|---|---|---|---|---|---|")
for name, tol in (("1e-6 (LP の許容)", 1e-6), ("1e-9", 1e-9), ("1e-4", 1e-4)):
    Q, ex, full = defaultdict(list), 0, 0
    for p, a in runs:
        base = next((i for i, x in enumerate(a) if x[1] > .1 * TL), None)
        if base is None: continue
        best, last = a[0][0], a[0][1]
        for i, x in enumerate(a):
            if x[0] - best > tol * max(1, x[0] - a[0][0]): best, last = x[0], x[1]
            if i >= base and (x[1] - last >= last or x[1] > .5 * TL or x[3] > .9 * TL): break
        ex += a[i][1] - a[base][1]; full += a[-1][1] - a[base][1]; den = a[-1][0] - a[base][0]
        if den > 1e-3 * (a[-1][0] - a[0][0]): Q[p].append((a[i][0] - a[base][0]) / den)
    M = {p: mean(q) for p, q in Q.items()}; A = [x for q in Q.values() for x in q]
    print(f"| {name} | {mean(A):.0%} ({len(A)}) | {mean(M.values()):.0%} | {sum(m >= .5 for m in M.values())} / {len(M)} | {ex / full:.0%} | {'・'.join(p for p, m in M.items() if m < .5)} |")
