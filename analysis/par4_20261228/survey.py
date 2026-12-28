"""3.2 節: python survey.py [結果の jsonl] → out/survey.txt (4T だけ)
問題ごとの 根 / 木 の秒・動いた数・部品の秒と、根で「ほぼ 1 本」(CPU 1.5 未満) だった区間を、その区間の終わりの後に出た最初の行で分けた秒。"""
import re, sys
from collections import defaultdict
from phases import R, cpu, load, split
from parts import one
CAT = [("列挙・前処理 (PRELCG)", r"PRELCG|PRBENUM|PROBE|LCGPRE"), ("前処理 (ほか)", r"presolve|PRES|FINALDROP|reduced"),
       ("内点の丸め", r"interior rounding|HEURIPM|IPM"), ("sub-MIP", r"sub-MIP|RENS|RINS"), ("裏のカット", r"determ|ERWAIT"),
       ("強分枝", r"strong branching"), ("根の LP・カットの周", r"root LP|cut round|ROOTLCG|LP"), ("再スタート", r"restart")]
def cat(s):
    return next((n for n, p in CAT if re.search(p, s)), "ほか")
rows = []; lines1 = defaultdict(lambda: defaultdict(float))
for k in R:
    if k[1] != "4": continue
    o, r = split(k); q = one(k); L, end, _, _, tree = load(k); tr = tree if tree is not None else end
    c = cpu(k); d = defaultdict(float); j = 0
    for (a, A), (b, B) in zip(c, c[1:]):
        if a >= tr or b <= a: continue
        if (B - A) / (b - a) < 1.5:
            while j < len(L) and L[j][0] < b - 0.25: j += 1
            s = L[j][1] if j < len(L) else "(終わり)"
            d[cat(s)] += min(b, tr) - a
            lines1[re.sub(r"[-0-9.e]+", "#", s)[:80]][k[0]] += min(b, tr) - a
    w = [sum(v[i] for v in list(o.values())[:3]) for i in range(4)]
    rows.append((k, r, w, o["木"], q, d))
print("| 問題 | 種 | 秒 | 状態 | 根 秒 (動いた数) | 木 | 根でほぼ 1 本 | 列挙 | 内点の丸め | sub-MIP 待ち | 裏のカット待ち | 主の眠り 根 / 木 | ほぼ 1 本の内訳 |\n" + "|---" * 13 + "|")
for k, r, w, t, q, d in sorted(rows, key=lambda x: -x[2][2]):
    f = lambda v: f"{v[0]:.0f} ({v[1] / v[0]:.1f})" if v[0] > .3 else "-"
    print(f"| {k[0][:24]} | {k[2]} | {r['time']:.0f} | {r['status'][:4]} | {f(w)} | {f(t)} | {w[2]:.1f} | {q['enum']:.1f} | {q['int']:.1f} | {q['sub']:.1f} | {q['bg']:.1f} | {q['idle_root']:.1f} / {q['idle_tree']:.1f} | "
          + "、".join(f"{n} {v:.1f}" for n, v in sorted(d.items(), key=lambda x: -x[1])[:3] if v >= .5) + " |")
S = [x for x in rows]; n = len(S); T = sum(x[1]["time"] for x in S)
print(f"\n{n} 回、計 {T:.0f} 秒。根 {sum(x[2][0] for x in S):.0f} 秒 (動いた数 {sum(x[2][1] for x in S) / sum(x[2][0] for x in S):.2f})、木 {sum(x[3][0] for x in S):.0f} 秒 ({sum(x[3][1] for x in S) / max(1, sum(x[3][0] for x in S)):.2f})")
print("根が過半の問題", sum(x[2][0] > x[1]["time"] / 2 for x in S))
print("| 部品 | 計 秒 | 2 秒以上の問題 | 求解の 5% 以上かつ 1 秒以上 | 同 10% 以上 | 大きい順 |\n|---|---|---|---|---|---|")
for nm, g in [("根でほぼ 1 本", lambda x: x[2][2]), ("列挙", lambda x: x[4]["enum"]), ("内点の丸め", lambda x: x[4]["int"]), ("並列 sub-MIP 待ち", lambda x: x[4]["sub"]),
              ("裏のカット待ち", lambda x: x[4]["bg"]), ("根の強分枝", lambda x: x[4]["sb"]), ("主の眠り (根)", lambda x: x[4]["idle_root"]), ("主の眠り (木)", lambda x: x[4]["idle_tree"])]:
    v = sorted(((g(x), x[0][0], x[1]["time"]) for x in S), reverse=True)
    print(f"| {nm} | {sum(a for a, *_ in v):.0f} | {sum(a >= 2 for a, *_ in v)} | {sum(a >= max(1, .05 * t) for a, _, t in v)} | {sum(a >= max(1, .1 * t) for a, _, t in v)} | " + "、".join(f"{p[:16]} {a:.0f}" for a, p, _ in v[:6]) + " |")
print("\n根でほぼ 1 本の区間の、次の行 (計 5 秒以上):")
for s, d in sorted(lines1.items(), key=lambda x: -sum(x[1].values())):
    if sum(d.values()) >= 5: print(f"- {sum(d.values()):6.1f} 秒 {len(d)} 問 `{s}` " + "、".join(f"{p[:14]} {v:.0f}" for p, v in sorted(d.items(), key=lambda x: -x[1])[:4]))
