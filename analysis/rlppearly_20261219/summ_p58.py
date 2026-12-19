"""res_p58.jsonl (P58 + lcgproof の 69 問、D = 既定・E = ROOTLPP_EARLY、種 1・60 秒) をスレッド数ごとにまとめる。
時間の比 E/D は 1 秒ずらしの幾何平均 (時間切れは 60 秒)、区間は問題を引き直す 2000 回のブートストラップの 95%。
ROOTLPP の行 (段 r) から、固定の数・根の界の変化・秒と、STAGEEFF r で止まった数を数える。python3 summ_p58.py [res_p58.jsonl]"""
import json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_p58.jsonl")]
def rl(r):
    for l in r["result"].get("ext", []):
        m = re.search(r"ROOTLPP: probed (\d+) columns.*fixed by the probing (\d+);.*root bound (\S+) -> (\S+);.*; ([\d.]+)s", l)
        if m: return int(m[1]), int(m[2]), float(m[3]), float(m[4]), float(m[5])
    return None
def stopped(r): return any(l.startswith("MIP: STAGEEFF r") for l in r["result"].get("ext", []))
for th in sorted({r["threads"] for r in rows}):
    by = {}
    for r in rows:
        if r["threads"] == th: by.setdefault(r["problem"], {})[r["cfg"].split("_")[0]] = r
    pairs = [(p, d["D"], d["E"]) for p, d in by.items() if "D" in d and "E" in d]
    t = lambda r: min(float(r["result"].get("time") or 60), 60.0) if r["result"].get("status") == "optimal" else 60.0
    lr = [math.log((t(e) + 1) / (t(d) + 1)) for _, d, e in pairs]
    g = math.exp(sum(lr) / len(lr)); rnd = random.Random(1); bs = []
    for _ in range(2000):
        s = [rnd.choice(lr) for _ in lr]; bs.append(math.exp(sum(s) / len(s)))
    bs.sort()
    sol = [sum(r["result"].get("status") == "optimal" for _, *x in pairs for r in [x[i]]) for i in (0, 1)]
    print(f"== {th}T: {len(pairs)} 問、E/D {g:.3f} [{bs[50]:.3f}, {bs[1949]:.3f}]、解けた D {sol[0]} / E {sol[1]}")
    nst = sum(stopped(e) for _, _, e in pairs); print(f"  E で STAGEEFF r が止めた問題 {nst}")
    print(f"  {'問題':24s} {'D: 状態 秒 ノード | 試した 固定 界の上がり ROOTLPP秒':58s} || E")
    for p, d, e in pairs:
        a, b = rl(d), rl(e)
        if a == b and a is None: continue
        if a == b or (a and b and a[:4] == b[:4] and abs(t(d) - t(e)) < 0.15 * max(t(d), 1) and d["result"].get("nodes") == e["result"].get("nodes")): continue
        f = lambda r, x: f"{r['result']['status'][:4]} {t(r):5.1f} {r['result'].get('nodes') or 0:7d} | " + (f"{x[0]:4d} {x[1]:4d} {x[3] - x[2]:+.3e} {x[4]:6.2f}" if x else "-")
        print(f"  {p:24s} {f(d, a):58s} || {f(e, b)}{'  [止]' if stopped(e) else ''}")
