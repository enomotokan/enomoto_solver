"""値なしの延長 (直近 5 ラウンドに相対 1e-4 を超える伸びがあれば続ける) に、手間どうしの釣り合いの止めを付ける形の机上 (HEAD5 の依頼 12-24)。
python3 balance.py <st_a のある場所> [<m_ のログの場所>]
釣り合い: ループの手間 (CUTTK の tk) が、ループの外の手間 (最初のラウンドの total_tk − tk。前処理 + 根の LP + ほか) を越えたら一度木へ。
上限 (手間の時計で制限時間の 1 割) に着く前には働かせない。手間は 1e9 tick = 1 tick 秒。"""
import json, re, sys
from pathlib import Path
from logparse import _open
from rate import solu
TK = re.compile(r"CUTTK round (\d+) obj (\S+) tk (\S+) rows \d+ nnz \d+ total_tk (\S+) secs (\S+)")
def rd(f):
    P = []; c = None
    for l in _open(f):
        if m := TK.match(l):
            x = (int(m[1]), float(m[2]), float(m[3]) / 1e9, float(m[4]) / 1e9, float(m[5]))
            while P and P[-1][0] >= x[0]: P.pop()
            P.append(x)
        elif l.startswith("CUTSTOP"): c = json.loads(l[8:]); break
    return P, c
def prog(P, i): return any(P[k][1] - P[k - 1][1] > 1e-4 * max(1.0, abs(P[k][1])) for k in range(max(1, i - 4), i + 1))
d = Path(sys.argv[1]); print("| 問題 | 外の手間 | 上限で止まる (ループ手間・秒・g) | 伸びだけ | 伸び + 釣り合い | 止めた理由 | 釣り合いだけ (伸びを見ない) |\n|---|---|---|---|---|---|---|")
for fa in sorted(d.glob("st_a_*_ours.log.gz")):
    p = fa.name[5:-len("_ours.log.gz")]; Pd, cd = rd(d / f"st_d_{p}_ours.log.gz"); P, c = rd(fa)
    if not cd or cd["reason"] != "time_cap": continue
    opt = float(solu[p]["value"]) - (3.80142e6 if p == "uccase9" else 0.0); o = max(1.0, abs(float(solu[p]["value"])))
    out = P[0][3] - P[0][2]; i0 = next((i for i, x in enumerate(P) if x[0] >= cd["rounds"]), len(P) - 1)
    F = lambda i: f"{P[i][2]:.0f}・{P[i][4]:.0f} 秒・{(opt - P[i][1]) / o:.4g}"
    def run(use_p, use_b):
        i = i0
        while i < len(P) - 1:
            if use_p and not prog(P, i): return i, "伸びなし"
            if use_b and P[i][2] > out: return i, "釣り合い"
            i += 1
        return i, "ログの終わり"
    a, _ = run(1, 0); b, why = run(1, 1); e, _ = run(0, 1)
    print(f"| {p} | {out:.0f} | {F(i0)} | {F(a)} | {F(b)} | {why} | {F(e)} |")
if len(sys.argv) > 2:
    print("\n36 問の既定で上限に止まった問題: 上限に着いた時のループの手間と外の手間 (釣り合いで延びる余地)\n\n| 問題 | ループの手間 | 外の手間 | 延びる余地 | 上限に着いた時の伸び |\n|---|---|---|---|---|")
    for q in sys.argv[2:]:
        for f in sorted(Path(q).glob("m_*_ours.log.gz")):
            P, c = rd(f)
            if not c or c["reason"] != "time_cap" or not P: continue
            out = P[0][3] - P[0][2]; L = c["tk_loop"] / 1e9
            print(f"| {f.name[2:-len('_ours.log.gz')]} | {L:.0f} | {out:.0f} | {'なし' if L >= out else f'{out / L:.1f} 倍まで'} | {'あり' if prog(P, len(P) - 1) else 'なし'} |")
