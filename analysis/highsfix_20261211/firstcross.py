"""ENOMOTO_DEBUG_PRESOLVE_DUMP の出力から、最初に境界が交差した (lb > ub + 1e-9 (1+|ub|)) 段と列を出す: python firstcross.py ダンプ"""
import sys
prev = None
for line in open(sys.argv[1]):
    r, lab, b = line.rstrip("\n").split("\t")
    bs = [tuple(map(float, x.split(","))) for x in b.split(";") if x]
    bad = [(j, l, u) for j, (l, u) in enumerate(bs) if l > u + 1e-9 * (1 + abs(u))]
    if bad:
        j = bad[0][0]
        print(f"round {r} step {lab}: col {j} {bad[0][1:]} (before: {prev[j] if prev else None})")
        break
    prev = bs
