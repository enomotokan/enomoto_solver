"""候補 AD: POOLCNT の行の集計。python3 cnt_ana.py <札> (ログは ../logs/<札>_*_s1_ours.log.gz)。再スタートなどで行が複数あれば足す。"""
import glob, gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; tag = sys.argv[1]
R = {}; hcm = {}
for f in sorted(glob.glob(str(D.parent / "logs" / f"{tag}_*_s1_ours.log.gz"))):
    p = re.match(rf"{tag}_(.*)_s1_ours", Path(f).name).group(1); t = {}; clk = 0; res = None
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("POOLCNT "):
            j = json.loads(l[8:]); clk = max(clk, j["clock"])
            for k in ("r1", "r1cap", "r2", "r2cap"):
                d = t.setdefault(k, {})
                for n, v in j[k].items(): d[n] = d.get(n, 0) + v
        elif l.startswith('{"') and '"status"' in l and res is None: res = json.loads(l)
        elif "HiGHS cut management true" in l or "HiGHS cut management kept" in l: hcm[p] = 1
    R[p] = (res, t, clk)
act = {p: v for p, v in R.items() if v[1] and sum(c["rounds"] for c in v[1].values())}
pc = lambda a, b, d=1: f"{100*a/b:.{d}f}%" if b else "-"
g = lambda t, k, n: sum(t[c][n] for c in (k if isinstance(k, tuple) else (k,)))
ALL = ("r1", "r1cap", "r2", "r2cap"); CAP = ("r1cap", "r2cap")
print(f"{len(R)} 問、戻すラウンドのある問題 {len(act)}、HiGHS 流の管理に入った問題 {sorted(hcm)}\n\n### 組ごと (全問の和)\n")
print("| 組 | ラウンド | 破れ/ラウンド | 張り付き 前半 | 張り付き 後半 | 切った本数 | まだ破れている | うち 2 倍で戻す分 | まだ破れが残るラウンド | LP で切れた | 伸びた | 伸びの割合の平均 | 次に破れるカットのあるラウンド | 手間の割合 |\n|" + "---|" * 14)
T = {k: {n: sum(v[1][k][n] for v in act.values()) for n in next(iter(act.values()))[1][k]} for k in ALL}; C = sum(v[2] for v in act.values())
for k, nm in zip(ALL, ("1 回目・上限の内", "1 回目・上限で切った", "2 回目・上限の内", "2 回目・上限で切った")):
    c = T[k]; n = c["rounds"]
    print(f"| {nm} | {n:.0f} | {c['viol']/max(n,1):.1f} | {pc(c['tight_a'],c['ret_a'])} | {pc(c['tight_b'],c['ret_b'])} | {c['left']:.0f} | {c['still']:.0f} ({pc(c['still'],c['left'])}) | {c['still_dbl']:.0f} / {c['left_dbl']:.0f} | {c['still_rounds']:.0f} ({pc(c['still_rounds'],n)}) | {pc(c['pruned'],n)} | {pc(c['gain_rounds'],n)} | {c['gain_rel']/max(n,1):.3f} | {pc(c['next_rounds'],n)} | {pc(c['ticks'],C,2)} |")
print("\n### 問題ごと (上限で切ったラウンドの多い順)\n")
print("| 問題 | 状態 秒 ノード | ラウンド 1 回目 / 2 回目 | 上限で切った 1 / 2 回目 | 張り付き 前半 / 後半 (上限で切ったラウンド) | 切った本数 → まだ破れ (2 倍で戻す分) | まだ破れが残るラウンド 1 / 2 回目 | 伸びの割合の平均 切った / 内 | 手間の割合 |\n|" + "---|" * 9)
for p, (r, t, clk) in sorted(act.items(), key=lambda v: -g(v[1][1], CAP, "rounds")):
    i = ("r1", "r2"); cr = g(t, CAP, "rounds")
    print(f"| {p} | {r['status']} {r['time']:.0f} {r['nodes']} | {g(t,('r1','r1cap'),'rounds'):.0f} / {g(t,('r2','r2cap'),'rounds'):.0f} | {t['r1cap']['rounds']:.0f} / {t['r2cap']['rounds']:.0f} | {pc(g(t,CAP,'tight_a'),g(t,CAP,'ret_a'),0)} / {pc(g(t,CAP,'tight_b'),g(t,CAP,'ret_b'),0)} | {g(t,CAP,'left'):.0f} → {g(t,CAP,'still'):.0f} ({g(t,CAP,'still_dbl'):.0f}) | {t['r1cap']['still_rounds']:.0f} / {t['r2cap']['still_rounds']:.0f} | {g(t,CAP,'gain_rel')/cr if cr else 0:.3f} / {g(t,i,'gain_rel')/max(g(t,i,'rounds'),1):.3f} | {pc(g(t,ALL,'ticks'),clk,2)} |")
