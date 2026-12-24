"""hsruler の集計: python analysis/hsruler_20261224/summ.py
各回の比 = (今の秒 + 10) / (rel240d の秒 + 10)。スレッドごと・全部で、比の相乗平均、log の標準偏差、95% 区間 (t 分布)、最小・最大を出す。
前の台の CPU (2.10GHz・2.30GHz) 別にも出す。解けなかった回は 600 秒で数え、状態の違いを書き出す。"""
import json, math, statistics as stt
from pathlib import Path
D = Path(__file__).resolve().parent
prev = json.loads((D / "prev.json").read_text())
cur = {}
for l in (D / "res.jsonl").read_text().splitlines():
    if l.strip():
        r = json.loads(l); cur[f"{r['problem']} {r['cfg']}"] = r
def t(res): return min(res.get("time") or 600, 600) if res["status"] in ("Optimal", "Infeasible") else 600
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
       13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042, 39: 2.023}
def tq(df): return T95.get(df) or T95[min(T95, key=lambda d: abs(d - df))]
rows = []
for k, pv in prev.items():
    if k not in cur: continue
    c = cur[k]["result"]
    rows.append((k, k.split()[1], pv["cpu"], t(pv["result"]), t(c), pv["result"]["status"], c["status"], pv["result"].get("objective"), c.get("objective")))
print(f"揃った回 {len(rows)} / {len(prev)}  (台: {next(iter(cur.values()))['cpu'] if cur else '-'})")
print("| 組 | 回数 | 比の相乗平均 | log の標準偏差 | 95% 区間 | 最小 | 最大 |\n|---|---:|---:|---:|---|---:|---:|")
for name, f in (("1T", lambda r: r[1] == "highs_t1"), ("4T", lambda r: r[1] == "highs_t4"), ("全部", lambda r: True),
                ("前が 2.10GHz", lambda r: "2.10GHz" in r[2]), ("前が 2.30GHz", lambda r: "2.30GHz" in r[2])):
    xs = [math.log((r[4] + 10) / (r[3] + 10)) for r in rows if f(r)]
    if len(xs) < 2: continue
    m, s = stt.mean(xs), stt.stdev(xs); h = tq(len(xs) - 1) * s / math.sqrt(len(xs))
    print(f"| {name} | {len(xs)} | {math.exp(m):.3f} | {s:.3f} | [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}] | {math.exp(min(xs)):.3f} | {math.exp(max(xs)):.3f} |")
print("\n各回 (前の秒 → 今の秒、比):")
for k, _, cpu, a, b, sa, sb, za, zb in sorted(rows):
    note = "" if sa == sb else f"  状態 {sa} → {sb}"
    if isinstance(za, (int, float)) and isinstance(zb, (int, float)) and sa == sb == "Optimal" and abs(za - zb) > 1e-6 * max(1, abs(za), abs(zb)):
        note += f"  目的値 {za} → {zb}"
    print(f"  {k:32s} {a:6.1f} → {b:6.1f}  {(b + 10) / (a + 10):.3f}  (前 {cpu.split('@')[-1].split('/')[0].strip()}){note}")
