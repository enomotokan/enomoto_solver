"""試作 ROWKEEP_COST の比べ (10 問 × off・rk・cost × 種 1〜3、1T・300 秒) の表: python analysis/rowkeep_20261222/cost_sum.py
問題ごとの秒 (種 1 / 2 / 3)、rk / off・cost / off・cost / rk の (秒 + 10) の比の幾何平均、全体 (30 組) の比、解けた数、目的値の食い違い、
cost の行 (MIP: ROWKEEP cost) の C・c̄・戻ったことのある行・外した回数・戻った回数 (3 種の和)。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in (D / "res_cost_GGo5.jsonl").read_text().splitlines():
    if l.strip():
        e = json.loads(l); R[(e["problem"], e["cfg"][:-3], e["seed"])] = e["result"]
P = ["neos5", "rout", "timtab1", "noswot", "misc07", "qiu", "neos-911970", "30n20b8", "mc11", "mik-250-20-75-4"]
A = ["off", "rk", "cost"]
t = lambda r: min(r["time"], 300) + 10
g = lambda v: math.exp(sum(math.log(x) for x in v) / len(v))
print("| 問題 | off 秒 | rk 秒 | cost 秒 | rk/off | cost/off | cost/rk |\n|---|---|---|---|---|---|---|")
allr = {"rk": [], "cost": [], "cr": []}
sol = {a: 0 for a in A}; bad = []
for p in P:
    c = lambda a: " / ".join("TL" if R[(p, a, s)]["status"] == "time_limit" else f"{R[(p, a, s)]['time']:.1f}" for s in (1, 2, 3))
    rk = [t(R[(p, "rk", s)]) / t(R[(p, "off", s)]) for s in (1, 2, 3)]
    co = [t(R[(p, "cost", s)]) / t(R[(p, "off", s)]) for s in (1, 2, 3)]
    cr = [t(R[(p, "cost", s)]) / t(R[(p, "rk", s)]) for s in (1, 2, 3)]
    allr["rk"] += rk; allr["cost"] += co; allr["cr"] += cr
    for s in (1, 2, 3):
        for a in A:
            sol[a] += R[(p, a, s)]["status"] == "optimal"
        objs = [R[(p, a, s)]["objective"] for a in A if R[(p, a, s)]["status"] == "optimal"]
        if objs and max(objs) - min(objs) > 1e-6 * max(1, abs(objs[0])): bad.append((p, s, objs))
    print(f"| {p} | {c('off')} | {c('rk')} | {c('cost')} | {g(rk):.2f} | {g(co):.2f} | {g(cr):.2f} |")
print(f"\n- 30 組: rk/off {g(allr['rk']):.3f}、cost/off {g(allr['cost']):.3f}、cost/rk {g(allr['cr']):.3f}。解けた数 " + "・".join(f"{a} {sol[a]}" for a in A) + f"。目的値の食い違い {bad if bad else 'なし'}")
print("\ncost の数え (3 種の和):\n\n| 問題 | C の平均 | c̄ の平均 | 戻ったことのある行 | 外した回数 | 戻った回数 | 新しい判定で外さなかった (今の判定なら外した) |\n|---|---|---|---|---|---|---|")
for p in P:
    cs, cb, rows, dd, rr, kept = [], [], 0, 0, 0, 0
    for s in (1, 2, 3):
        f = D / "logs_cost" / f"{p}_cost_t1_s{s}.log.gz"
        L = [l for l in gzip.open(f, "rt") if l.startswith("MIP: ROWKEEP cost")] if f.exists() else []
        if not L: continue
        m = re.search(r"C ([\d.e+-]+) .*cbar ([\d.e+-]+) \| rows returned at least once (\d+) removals (\d+) returns (\d+) \| judged \d+ removed \d+ kept but due by the old rule (\d+)", L[-1])
        cs.append(float(m[1])); cb.append(float(m[2])); rows += int(m[3]); dd += int(m[4]); rr += int(m[5]); kept += int(m[6])
    if cs:
        print(f"| {p} | {sum(cs)/len(cs):.3e} | {sum(cb)/len(cb):.3e} | {rows} | {dd} | {rr} | {kept} |")
