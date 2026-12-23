"""conflevels: 段ごとの成果と手間の数え (CONFLEV の行) の集計。python3 count_ana.py <札> [logs の場所]
欄: [調べた段, 説明の項, 解析 ns, 入れた節, 池で調べた回数, 見た文字, 矛盾, 締め]。軸 0 = 段、1 = 必要な上限 need (区切り 0 ほか・1〜5・6=6-10・7=11-20・8=21-50・9=51-)。
成果 u = 矛盾 + 締め、手間 c = 説明の項 + 見た文字 (どちらも読んだ項 1 つ = 1)。"""
import glob, gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
tag = sys.argv[1]; logs = Path(sys.argv[2]) if len(sys.argv) > 2 else D.parent / "logs"
LAB = ["他", "1", "2", "3", "4", "5", "6-10", "11-20", "21-50", "51-"]
N = len(LAB)
def load(f):
    ep = {}
    with gzip.open(f, "rt", errors="replace") as h:
        res = None
        for l in h:
            if l.startswith("CONFLEV "):
                _, e, ax, js = l.split(" ", 3)
                ep.setdefault(int(e), [{}, {}])[int(ax)] = {int(k): v for k, v in json.loads(js).items()}
            elif l.startswith('{"') and '"status"' in l and res is None: res = json.loads(l)
    return res, ep
def tot(ep, ax, es=None):
    t = [[0] * 8 for _ in range(N)]
    for e, a in ep.items():
        if es is None or e in es:
            for k, v in a[ax].items(): t[k] = [x + y for x, y in zip(t[k], v)]
    return t
S = lambda rows: [sum(x) for x in zip(*rows)] if rows else [0] * 8
u = lambda r: r[6] + r[7]
c = lambda r: r[1] + r[5]
R = {}
for f in sorted(glob.glob(str(logs / f"{tag}_*_s1_ours.log.gz"))):
    p = re.match(rf"{tag}_(.*)_s1_ours", Path(f).name).group(1); R[p] = load(f)
print(f"## {tag}: {len(R)} 問、CONFLEV のある問題 {sum(bool(e) for _, e in R.values())}")
for ax, nm in ((0, "段"), (1, "必要な上限 need")):
    T = [S([tot(e, ax)[k] for _, e in R.values()]) for k in range(N)]
    print(f"\n### {nm}ごと (全問の和)\n\n| {nm} | 調べた段 | 解析の項 | 解析の秒 | 節 | 節/段 | 矛盾 | 締め | 使われ/節 | 見た文字/節 | u/c ×1e6 | 矛盾/c ×1e6 |\n|" + "---|" * 12)
    for k in range(N):
        r = T[k]
        if not any(r): continue
        print(f"| {LAB[k]} | {r[0]} | {r[1]:.2e} | {r[2]/1e9:.2f} | {r[3]} | {r[3]/max(r[0],1):.3f} | {r[6]} | {r[7]} | {u(r)/max(r[3],1):.2f} | {r[5]/max(r[3],1):.0f} | {1e6*u(r)/max(c(r),1):.1f} | {1e6*r[6]/max(c(r),1):.3f} |")
print("\n### 問題ごと: need の組ごとの 節 / 使われ (矛盾) / u/c×1e6\n\n| 問題 | 状態 秒 ノード | 1〜3 (half まで) | 4〜5 (def の上乗せ) | 6〜10 (dbl の上乗せ) | 11 以上 | 6 以上の割合 節/使われ/矛盾/手間 | 解析の秒 全体 (need≥6) |\n|" + "---|" * 8)
G = {"a": range(1, 4), "b": range(4, 6), "c": range(6, 7), "d": range(7, N)}
for p, (res, ep) in R.items():
    if not ep: continue
    t = tot(ep, 1); g = {k: S([t[i] for i in v]) for k, v in G.items()}; al = S(list(g.values())); hi = S([g["c"], g["d"]])
    fr = lambda a, b: f"{a/b:.3f}" if b else "-"
    cell = lambda r: f"{r[3]} / {u(r)} ({r[6]}) / {1e6*u(r)/max(c(r),1):.1f}"
    print(f"| {p} | {res['status']} {res.get('time',0):.0f} {res.get('nodes')} | " + " | ".join(cell(g[k]) for k in "abcd") + f" | {fr(hi[3],al[3])} / {fr(u(hi),u(al))} / {fr(hi[6],al[6])} / {fr(c(hi),c(al))} | {al[2]/1e9:.2f} ({hi[2]/1e9:.2f}) |")
# 学べるか: 時期 e (解析の回数の 2 の冪) より前の need の組の u/c が全体 (need 1〜3) を上回るかどうかが、時期 e 以降でも同じか
print("\n### 学べるか: 時期を前 (最後の 2 つの時期より前、解析の回数で全体の 1/4〜1/2) と後 (残り) に分け、組の u/c が need 1〜3 の u/c を上回るかが前後で同じか\n")
for key, nm in (("b", "4〜5"), ("c", "6〜10"), ("d", "11 以上")):
    same = [0, 0, 0, 0]; lst = []; xs = []
    for p, (res, ep) in R.items():
        if len(ep) < 3: continue
        last = max(ep); A = tot(ep, 1, {e for e in ep if e < last - 1}); B = tot(ep, 1, {e for e in ep if e >= last - 1})
        r = []
        for t in (A, B):
            b, g = S([t[i] for i in G["a"]]), S([t[i] for i in G[key]])
            r.append((u(g) / c(g)) / (u(b) / c(b)) if g[3] >= 10 and u(b) and c(g) else None)
        if None in r: continue
        same[2 * (r[0] > 1) + (r[1] > 1)] += 1; lst.append(f"{p} {r[0]:.2f}→{r[1]:.2f}")
        if min(r) > 0: xs.append((math.log(r[0]), math.log(r[1])))
    n = len(xs); cor = "-"
    if n > 2:
        mx, my = sum(x for x, _ in xs) / n, sum(y for _, y in xs) / n
        sx, sy = sum((x - mx) ** 2 for x, _ in xs), sum((y - my) ** 2 for _, y in xs)
        cor = f"{sum((x-mx)*(y-my) for x, y in xs)/math.sqrt(sx*sy):.2f} (n {n})" if sx * sy > 0 else "-"
    print(f"- need {nm}: 前後とも下回る {same[0]}、前だけ上回る {same[2]}、後だけ上回る {same[1]}、前後とも上回る {same[3]}。対数の相関 {cor}\n  - " + "、".join(lst))
