"""P58 の表: python3 tab_p58.py res_p58.jsonl [_t1|_t4]。比は (秒+10) と手間の幾何平均の比 (acd / def)、95% は問題の再抽出。
中心を求めた秒・固定した列はログの ACFIX=d の行 (外側の求解の最初の 1 回。再スタートのたびに回るので回数も出す)。"""
import gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; suf = sys.argv[2] if len(sys.argv) > 2 else "_t1"
R = {}
for r in map(json.loads, open(sys.argv[1])):
    if r["tag"].endswith(suf): R[(r["problem"], r["seed"], r["tag"][:3])] = r
def log(r):
    t = "" if r["threads"] == 1 else f"_t{r['threads']}"
    return gzip.open(D / f"logs_ab/{r['tag']}_{r['problem']}_s{r['seed']}{t}_ours.log.gz", "rt", errors="replace").read()
rows = []
for (p, s, a) in sorted(R):
    if a != "def" or (p, s, "acd") not in R: continue
    x, y = R[(p, s, "def")], R[(p, s, "acd")]; lx, ly = log(x), log(y)
    tk = [float((re.findall(r"^TICKSUM builds=\d+ total=(\S+)", l, re.M) or ["nan"])[-1]) * 1e-9 for l in (lx, ly)]
    ac = re.findall(r"ACFIX=d: LP bounds global (\w+), dual (\w+), -L (\S+); fixed (\d+) .*? and (\d+) at .*?tightened (\d+)\+(\d+) .*?, ([\d.]+)s\)", ly)
    fail = [float(v) for v in re.findall(r"ACFIX=d: the zero-cost IPM failed \((?:work [\d.]+, )?([\d.]+)s\)", ly)]
    sec = sum(float(a[7]) for a in ac) + sum(fail); fx = sum(int(a[3]) + int(a[4]) for a in ac)
    rows.append((p, s, x["result"], y["result"], tk, len(ac) + len(fail), len(fail), sum(a[0] == "false" for a in ac), fx, sum(int(a[5]) + int(a[6]) for a in ac), sec))
print("問題 種 | 既定 秒 状態 | d 秒 状態 | 秒の比 手間の比 | 中心 回 失敗 境界狭 固定 締め 秒")
for p, s, x, y, tk, n, nf, nb, fx, tg, sec in rows:
    print(f"{p:28} {s} | {x['time']:7.2f} {x['status'][:7]:7} | {y['time']:7.2f} {y['status'][:7]:7} | {(y['time']+10)/(x['time']+10):6.3f} {(tk[1]/tk[0] if tk[0] else float("nan")):6.3f} | {n} {nf} {nb} {fx} {tg} {sec:.2f}")
def gm(v, lab):
    v = [math.log(a) for a in v if a > 0 and math.isfinite(a)]
    if not v: return
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
    print(f"{lab}: {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}] n={len(v)}")
gm([(y["time"]+10)/(x["time"]+10) for _, _, x, y, *_ in rows], "秒 (+10) の比"); gm([r[4][1]/r[4][0] for r in rows if r[4][0]], "手間の比")
F = [r for r in rows if r[8] + r[9] > 0]; G = [r for r in rows if r[8] + r[9] == 0]
for lab, S in (("固定・締めあり", F), ("固定なし", G)):
    gm([(y["time"]+10)/(x["time"]+10) for _, _, x, y, *_ in S], f"{lab} 秒"); gm([r[4][1]/r[4][0] for r in S if r[4][0]], f"{lab} 手間")
print("解けた数", sum(r[2]["status"] == "optimal" for r in rows), "→", sum(r[3]["status"] == "optimal" for r in rows))
for p, s, x, y, *_ in rows:
    if x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-4 * (1 + abs(x["objective"])) * 1.01: print("目的値の食い違い", p, s, x["objective"], y["objective"])
