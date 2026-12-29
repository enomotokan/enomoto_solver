"""RETRY_EXTSTOP の切・入の比べ: python3 rx_tab.py <ab.jsonl…>。比は (入の秒+1)/(切の秒+1) の幾何平均、時間切れは上限の秒"""
import json, math, sys
for f in sys.argv[1:]:
    R = {(r["p"], r["q"], r["arm"]): r for r in map(json.loads, open(f))}; L = []; B = []
    print(f"{f}\n| 問題 | 並べ替え | 切 秒 | 入 秒 | 切 ノード | 入 ノード | 切 解 | 入 解 | 切 下界 | 入 下界 | 打ち切りの後 切・入 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for p, q in sorted({k[:2] for k in R}):
        a, b = R[p, q, "off"], R[p, q, "on"]; g = lambda x: "-" if x is None else f"{x:.8g}"  # noqa: E731
        print(f"| {p} | {q} | {a['time']:.1f}{'' if a['status'] != 'time_limit' else ' 切れ'} | {b['time']:.1f}{'' if b['status'] != 'time_limit' else ' 切れ'} | {a['nodes']} | {b['nodes']} | {g(a['obj'])} | {g(b['obj'])} | {g(a['bound'])} | {g(b['bound'])} | {a['rx']}・{b['rx']} |")
        x = math.log((min(b["time"], b["tl"]) + 1) / (min(a["time"], a["tl"]) + 1)); L.append(x)
        if "time_limit" not in (a["status"], b["status"]): B.append(x)
    for n, v in (("全部", L), ("両方解けた", B)):
        if v: m = sum(v) / len(v); print(f"{n} {len(v)} 組: 比 {math.exp(m):.3f}、対数の標準誤差 {(sum((x - m) ** 2 for x in v) / max(len(v) - 1, 1) / len(v)) ** .5:.3f}")
