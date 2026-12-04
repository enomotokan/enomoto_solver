"""rel240 (前の版) と rel240b (new_def) の問題ごとの伸びの揃い方 (揺れの目安): python analysis/speedup_20261204/stab.py
両方の版で少なくとも片方のスレッドが解けた問題について、log の伸びの差の標準偏差と、伸び < 1.2 の判定の重なりを出す。"""
import json, math, statistics
from pathlib import Path
D = Path(__file__).resolve().parent
a = {r["p"]: r for r in json.load(open(D / "rows_rel240.json"))}
b = {r["p"]: r for r in json.load(open(D / "rows_rel240b.json"))}
live = lambda r: r["s1"] or r["s4"]
ps = [p for p in a if p in b and live(a[p]) and live(b[p]) and max(a[p]["T1"], a[p]["T4"], b[p]["T1"], b[p]["T4"]) >= 10]
d = [math.log(b[p]["sp"]) - math.log(a[p]["sp"]) for p in ps]
sd = statistics.pstdev(d)
print(f"両版で片方以上解け、どれかが 10 秒以上: {len(ps)} 問。log 伸びの差の標準偏差 {sd:.3f} (倍率で ×/÷ {math.exp(sd):.2f})、"
      f"1 回あたりの揺れはその 1/√2 ≒ ×/÷ {math.exp(sd / math.sqrt(2)):.2f}")
big = sorted(ps, key=lambda p: -abs(math.log(b[p]['sp']) - math.log(a[p]['sp'])))[:10]
print("版の間で伸びが大きく違う問題: " + "、".join(f"{p} {a[p]['sp']:.2f}→{b[p]['sp']:.2f}" for p in big))
ba, bb = {p for p in ps if a[p]["sp"] < 1.2}, {p for p in ps if b[p]["sp"] < 1.2}
print(f"伸び < 1.2: rel240 {len(ba)}、rel240b {len(bb)}、両方 {len(ba & bb)}: " + "、".join(sorted(ba & bb)))
print("rel240b だけ: " + "、".join(f"{p} ({a[p]['sp']:.2f})" for p in sorted(bb - ba)))
print("rel240 だけ: " + "、".join(f"{p} ({b[p]['sp']:.2f})" for p in sorted(ba - bb)))
