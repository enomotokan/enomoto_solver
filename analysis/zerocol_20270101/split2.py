"""P58 (q3・q4、既定 2 回の対照つき) の分け: python3 split2.py res_q.jsonl。走らせなかった問題は比 1 として 58 問の平均に足す。
比は amrs ÷ 既定 2 回の幾何平均 (時間切れは上限の秒)。対照は既定 2 回目 ÷ 1 回目。"""
import json, math, re, sys
R = {tuple(r["key"]): r for r in map(json.loads, open(sys.argv[1]))}
B, C = "ENOMOTO_MIP_ZEROCOL=amrs", "ENOMOTO_ZC_CTL=1"
def g(L):
    n = len(L)
    if not n: return "-"
    m = sum(L) / n; se = (sum((x - m) ** 2 for x in L) / max(1, n - 1) / n) ** .5
    return f"{math.exp(m):.4f} (±1se {math.exp(m - se):.3f}〜{math.exp(m + se):.3f}, n {n})"
def t(r): return max(1e-3, min(r["tl"], r["result"].get("time", r["tl"])))
for th in "41":
    tot = {}
    for q in ("q3", "q4"):
        P = [k[0] for k in R if k[1:] == (th, q, "0") and all((k[0], th, q, a) in R for a in (B, C))]
        if not P: continue
        al, ct, no, noc, fx, co, ok = [], [], [], [], [], [], [0, 0, 0]; big = []
        for p in P:
            a, c, b = (R[p, th, q, x] for x in ("0", C, B)); ta, tc, tb = map(t, (a, c, b)); z = " ".join(b["z"])
            for i, x in enumerate((a, c, b)): ok[i] += x["result"].get("status") == "optimal"
            n = sum(int(x) + int(y) for x, y in re.findall(r"fixed (\d+), tightened (\d+)", z))
            s = sum(map(float, re.findall(r"tightened \d+, ([\d.]+)s", z))) + sum(map(float, re.findall(r"\(([\d.]+)s spent\)", z)))
            m = math.log(ta * tc) / 2; l = math.log(tb) - m; al.append(l); ct.append(math.log(tc / ta)); big.append((l, p, ta, tc, tb, n))
            if n: fx.append(l)
            else: no.append(l); noc.append(ct[-1]); co.append(math.log(1 + s / math.exp(m)))
        al58, ct58 = (L + [0] * (58 - len(L)) for L in (al, ct)); tot[q] = (al58, ct58, co)
        print(f"{th}T {q}: 解けた 既定 {ok[0]}・{ok[1]} → {ok[2]} ({len(P)} 問) | 58 問 {g(al58)}、走らせた分 {g(al)} | 対照 58 問 {g(ct58)}、走らせた分 {g(ct)}")
        print(f"    (1) 固定 0 本 {g(no)}、その対照 {g(noc)}\n    (2) 固定あり {g(fx)}\n    (3) 手間だけ {g(co)}")
        big.sort(); print("    端:", *(f"{p} {a:.1f}/{c:.1f}→{b:.1f} n{n};" for _, p, a, c, b, n in big[:4] + big[-5:]))
    if len(tot) == 2: print(f"{th}T 合計: 58 問×2 {g(tot['q3'][0] + tot['q4'][0])} 対照 {g(tot['q3'][1] + tot['q4'][1])} 手間だけ {g(tot['q3'][2] + tot['q4'][2])}")
