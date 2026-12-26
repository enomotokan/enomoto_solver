"""机上の再生: DW の進みは DW の手間だけ、木の進みは木の手間だけで決まるとみなし (互いの助けは見ない)、手間の分け方を変えて終わりまでの手間を数える。
規則 now = 今 (1hc): 番ごとの下界の伸び ÷ 手間、重み ≤ 1。half = 列生成は 詰めた隙間 ÷ 始めの隙間、木は 減った重み (+ 木の上げた下界) を、
直近の半分の手間 (各側) での速さで比べ、重み = min(1, rd/rt)。rd = 0 < rt なら半分、両方 0 なら変えない。
avg = half と同じだが、列生成の直近の伸びが 0 なら始めからの平均の速さを使い (それも 0 なら半分)、両方 0 なら 1。
dbl = half と同じだが、半分にするのは伸びのないまま列生成の手間が 2 倍になるごと、両方 0 なら 1 (v28 で試し、採らない)。
python3 phisim.py ログ.gz …"""
import sys
from phidesk import load
def sim(R, rule):
    # 木: 木の手間 → 重み (直線でつなぐ)。DW: 番ごとの (手間, その後の自分の下界)
    T = [(0.0, 1.0)]; 
    for r in R: T.append((T[-1][0] + r[3], r[4]))
    # 記録の最後の重みから、最後の 1/4 の速さで 0 まで延ばす
    k = T[-max(2, len(T) // 4)]; v = (k[1] - T[-1][1]) / max(T[-1][0] - k[0], 1e-9)
    TE = T[-1][0] + (T[-1][1] / v if v > 0 else float('inf'))
    def wt(t):
        if t >= TE: return 0.0
        for a, b in zip(T, T[1:]):
            if t <= b[0]: return a[1] + (b[1] - a[1]) * (t - a[0]) / max(b[0] - a[0], 1e-12)
        return T[-1][1] - v * (t - T[-1][0])
    lim = R[-1][8]; b0 = R[0][5]; G = lim - b0
    t = d = c = 0.0; w = 1.0; H = [(0.0, 0.0, 1.0, 0.0)]; i = 0; first = R[0][3]; tprev = 0.0; shut = []; cut = 0.0
    while i < len(R):
        need = R[i][1]; t += max(first if i == 0 else 0.0, (need - c) / w if c < need else 0.0)
        if t >= TE: return dict(end='木', tree=TE, dw=d, total=TE + d)
        c += 0  # 貯えは下で清算
        c += w * (t - tprev) - need; d += need; tprev = t
        f = (R[i][6] - b0) / G if G > 0 else 0.0
        H.append((t, d, wt(t), f)); i += 1
        if rule in ('half', 'avg', 'dbl'):
            at = lambda k, x, j: next(h for h in reversed(H) if h[k] <= x)[j]
            rt = (at(0, t / 2, 2) - H[-1][2]) / (t / 2); rd = (H[-1][3] - at(1, d / 2, 3)) / (d / 2)
            if rule == 'avg' and rd <= 0: rd = H[-1][3] / d  # 直近に伸びがなければ、始めからの平均
            if rule == 'avg' and rd <= 0 and rt <= 0: w = 1.0
            elif rule == 'dbl' and rd <= 0 and rt <= 0: w, cut = 1.0, 0.0
            elif rd > 0: cut = 0.0; w = min(1.0, rd / rt) if rt > 0 else 1.0
            elif rt > 0 and (rule != 'dbl' or d >= 2 * cut): w, cut = 0.5 * w, d
        else: w = R[i - 1][10]
        shut.append(w)
    return dict(end='DW (記録の終わり)', tree=t, dw=d, total=t + d)
if __name__ == '__main__':
    for f in sys.argv[1:]:
        R = [r for r in load(f) if not r[9]]
        for rule in ('now', 'half', 'avg', 'dbl'):
            print(f.split('/')[-1][2:-7], rule, {k: round(v, 2) if isinstance(v, float) else v for k, v in sim(R, rule).items()})
