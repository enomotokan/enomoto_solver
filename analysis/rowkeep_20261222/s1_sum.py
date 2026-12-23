"""段 1 (13 問 × 5 腕、1T・300 秒・種 1・2) の表: python analysis/rowkeep_20261222/s1_sum.py
問題 × 腕ごとに 秒 (種 1 / 2、括弧は (秒 + 10) の幾何平均 − 10、TL は 300 秒)、1 ノードあたりの LP の反復 (TICKSUM の lpit / ノード、2 種の平均)、
外した行のうち戻った割合 ((確かめで戻った + 分離でまた加わった) / 外した、2 種の和) を出し、最後に遅れの 7 問・得の 6 問・全体の幾何平均を出す。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
ARMS = ["off", "rk", "rkc", "rkrc", "rkrcx"]
SLOW = ["timtab1", "noswot", "rout", "neos-3627168-kasai", "eil33-2", "30n20b8", "neos-933966"]
GAIN = ["mik-250-20-75-4", "neos-911970", "roll3000", "mc11", "rococoC10-001000", "neos-2978193-inde"]
R = {}
for l in (D / "res_s1_GGo5.jsonl").read_text().splitlines():
    if l.strip():
        e = json.loads(l); R[(e["problem"], e["cfg"][:-3], e["seed"])] = e["result"]


def logv(p, a, s):
    f = D / "logs_s1" / f"{p}_{a}_t1_s{s}.log.gz"
    if not f.exists(): return None, None
    L = gzip.open(f, "rt").read().splitlines()
    ts = [l for l in L if l.startswith("TICKSUM")]
    lpit = float(re.search(r"lpit=(\d+)", ts[-1])[1]) if ts else None
    rk = [l for l in L if l.startswith("MIP: ROWKEEP stats")]
    ret = None
    if rk:
        m = lambda pat: float(re.search(pat, rk[-1])[1])
        ret = (m(r"\| removed ([\d.]+)"), m(r"\| returned ([\d.]+)") + m(r"re-separated ([\d.]+)"))
    return lpit, ret


def sg(ts):
    return math.exp(sum(math.log(min(t, 300) + 10) for t in ts) / len(ts)) - 10


print("| 問題 | " + " | ".join(f"{a} 秒" for a in ARMS) + " | 反復/ノード " + " / ".join(ARMS) + " | 戻った割合 " + " / ".join(ARMS[1:]) + " |")
print("|---|" + "---|" * len(ARMS) + "---|---|")
agg = {a: {"slow": [], "gain": []} for a in ARMS}
for p in SLOW + GAIN:
    cells, ipn, retf = [], [], []
    for a in ARMS:
        rs = [R.get((p, a, s)) for s in (1, 2)]
        if any(r is None for r in rs):
            cells.append("-"); ipn.append("-"); retf.append("-"); continue
        t = [r["time"] for r in rs]
        agg[a]["slow" if p in SLOW else "gain"] += t
        cells.append(" / ".join("TL" if r["status"] == "time_limit" else f"{r['time']:.1f}" for r in rs) + f" ({sg(t):.1f})")
        v = [logv(p, a, s) for s in (1, 2)]
        it = [x[0] / max(r["nodes"], 1) for x, r in zip(v, rs) if x[0] is not None]
        ipn.append(f"{sum(it)/len(it):.1f}" if it else "-")
        if a != "off":
            rm = sum(x[1][0] for x in v if x[1]); bk = sum(x[1][1] for x in v if x[1])
            retf.append(f"{bk/rm:.2f}" if rm else "-")
    print(f"| {p} | " + " | ".join(cells) + " | " + " / ".join(ipn) + " | " + " / ".join(retf[1:]) + " |")
print()
for k, name in (("slow", "遅れの 7 問"), ("gain", "得の 6 問")):
    print(f"- {name} (14 組): " + "、".join(f"{a} {sg(agg[a][k]):.1f}" for a in ARMS if agg[a][k]))
print("- 全体 (26 組): " + "、".join(f"{a} {sg(agg[a]['slow'] + agg[a]['gain']):.1f}" for a in ARMS if agg[a]["slow"]))
print("- 解けた数: " + "、".join(f"{a} {sum(1 for (p, b, s), r in R.items() if b == a and r['status'] in ('optimal', 'infeasible'))}" for a in ARMS))
print()
print("off より遅い (2 種の幾何平均で 5% 以上) 腕の、秒の差のノード数の分と 1 ノードあたりの秒の分 (ln の比で分ける、2 種の和):\n")
print("| 問題 | 腕 | off → 腕 秒 (2 種の和) | ノード (和) | ノード数の分 | 1 ノードあたりの秒の分 |")
print("|---|---|---|---|---|---|")
for p in SLOW + GAIN:
    o = [R.get((p, "off", s)) for s in (1, 2)]
    if any(r is None for r in o): continue
    for a in ARMS[1:]:
        k = [R.get((p, a, s)) for s in (1, 2)]
        if any(r is None for r in k): continue
        if sg([r["time"] for r in k]) < 1.05 * sg([r["time"] for r in o]): continue
        To, Tk = sum(min(r["time"], 300) for r in o), sum(min(r["time"], 300) for r in k)
        No, Nk = sum(max(r["nodes"], 1) for r in o), sum(max(r["nodes"], 1) for r in k)
        d = Tk - To; L = math.log(Tk / To)
        pn = d * math.log(Nk / No) / L
        print(f"| {p} | {a} | {To:.1f} → {Tk:.1f} | {No} → {Nk} | {pn:+.1f} | {d - pn:+.1f} |")
