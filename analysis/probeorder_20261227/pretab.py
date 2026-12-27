"""pre.jsonl の表: python3 pretab.py <基準の腕> <比べる腕,...> [詳しく出す下限の比 (既定 1.02)]。比は 腕 ÷ 基準。1T の最後の前処理の後の大きさ"""
import json, math, sys
R = {(r["p"], r["a"]): r for r in map(json.loads, open("pre.jsonl"))}
b, A = sys.argv[1], sys.argv[2].split(","); th = float(sys.argv[3]) if len(sys.argv) > 3 else 1.02
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
for a in A:
    P = [p for p, x in R if x == a and (p, b) in R]; ok = [p for p in P if R[p, a]["pre"] and R[p, b]["pre"]]
    print(f"\n## {a} / {b}: {len(P)} 問、大きさの読めた {len(ok)} 問", "読めない", [(p, R[p, b]["solved"] or R[p, b]["rc"], R[p, a]["solved"] or R[p, a]["rc"]) for p in P if p not in ok])
    if [p for p in P if R[p, a]["panic"]]: print("!! panic", [p for p in P if R[p, a]["panic"]])
    f = lambda p, x, i: R[p, x]["pre"][i]
    # 前処理だけ: pre = 秒, 行, 列, 非零, 自由な列, 手間
    for n, i in (("自由な列", 4), ("行", 1), ("非零", 3)):
        q = {p: (f(p, a, i) + 1) / (f(p, b, i) + 1) for p in ok}
        print(f"{n}: 同じ {sum(x == 1 for x in q.values())}、減 {sum(x < 1 for x in q.values())} (5% 以上 {sum(x <= 1 / 1.05 for x in q.values())})、増 {sum(x > 1 for x in q.values())} (5% 以上 {sum(x >= 1.05 for x in q.values())})、幾何平均の比 {gm(list(q.values())):.4f}")
    k = [f(p, a, 5) / f(p, b, 5) for p in ok if f(p, b, 5) > 0]; pk = lambda p, x: sum(q[8] for q in R[p, x]["P"])
    print(f"手間 (前処理の全部): 幾何平均の比 {gm(k):.4f}、和の比 {sum(f(p, a, 5) for p in ok) / sum(f(p, b, 5) for p in ok):.3f}; P の手間の和の比 {sum(pk(p, a) for p in ok) / sum(pk(p, b) for p in ok):.3f}; 秒の和の比 {sum(f(p, a, 0) for p in ok) / sum(f(p, b, 0) for p in ok):.3f}")
    print("| 問題 | 自由な列 | 行 | 非零 | P の 調べた・固定・同値 | 手間 (1e9) |\n|---|---|---|---|---|---|")
    pp = lambda p, x: "{:.0f}・{:.0f}・{:.0f}".format(*(sum(q[i] for q in R[p, x]["P"]) for i in (0, 3, 6)))
    for p in ok:
        r = [(f(p, a, i) + 1) / (f(p, b, i) + 1) for i in (4, 1, 3)] + [(f(p, a, 5) / f(p, b, 5)) if f(p, b, 5) else 1]
        if max(r[:3]) >= th or min(r[:3]) <= 1 / th or not 1 / 1.5 < r[3] < 1.5:
            print(f"| {p} |" + "|".join(f" {f(p, b, i):.0f} → {f(p, a, i):.0f} " for i in (4, 1, 3)) + f"| {pp(p, b)} → {pp(p, a)} | {f(p, b, 5) / 1e9:.2f} → {f(p, a, 5) / 1e9:.2f} |")
