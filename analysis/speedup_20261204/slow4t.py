"""8 節: P の 4T の比 1.010 の切り分け (計測し直さない): python analysis/speedup_20261204/slow4t.py
問題ごとの log 比 (fix/off、ずらし 10 秒、3 種の平均) の寄与の大きい順に、各腕の行の印 (waitcut = BG_DETERM_WAITCUT が上限を縮めた回数、
probe_pool = カットの選び方の試しが pool を選んだ回数、tree_start) を並べる。部品が働いていない (印が両腕で同じ) 問題の差を揺れの目安にする。"""
import json, glob, math, statistics
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 60.0, 10.0
R = {}
for g in glob.glob(str(D / "p_t4_s*.jsonl")):
    for l in open(g):
        r = json.loads(l); R[(r["seed"], r["problem"], r["cfg"])] = r
ok = lambda r: str(r["result"].get("status")).lower() in ("optimal", "infeasible")
t = lambda r: min(r["result"].get("time") or TL, TL) if ok(r) else TL
ps = sorted({k[1] for k in R})
rows = []
for p in ps:
    lr = [math.log((t(R[(s, p, "fix")]) + SH) / (t(R[(s, p, "off")]) + SH)) for s in (1, 2, 3)]
    sig = lambda c: [(R[(s, p, c)]["waitcut"], R[(s, p, c)]["probe_pool"]) for s in (1, 2, 3)]
    rows.append((sum(lr) / 3, p, lr, sig("fix"), sig("off"), [t(R[(s, p, "fix")]) for s in (1, 2, 3)], [t(R[(s, p, "off")]) for s in (1, 2, 3)]))
tot = sum(r[0] for r in rows) / len(rows)
print(f"58 問の平均の log 比 {tot:.4f} (比 {math.exp(tot):.3f})。問題ごとの寄与 (log 比 / 58) の大きい順:")
for m, p, lr, sf, so, tf, to in sorted(rows, key=lambda r: -abs(r[0]))[:15]:
    print(f"  {p}: 比 {math.exp(m):.3f} 寄与 {m / len(rows):+.4f} 秒 fix {['%.1f' % x for x in tf]} off {['%.1f' % x for x in to]} 印 fix {sf} off {so}")
both_to = [r for r in rows if all(x >= TL for x in r[5] + r[6])]
quiet = [r for r in rows if r not in both_to and all(a[0] == 0 for a in r[3]) and [a[1] for a in r[3]] == [a[1] for a in r[4]]]
print(f"両腕とも全種時間切れ {len(both_to)} 問 (比 1)。")
print(f"WAITCUT が縮めず、pool の選択も両腕で同じ問題 {len(quiet)} 問 (A1・SPLIT は印がないので混ざる): 比 {math.exp(sum(r[0] for r in quiet) / len(quiet)):.3f}、"
      f"(問題, 種) ごとの log 比の標準偏差 {statistics.pstdev([x for r in quiet for x in r[2]]):.3f}")
act_w = [r for r in rows if any(a[0] > 0 for a in r[3])]
act_b = [r for r in rows if [a[1] for a in r[3]] != [a[1] for a in r[4]]]
for name, g in (("WAITCUT が縮めた", act_w), ("pool の選択が両腕で違う (B1)", act_b)):
    if g: print(f"{name} 問題 {len(g)}: 比 {math.exp(sum(r[0] for r in g) / len(g)):.3f}、寄与の合計 {sum(r[0] for r in g) / len(rows):+.4f}: " + ", ".join(f"{r[1]} {math.exp(r[0]):.2f}" for r in sorted(g, key=lambda r: -r[0])))
