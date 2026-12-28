"""(1) の表: python rsum.py <結果.jsonl>。差は残りのギャップ (最適値 − 腕 n の下界) に対する %、括弧は根のループの手間の比"""
import json, math, sys
from root import CTL, HIT, S

R, X = {}, {}
for r in map(json.loads, open(sys.argv[1])):
    if r["ends"]:
        R[r["p"], r["arm"]] = r["ends"][0]
    X[r["p"], r["arm"]] = r.get("exit")
arms = [a for a in ["n", "a", "s", "h", "sq", "hq"] if any(k[1] == a for k in R)][1:]
print("| 問題 | 切の下界 | 止まり | " + " | ".join(arms) + " |\n|---|---|---|" + "---|" * len(arms))
up, dn, tk = {a: [0, 0] for a in arms}, {a: [0, 0] for a in arms}, {a: [] for a in arms}
for k, P in enumerate([HIT, CTL]):
    for p in P:
        n = R.get((p, "n"))
        if not n:
            print(f"| {p} | 記録なし |")
            continue
        c = []
        for a in arms:
            r = R.get((p, a))
            if not r:
                c.append("–")
                continue
            g = S[p] - n["obj"]
            d = 100 * (r["obj"] - n["obj"]) / g if g > 1e-9 * max(1, abs(S[p])) else 0.0
            up[a][k] += d >= 1
            dn[a][k] += d <= -1
            tk[a].append(math.log(r["loop_tk"] / n["loop_tk"]))
            c.append(f"{d:+.2f} ({r['loop_tk'] / n['loop_tk']:.2f}){' !' if r['inc_drop'] else ''}")
        print(f"| {p} | {n['obj']:.7g} | {n['end']} | " + " | ".join(c) + " |")
for a in arms:
    print(f"{a}: 1% 以上 上 {up[a]} 下 {dn[a]} (13 問, 対照)、手間の比の幾何平均 {math.exp(sum(tk[a]) / max(1, len(tk[a]))):.3f}")

if any("fixed" in r for r in R.values()):
    ar = ["n", *arms] + [a for a in ("n!", "s!", "h!") if any(k[1] == a for k in R)]
    print("\n固定された整数列 (最初の根のループの終わり): 実際 / 最適値を打ち切り値としたときの周ごとの双対の和 (数えるだけ)。R は再スタートに入ったもの (後の 列×行)。末尾の ! は最適値を打ち切り値に入れた走\n")
    print("| 問題 | 自由な整数列 | " + " | ".join(ar) + " |\n|---|---|" + "---|" * len(ar))
    for p in HIT + CTL:
        c = []
        for a in ar:
            r, e = R.get((p, a)), X.get((p, a))
            if not r:
                c.append("閉じた・記録なし" if (p, a) in X else "–")
                continue
            t = f"{r['fixed'][0]}/{r['rc_opt'][0]}"
            if e:
                t += f" R {e['n']}×{e['m']}" if e["exit"] == "restart" else ""
            c.append(t)
        n = R.get((p, "n"))
        print(f"| {p} | {n['free_int'] if n else '–'} | " + " | ".join(c) + " |")
