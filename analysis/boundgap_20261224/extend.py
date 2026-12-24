"""時間の上限に着いた後にだけ根を延ばす、値なしの決まりの机上の確かめ (HEAD5 の依頼 12-24)。
python3 extend.py <ログの場所>   (st_a = 上限を全部外した腕のラウンドごとの目的と秒を使う。時間で止まった問題だけ)
上限 = 既定の腕 (st_d) が時間で止まった時のループの秒。その後のラウンドごとに、続けるかを決める。どの決まりも、求解の秒が (300 + ループの始まり) / 2 を越えたら止める。
 平W  直近 W ラウンドの伸び ÷ 秒 >= ループの始めからの平均 (HEAD5 の形)
 半   直近の半分の秒 (ループの後半) の伸びが、同じ割で残りの根の番を回した時に、今までの伸びの... を使わず: 直近 5 ラウンドの割 × 残りの求解の秒 >= 今の g (最適値まで) → 「今の割が続けば時間内に閉じる」
 半解 同じだが、最適値の代わりに暫定解を使う (実際に使える形)。暫定解がなければ止める
 進   直近 5 ラウンドに相対 1e-4 を超える伸びが 1 回でもあれば続ける (今の停滞の尺度)"""
import sys, math
from pathlib import Path
from rate import read, solu
dn = Path(sys.argv[1]); T = 300.0
def rules():
    def avg(W):
        def f(P, i, opt, inc):
            j = max(0, i - W); a, b, c = P[0], P[j], P[i]
            return c[0] > b[0] and (c[1] - b[1]) / (c[0] - b[0]) >= (c[1] - a[1]) / (c[0] - a[0]) and c[1] > b[1]
        return f
    def close(which):
        def f(P, i, opt, inc):
            z = opt if which == "opt" else inc
            if z is None: return False
            j = max(0, i - 5); r = (P[i][1] - P[j][1]) / max(P[i][0] - P[j][0], 1e-9)
            return r > 0 and r * (T - P[i][0]) >= z - P[i][1]
        return f
    def prog(P, i, opt, inc):
        return any(P[k][1] - P[k - 1][1] > 1e-4 * max(1.0, abs(P[k][1])) for k in range(max(1, i - 4), i + 1))
    return {"平1": avg(1), "平3": avg(3), "平5": avg(5), "閉(最適値)": close("opt"), "閉(暫定解)": close("inc"), "進": prog}
R = rules(); print("| 問題 | 上限の秒・g | 半分の秒・g | " + " | ".join(R) + " |\n|" + "---|" * (3 + len(R)))
for fa in sorted(dn.glob("st_a_*_ours.log.gz")):
    p = fa.name[5:-len("_ours.log.gz")]; a, d = read(fa), read(dn / f"st_d_{p}_ours.log.gz")
    if not d["cs"] or d["cs"]["reason"] not in ("time_cap", "phase2_time"): continue
    opt = float(solu[p]["value"]); o = max(1.0, abs(opt)); sg = a["cs"].get("sense", 1)
    P = [(t, z) for _, z, t in a["rounds"]] + [(a["cs"]["t"], a["cs"]["obj1"])]
    off = 3.80142e6 if p == "uccase9" else 0.0; m = -1 if p in () else 1; zopt = opt - off
    cap = d["cs"]["t"]; i0 = next((i for i, (t, _) in enumerate(P) if t >= cap - 1), len(P) - 1); half = (T + P[0][0]) / 2; ih = max(i for i, (t, _) in enumerate(P) if t <= half)
    g = lambda i: (zopt - P[i][1]) / o; cell = []
    for f in R.values():
        i = i0
        while i < len(P) - 1 and P[i][0] < half and f(P, i, zopt, a["cs"]["inc"]): i += 1
        cell.append(f"{P[i][0]:.0f} 秒 {g(i):.4g}")
    print(f"| {p} | {P[i0][0]:.0f} 秒 {g(i0):.4g} | {P[ih][0]:.0f} 秒 {g(ih):.4g} | " + " | ".join(cell) + " |")
