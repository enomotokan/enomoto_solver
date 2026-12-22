"""proofcmp の集計: python3 analysis/proofcmp_20261222/ana.py [表の名] → 問題・種ごとに当方と HiGHS を並べる。
- 状態・秒・ノード数・1 ノードの ms (秒 ÷ ノード数)・根の界・下界の推移 (60・150・300・600 秒の時点の下界と開いたノード)。
- 当方の下界は経過の行 `MIP: 秒 nodes N open O lb L` (開いたノードの下界の最小、主スレッド)。根の界は結果の root_bound。
- HiGHS の下界はログの表の BestBound。根の界はノード 0 の最後の行の BestBound。
- 最適値との差は (最適値 − 下界) / max(1, |最適値|) の相対で出す。"""
import glob, gzip, json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
TAB = sys.argv[1] if len(sys.argv) > 1 else ""
OPT = {r["problem"]: r["opt"] for r in json.load(open(D / "probs.json"))}
if (D / "probs_nat.json").exists(): OPT.update({r["problem"]: r["opt"] for r in json.load(open(D / "probs_nat.json"))})
T_AT = (60, 150, 300, 600)
RO = re.compile(r"^MIP: +([0-9.]+)s nodes +(\d+) open +(\d+) lb (\S+) ub (\S+)")
RH = re.compile(r"^ *([A-Z]?) +(\d+) +(\d+) +(\d+) +([0-9.]+)% +(\S+) +(\S+) +(\S+)% .* ([0-9.]+)s *$")


def traj(p, s, arm, solver):
    f = D / "logs" / f"{p}_s{s}_{arm}.log.gz"
    if not f.exists(): return [], None, {}
    pts, root, info = [], None, {}
    for l in gzip.open(f, "rt", errors="replace"):
        if solver == "ours":
            m = RO.match(l)
            if m: pts.append((float(m[1]), int(m[2]), int(m[3]), float(m[4])))
            if "start solution from before the restart: accepted true" in l: info["start"] = "受"
            elif "start solution is not feasible in the presolved problem" in l: info.setdefault("start", "捨")
            mi = re.match(r"^MIP: new incumbent (\S+) at node (\d+) \(([0-9.]+)s\)", l)
            if mi and "inc_t" not in info and abs(float(mi[1]) - OPT[p]) <= 1e-6 * max(1, abs(OPT[p])): info["inc_t"] = float(mi[3])
            if l.startswith("MIP: TREE restart:"): info["trst"] = info.get("trst", 0) + 1
        else:
            m = RH.match(l)
            if m:
                try: lb = float(m[6])
                except ValueError: continue
                t = float(m[9]); pts.append((t, int(m[2]), int(m[3]), lb))
                if int(m[2]) == 0: root = lb
            if "Restarting" in l or "restart" in l.lower() and "Presolv" not in l and "symmetry" not in l.lower():
                if re.search(r"(?i)\brestart", l): info["rst_lines"] = info.get("rst_lines", 0) + 1
    return pts, root, info


def at(pts, t):
    v = [x for x in pts if x[0] <= t]
    return v[-1] if v else None


def gap(p, lb):
    if lb is None or not math.isfinite(lb): return float("nan")
    return (OPT[p] - lb) / max(1.0, abs(OPT[p]))


rows = defaultdict(dict)
for f in glob.glob(str(D / f"res{TAB}_s*_*.jsonl")):
    for l in open(f):
        r = json.loads(l); rows[(r["problem"], r["seed"])][r["arm"]] = r
order = [r["problem"] for r in json.load(open(D / "probs.json"))] + [r["problem"] for r in json.load(open(D / "probs_nat.json"))]
print(f"{'問題':22s} 種 腕     状態        秒   ノード  ms/節  根の界との差  " + "  ".join(f"{t}s 差/開" for t in T_AT))
for (p, s) in sorted(rows, key=lambda k: (order.index(k[0]), k[1])):
    for arm, r in sorted(rows[(p, s)].items()):
        res = r["result"]; pts, hroot, info = traj(p, s, arm, r["solver"])
        root = res.get("root_bound") if r["solver"] == "ours" else hroot
        st = str(res.get("status"))[:10]; t = res.get("time") or float("nan"); n = res.get("nodes") or 0
        cols = []
        for T in T_AT:
            x = at(pts, T)
            cols.append(f"{gap(p, x[3]):.1e}/{x[2]}" if x else "-")
        extra = " ".join(f"{k}={v}" for k, v in info.items())
        print(f"{p:22s} {s}  {arm:6s} {st:10s} {t:6.1f} {n:8d} {1000 * t / max(n, 1):6.2f}  {gap(p, root):10.2e}  " + "  ".join(f"{c:>14s}" for c in cols) + f"  {extra}")
