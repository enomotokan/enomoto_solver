"""HiGHS のログを再スタートで区切り、下界が伸びた段を分ける。python3 rstseg.py <log.gz> ...
段: 前の区間の終わり → 根の 1 行目 (前処理の縮み) → 根のカットの終わり (同じノード数の最後の行) → 木の終わり。"""
import gzip, re, sys
from pathlib import Path
from rate import solu
def row(l):
    m = re.match(r"^\s[A-Zu]?\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s+([\d.]+)s", l)
    return (int(m[1]), int(m[3]), float(m[5]), m[6], float(m[12])) if m and m[5] not in ("-inf", "inf") else None
for f in sys.argv[1:]:
    p = re.match(r"tr_h_(.*)_highs", Path(f).name)[1]; v = float(solu[p]["value"]); segs = [[]]; info = [""]; sub = None
    for l in gzip.open(f, "rt", errors="replace"):
        if "estarting search" in l or "restarting" in l and "inactive" in l: segs.append([]); info.append("根" if "inactive" in l else "木")
        elif l.startswith("Model after restart"): info[-1] += " " + re.search(r"has (\d+ rows, \d+ cols)", l)[1]
        elif (r := row(l)): segs[-1].append(r)
    g = lambda x: abs(v - x) / max(1, abs(v)); tot = {"前処理": 0, "根": 0, "木": 0}; prev = None; first = None
    print(f"== {p} (最適値 {v:.10g})")
    for s, i in zip(segs, info):
        if not s: continue
        n0 = s[0][0]; root = [r for r in s if r[0] == n0]; a, b, c = s[0][2], root[-1][2], s[-1][2]
        if prev is not None: tot["前処理"] += abs(a - prev); tot["根"] += abs(b - a); tot["木"] += abs(c - b)
        else: first = c
        print(f"  {i or '始め'}: ノード {n0}〜{s[-1][0]}、{s[0][4]:.0f}〜{s[-1][4]:.0f} 秒、下界の g {g(a):.4g} →根 {g(b):.4g} →木 {g(c):.4g}、暫定解 {s[-1][3]}")
        prev = c
    print("  再スタートの後の伸びの内訳 (最適値に対する割合):", {k: f"{t / max(1, abs(v)):.4g}" for k, t in tot.items()}, f"、最初の区間の終わりの g {g(first):.4g}")
