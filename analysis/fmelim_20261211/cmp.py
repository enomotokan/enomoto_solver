"""scan_fm.jsonl と scan_def.jsonl を並べる (FM で列を消した問題だけ): python cmp.py > cmp.out"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
fm = {json.loads(l)["problem"]: json.loads(l) for l in open(D / "scan_fm.jsonl")}
de = {json.loads(l)["problem"]: json.loads(l) for l in open(D / "scan_def.jsonl")}
print(f"{'問題':28s} {'消した列':>8s} {'行 削→足':>14s} {'非零 前→後':>16s} | {'根LP 行':>13s} {'列':>13s} {'非零':>15s} | {'根LPまで秒 def→fm':>18s}")
for p in sorted(de):
    f, d = fm[p], de[p]
    first = next((x for x in f["fm"] if x[0] > 0), [0] * 5)
    tot = [sum(x[i] for x in f["fm"]) for i in range(5)]
    g = lambda r, k: r.get(k, "-")
    print(f"{p:28s} {tot[0]:8d} {first[1]:6d}→{first[2]:<6d} {first[3]:7d}→{first[4]:<7d} | {g(d,'rows')!s:>6}→{g(f,'rows')!s:<6} {g(d,'cols')!s:>6}→{g(f,'cols')!s:<6} {g(d,'nnz')!s:>7}→{g(f,'nnz')!s:<7} | {d["t"]:8.2f}→{f["t"]:.2f}".rstrip())
