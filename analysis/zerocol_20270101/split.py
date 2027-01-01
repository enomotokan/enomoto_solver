"""P58 の分け: python3 split.py res_p.jsonl。両腕の組を、固定・締めが 0 本の問題 (道筋が同じはず = 揺れの対照) と、固定か締めのあった問題に分け、
秒の比 (幾何平均、時間切れは上限の秒) と log の平均の標準誤差、確かめの秒 ÷ 既定の秒だけで見込む比を出す。"""
import json, math, re, sys
R = {tuple(r["key"]): r for r in map(json.loads, open(sys.argv[1]))}
B = next(k[3] for k in R if k[3] != "0")
def g(L):
    n = len(L)
    if not n: return "-"
    m = sum(L) / n; se = (sum((x - m) ** 2 for x in L) / max(1, n - 1) / n) ** .5
    return f"{math.exp(m):.4f} (±1se {math.exp(m - se):.3f}〜{math.exp(m + se):.3f}, n {n})"
for th in "14":
    for sd in ("1", "q1", "q2"):
        al, no, fx, co, sa, sb, same = [], [], [], [], 0, 0, []
        for k, a in R.items():
            b = R.get((*k[:3], B))
            if k[1:] != (th, sd, "0") or not b: continue
            T = a["tl"]; ta, tb = (max(1e-3, min(T, x["result"].get("time", T))) for x in (a, b)); z = " ".join(b["z"])
            sa += a["result"].get("status") == "optimal"; sb += b["result"].get("status") == "optimal"
            n = sum(int(x) + int(y) for x, y in re.findall(r"fixed (\d+), tightened (\d+)", z)); s = sum(map(float, re.findall(r"tightened \d+, ([\d.]+)s", z)))
            l = math.log(tb / ta); al.append(l)
            if n: fx.append(l)
            else:
                no.append(l); co.append(math.log(1 + s / ta))
                if a["result"].get("nodes") == b["result"].get("nodes"): same.append(l)
        if al: print(f"{th}T {sd}: 解けた {sa} → {sb} | 全体 {g(al)}\n    (1) 固定・締め 0 本 {g(no)}、うち節点数も同じ {g(same)}\n    (2) 固定か締めあり {g(fx)}\n    (3) 0 本の問題の手間だけの見込み {g(co)}")
