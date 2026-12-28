"""DFPROBE の働く問題の数え (P58 ∪ 240 問、1T・20 秒、ログの `MIP: DFPROBE` の行): 同値の数・probing の回数・手間・秒・上限に着いたか。
使い方: python3 dfpcnt_tab.py [札 dfpcnt_1T]"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"; T = sys.argv[1] if len(sys.argv) > 1 else "dfpcnt_1T"
P58 = set(json.load(open(D.parents[1] / "analysis/lcggain_20261208/p58.json")))
rows, none = [], []
for p in open(D / "names256.txt").read().split():
    f = L / f"{T}_{p}_s1.log.gz"
    if not f.exists():
        continue
    x = gzip.open(f, "rt").read()
    m = re.search(r"MIP: DFPROBE: probed (\d+) times \((\d+) binaries, (\d+) passes\), added (\d+) equivalence rows(, stopped by the work limit)? \(work (\S+) of (\S+), (\S+)s\)", x)
    if not m:
        none.append(p); continue
    rows.append((p, int(m[4]), int(m[2]), int(m[1]), int(m[3]), bool(m[5]), float(m[6]), float(m[8])))
work = [r for r in rows if r[1] > 0]
print(f"DFPROBE が回った問題 {len(rows)} (回らなかった {len(none)}: 前処理が 20 秒で届かないか 0-1 列なし)")
print(f"同値を 1 対以上足した問題 {len(work)} (P58 {sum(r[0] in P58 for r in work)})、手間の上限に着いた問題 {sum(r[5] for r in rows)}")
print(f"秒の合計 {sum(r[7] for r in rows):.2f}、1 秒以上 {sum(r[7] >= 1 for r in rows)} 問、働かない問題の秒の合計 {sum(r[7] for r in rows if r[1] == 0):.2f}")
print("\n| 問題 | 同値 | 0-1 列 | probing | 周 | 上限 | 秒 |"); print("|---|---|---|---|---|---|---|")
for r in sorted(rows, key=lambda r: (-r[1], -r[7])):
    if r[1] > 0 or r[5] or r[7] >= 0.5:
        print(f"| {'P58 ' if r[0] in P58 else ''}{r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {'着く' if r[5] else ''} | {r[7]:.2f} |")
print("\n回らなかった:", " ".join(none))
