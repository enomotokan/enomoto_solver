"""gapsplit の見積もり: HiGHS が解いた問題で、1 つの差だけを HiGHS 並みにしたら当方の時間がどう縮むか (他は今のまま、足し算の近似)。
  見つける: 最適値の暫定解を見つける時刻を HiGHS 並みに (Δ見つける の正の分を引く)
  根の時間: 根の終わりまでの時間を HiGHS 並みに (Δ根 の正の分)
  ノードの数: 木のノードの数を HiGHS 並みに、1 ノードの時間は当方のまま (Δノード数 の正の分)
  1 ノード: 1 ノードの時間を HiGHS 並みに (Δ1ノード の正の分)
重なり (見つけるのが早まればノードも減る) があるので、和は ΔT を越えうる。打ち切り (600+) の問題は下限。
  python3 est.py (summ.py・deep.py の後) → est.md"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deep
D = os.path.dirname(os.path.abspath(__file__))
E = [e for e in json.load(open(os.path.join(D, "summ.json"))) if e["kind"] == "highs_solved"]
rows = []
for e in E:
    try: o = deep.ours(e["problem"], e["obj_h"]); h = deep.highs(e["problem"], e["obj_h"])
    except OSError: o = h = {"t_opt": None}
    fo = min(o["t_opt"] if o["t_opt"] is not None else e["To"], e["To"]); fh = min(h["t_opt"] if h["t_opt"] is not None else e["Th"], e["Th"])
    rows.append(dict(p=e["problem"], To=e["To"], Th=e["Th"], so=e["so"], find=max(fo - fh, 0), root=max(e["d_root"], 0), nodes=max(e["d_nodes"], 0), pn=max(e["d_pn"], 0)))
gm = lambda xs: math.exp(sum(map(math.log, xs)) / len(xs))
out = [f"HiGHS が解いた {len(rows)} 問。今: 時間の比 (当/H) の幾何平均 {gm([r['To']/max(r['Th'],0.01) for r in rows]):.2f}、ΔT の和 {sum(r['To']-r['Th'] for r in rows):.0f} 秒\n",
       "| 1 つだけ HiGHS 並みに | 縮む秒の和 | 縮む割合 (ΔT の和に対して) | 比の幾何平均 (後) | HiGHS の 1.2 倍以内になる問題 (今→後) | 600 秒以内で解けるようになる問題 |", "|---|---|---|---|---|---|"]
tot = sum(r['To'] - r['Th'] for r in rows)
for k, name in (("find", "最適値の暫定解を見つける時刻"), ("root", "根の時間"), ("nodes", "ノードの数"), ("pn", "1 ノードの時間")):
    new = [max(r['To'] - r[k], r['Th']) for r in rows]
    within0 = sum(1 for r in rows if r['To'] <= 1.2 * r['Th']); within1 = sum(1 for r, n in zip(rows, new) if n <= 1.2 * r['Th'])
    newly = sum(1 for r, n in zip(rows, new) if not r['so'] and n < 600 * 0.999)
    s = sum(r[k] for r in rows)
    out.append(f"| {name} | {s:.0f} | {s/tot:.2f} | {gm([n/max(r['Th'],0.01) for r, n in zip(rows, new)]):.2f} | {within0}→{within1} | {newly} |")
out.append("\n問題ごとの各項 (秒、正の分):\n")
out.append("| 問題 | T 当/H | 見つける | 根 | ノード数 | 1 ノード |"); out.append("|---|---|---|---|---|---|")
for r in sorted(rows, key=lambda r: -(r['To'] - r['Th'])):
    out.append(f"| {r['p']} | {r['To']:.3g}{'' if r['so'] else '+'}/{r['Th']:.3g} | {r['find']:.3g} | {r['root']:.3g} | {r['nodes']:.3g} | {r['pn']:.3g} |")
open(os.path.join(D, "est.md"), "w").write("\n".join(out) + "\n"); print("\n".join(out[:8]))
