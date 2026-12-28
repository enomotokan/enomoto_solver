"""sweep.jsonl の集計。python3 sweepsum.py sweep.jsonl"""
import json, re, sys
R = [json.loads(l) for l in open(sys.argv[1])]
g = lambda p, s: (lambda m: m and m.group(1))(re.search(p, s))
print("LP", len(R)); print("== KKT が上限で作れない、または因子 5 千万以上")
for r in R:
    N = [(l.split(" ", 1)[1].split(":")[0], int(g(r"nnz\(L\)=(\d+)", l)), g(r"flops[= ]([0-9.e+]+)", l), "落" if "exceeds" in l else "") for l in r["L"] if re.search(r"(NormalKkt|AugKkt): .*nnz\(L\)=", l) and g(r"nnz\(L\)=(\d+)", l)]
    if any("factor too large" in l for l in r["L"]) or any(x[1] > 5e7 for x in N): print("  ", r["p"], r["suf"], N, "| 作れず" if any("factor too large" in l for l in r["L"]) else "| 作れた", r["t"], r["res"])
print("== 押し出しであきらめ"); k = 0
for r in R:
    t = " ".join(r["L"]); lo = g(r"leftover superbasics=(\d+)", t); m = g(r"CROSSOVER m=(\d+)", t)
    if lo and int(lo) > 0: k += 1
    q = re.search(r"(\d+) superbasics left at the deadline", t)
    if q or "singular during" in t: print("  ", r["p"], r["suf"], "行", m, "超基底", lo, "残り", q and q.group(1), "内点法", g(r"CROSSOVER ipm status=(\S+)", t), g(r"CROSSOVER ipm .*? t=([0-9.]+)s", t), "押し出し", g(r"megiddo prof: total=([0-9.]+)", t))
print("押し出しのあった LP", k); print("時間切れ・状態なし", [(r["p"], r["t"], (r["L"] or ["-"])[-1][:60]) for r in R if r["end"] == "終わり" and (r["res"] is None or "optimal" not in r["res"])])
