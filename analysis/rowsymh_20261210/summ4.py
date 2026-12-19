"""MIPLIB 240 の診断 dt (4T・種 1・60 秒) の集計: python summ4.py [res4.jsonl [ログの場所]]
問題ごとに (ログの全文から読む。結果の行の keep は 400 字で切れるため):
- 前処理の後の G と G_row の大きさ (生成元・動く列) と、G_row が G より大きいか (動く列が多い)。
- 木の診断: LP を見たノード、破れたノードの割合、刈れたはずの重み (破れて分枝したノードの重み) の木全体の重みに対する割合、
  分離の秒 (ノードあたり)。
- 刈れたはずの重みの割合の大きい順の一覧 (misc07 型の候補)。"""
import json, re, sys
from pathlib import Path

D = Path(__file__).resolve().parent
f = sys.argv[1] if len(sys.argv) > 1 else str(D / "res4.jsonl")
LOGS = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "logs"
rows = [json.loads(l) for l in open(f) if l.strip()]
print("行", len(rows), "版", sorted({r["commit"] for r in rows}), "crash", [r["problem"] for r in rows if r["result"].get("status") not in ("optimal", "infeasible", "time_limit")])
GRP = re.compile(r"(\d+) generators, (\d+) moved columns")
TREE = re.compile(r"nodes (\d+) with LP (\d+) violated (\d+); weight total (\S+) with LP (\S+) violated (\S+) \(pruned by bound (\S+), branched (\S+), other (\S+)\);.*?separation (\S+)s for (\d+) taus")
out = []
for r in rows:
    lf = LOGS / f"{r['name']}.log"
    text = lf.read_text(errors="replace").splitlines() if lf.exists() else r["keep"]
    g = gr = None
    tr = None
    for k in text:
        if k.startswith("MIP: ROWSYMH presolved:"):
            m = GRP.findall(k)
            if len(m) == 2:
                g, gr = (int(m[0][0]), int(m[0][1])), (int(m[1][0]), int(m[1][1]))
        m = TREE.search(k)
        if m:
            tr = m.groups()
    row = {"p": r["problem"], "status": r["result"].get("status"), "time": r["result"].get("time") or 0, "G": g, "Grow": gr}
    if tr:
        seen, viol = int(tr[1]), int(tr[2])
        wt, wbr = float(tr[3]), float(tr[7])
        row.update(seen=seen, viol=viol, vfrac=viol / seen if seen else 0.0, wfrac=wbr / wt if wt else 0.0, sep=float(tr[9]) / seen if seen else 0.0, taus=int(tr[10]))
    out.append(row)
big = [o for o in out if o["G"] and o["Grow"] and o["Grow"][1] > o["G"][1]]
print(f"前処理の後で G_row が G より大きい (動く列が多い): {len(big)} 問 / G の行がある {sum(1 for o in out if o['G'])} 問")
tree = [o for o in out if o.get("seen")]
viol = [o for o in tree if o["viol"] > 0]
print(f"木で LP を見たノードがある問題 {len(tree)}、破れたノードがある問題 {len(viol)}")
print("\n刈れたはずの重みの割合 (破れて分枝したノードの重み / 木全体の重み) の大きい順 (破れのある問題すべて):")
print("問題 | G_row>G | LP を見たノード | 破れたノードの割合 | 刈れたはずの重みの割合 | 分離 ms/ノード | 結果")
for o in sorted(viol, key=lambda o: -o["wfrac"]):
    gg = "はい" if o in big else "いいえ"
    print(f"{o['p']} | {gg} | {o['seen']} | {100 * o['vfrac']:.2f}% | {100 * o['wfrac']:.3g}% | {1e3 * o['sep']:.3f} | {o['status'][:3]} {o['time']:.1f}")
for th in (0.10, 0.05, 0.01):
    n = [o["p"] for o in viol if o["wfrac"] >= th]
    print(f"刈れたはずの重みの割合 {100 * th:.0f}% 以上: {len(n)} 問 {n}")
seps = sorted((o["sep"], o["p"]) for o in tree)
if seps:
    print(f"分離の秒/ノード: 最大 {1e3 * seps[-1][0]:.3f} ms ({seps[-1][1]})、中央 {1e3 * seps[len(seps) // 2][0]:.3f} ms")
