"""LCGLITE の計測の集計: python summ.py [res.jsonl]
res.jsonl の各回について、状態・秒・ノード・目的値と、ログ (logs/名前.log) の LCGLITE totals (呼んだ・当たった・刈った (LP を省いた)・解・汚れ・
LCG の秒・渡した節・木で効いた節) と、LCGBANK の最後の行の LCG の秒 (全体の LCG) を 1 行ずつ出す。"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
LITE = re.compile(r"LCGLITE totals: calls (\d+) hits (\d+) pruned \(LP skipped\) (\d+) solutions (\d+) tainted (\d+) lcg ([0-9.]+)s \(([0-9.e+]+) ticks\), clauses passed (\d+) used in the tree (\d+)")
BANK = re.compile(r"LCG ([0-9.]+)s of ([0-9.]+)s")
rows = [json.loads(l) for l in (D / (sys.argv[1] if len(sys.argv) > 1 else "res.jsonl")).read_text().splitlines() if l.strip()]
rows.sort(key=lambda r: (r["problem"], r["seed"], r["tag"]))
print(f"{'問題':22s} 種 {'組':5s} {'状態':10s} {'秒':>6s} {'ノード':>8s} {'目的値':>14s} | 呼んだ 当たり 刈った 解 汚れ LCG秒 渡した節 効いた節 | 全体LCG秒")
for r in rows:
    res = r["result"]
    log = D / "logs" / f"{r['name']}.log"
    txt = log.read_text() if log.exists() else ""
    m = LITE.findall(txt)
    lite = m[-1] if m else None
    b = BANK.findall(txt)
    bank = b[-1][0] if b else "-"
    ls = f"{lite[0]:>6s} {lite[1]:>6s} {lite[2]:>6s} {lite[3]:>2s} {lite[4]:>4s} {float(lite[5]):6.1f} {lite[7]:>8s} {lite[8]:>8s}" if lite else " " * 52
    obj = res.get("objective")
    print(f"{r['problem']:22s} {r['seed']:2d} {r['tag']:5s} {str(res.get('status')):10s} {res.get('time') or 0:6.1f} {str(res.get('nodes')):>8s} {('%.6g' % obj) if obj is not None else '-':>14s} | {ls} | {bank}")
