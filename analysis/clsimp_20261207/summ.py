"""集計: python analysis/clsimp_20261207/summ.py [res_s0.jsonl ...] → 標準出力 (複数のファイルは後のものが同じ組を上書きする)。
- 問題 × スレッド数ごとに、4 腕 (def・cls・pa・pacls) の時間 (種 1・2、解けなければ 300 秒) を並べる。
- 比: cls/def・pa/def・pacls/pa (種ごとの比の幾何平均)。
- CLSIMP の数 (removed・shrunk・shrunk_lits・units・pairs・vivified・ssr・ticks・calls) と check_fail。
- PRELCG の clsimp 欄 (前処理の LCG の回の終わりで走った分)。
- 誤答: optimal と言った腕どうしで目的値が食い違うもの。"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
FS = [Path(a) for a in sys.argv[1:]] or [D / "res_s0.jsonl"]
R = {}
for ln in (x for f in FS for x in f.read_text().splitlines()):
    if not ln.strip():
        continue
    r = json.loads(ln)
    arm, th = r["cfg"].split("_")
    R[(r["problem"], th, arm, r["seed"])] = r
ARMS = ["def", "cls", "pa", "pacls"]
PROBS = []
for k in R:
    if k[0] not in PROBS:
        PROBS.append(k[0])


DONE = ("optimal", "infeasible")


def tm(r):
    x = r["result"]
    return x["time"] if x["status"] in DONE else 300.0


def gm(v):
    return math.exp(sum(math.log(a) for a in v) / len(v)) if v else float("nan")


print("時間 (秒、種1/種2、* は 300 秒で解けず。optimal・infeasible を解けたとする)")
print(f"{'問題':22s} th " + " ".join(f"{a:>15s}" for a in ARMS) + "   cls/def pa/def pacls/pa")
tot = defaultdict(lambda: defaultdict(list))
solved = defaultdict(int)
for th in ("t1", "t4"):
    for p in PROBS:
        cells, t = [], {}
        for a in ARMS:
            s = []
            for sd in (1, 2):
                r = R.get((p, th, a, sd))
                if r is None:
                    s.append("-")
                    continue
                t[(a, sd)] = tm(r)
                ok = r["result"]["status"] in DONE
                solved[(th, a)] += ok
                s.append(f"{tm(r):.1f}" + ("" if ok else "*"))
            cells.append("/".join(s))
        rat = []
        for x, y in (("cls", "def"), ("pa", "def"), ("pacls", "pa")):
            v = [t[(x, sd)] / t[(y, sd)] for sd in (1, 2) if (x, sd) in t and (y, sd) in t]
            if v:
                tot[th][(x, y)].extend(v)
            rat.append(f"{gm(v):7.2f}" if v else "      -")
        print(f"{p:22s} {th} " + " ".join(f"{c:>15s}" for c in cells) + "   " + " ".join(rat))
    print(f"{'(幾何平均)':20s} {th} " + " " * 64 + "   " + " ".join(f"{gm(tot[th][k]):7.2f}" for k in (("cls", "def"), ("pa", "def"), ("pacls", "pa"))))
print()
print("解けた数 (300 秒以内):", ", ".join(f"{th} {a}={solved[(th, a)]}" for th in ("t1", "t4") for a in ARMS))
print()
print("CLSIMP の数 (種1・種2 の和)")
K = ["calls", "ran", "removed", "shrunk", "shrunk_lits", "units", "pairs", "vivified", "ssr", "check_fail"]
print(f"{'問題':22s} th arm   " + " ".join(f"{k:>10s}" for k in K) + "      Gtick")
for th in ("t1", "t4"):
    for p in PROBS:
        for a in ("cls", "pacls"):
            s = defaultdict(float)
            any_ = False
            for sd in (1, 2):
                r = R.get((p, th, a, sd))
                c = r and r["result"].get("clsimp")
                if c:
                    any_ = True
                    for k in K + ["ticks"]:
                        s[k] += c.get(k, 0)
            if any_:
                print(f"{p:22s} {th} {a:5s} " + " ".join(f"{int(s[k]):10d}" for k in K) + f" {s['ticks'] / 1e9:10.2f}")
print()
print("PRELCG の clsimp 欄 (pacls、種ごと)")
for th in ("t1", "t4"):
    for p in PROBS:
        for sd in (1, 2):
            r = R.get((p, th, "pacls", sd))
            pl = r and r["result"].get("prelcg")
            if pl and "clsimp" in pl:
                print(f"  {p:22s} {th} s{sd} {pl['clsimp']}")
print()
bad = []
for (p, th, a, sd), r in R.items():
    x = r["result"]
    if x["status"] != "optimal":
        continue
    for (p2, th2, a2, sd2), r2 in R.items():
        if p2 == p and r2["result"]["status"] == "optimal" and abs(r2["result"]["objective"] - x["objective"]) > 1e-6 * max(1, abs(x["objective"])):
            bad.append((p, th, a, sd, x["objective"], th2, a2, sd2, r2["result"]["objective"]))
st = defaultdict(set)
for (p, th, a, sd), r in R.items():
    if r["result"]["status"] in DONE:
        st[p].add(r["result"]["status"])
for p, v in st.items():
    if len(v) > 1:
        bad.append((p, "optimal と infeasible の食い違い"))
print("誤答 (optimal どうしの目的値、または optimal/infeasible の食い違い):", len(bad))
for b in bad[:10]:
    print("  ", b)
