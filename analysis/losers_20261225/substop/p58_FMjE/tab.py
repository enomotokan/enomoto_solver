"""P58 1T 種 1 の def と 1f の表: python3 tab.py [res_p58.jsonl]。比は (秒+10) と手間 (TICKSUM) の幾何平均の比 (1f / def)、95% は問題の再抽出。
SUBSTOP の止めた回数はログの「SUBSTOP: stopping a root sub-MIP」の行から数え、そのうち f の止め方 (「the tree weight does not shrink fast enough」) を別に出す。"""
import gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = {(r["problem"], r["tag"][:2]): r for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else D / "res_p58.jsonl"))}
def log(r): return gzip.open(D / f"logs/{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz", "rt", errors="replace").read()
rows = []
for p in sorted({k[0] for k in R}):
    if (p, "de") not in R or (p, "f1") not in R: continue
    x, y = R[(p, "de")], R[(p, "f1")]; lx, ly = log(x), log(y)
    tk = [float((re.findall(r"^TICKSUM builds=\d+ total=(\S+)", l, re.M) or ["nan"])[-1]) * 1e-9 for l in (lx, ly)]
    rows.append((p, x["result"], y["result"], tk, len(re.findall(r"shrink fast enough", ly)), len(re.findall(r"SUBSTOP: stopping a root sub-MIP", ly))))
print("問題 | 既定 秒 状態 | 1f 秒 状態 | 秒の比 手間の比 | f の止め 止め全部")
for p, x, y, tk, ns, na in rows:
    print(f"{p:28} | {x['time']:7.2f} {x['status'][:7]:7} | {y['time']:7.2f} {y['status'][:7]:7} | {(y['time']+10)/(x['time']+10):6.3f} {(tk[1]/tk[0] if tk[0] else float('nan')):6.3f} | {ns} {na}")
def gm(v, lab):
    v = [math.log(a) for a in v if a > 0 and math.isfinite(a)]
    if not v: return
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
    print(f"{lab}: {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}] n={len(v)}")
gm([(y["time"]+10)/(x["time"]+10) for _, x, y, *_ in rows], "秒 (+10) の比"); gm([r[3][1]/r[3][0] for r in rows if r[3][0]], "手間の比")
for lab, S in (("f が止めた問題", [r for r in rows if r[4]]), ("ほかの理由だけで止めた問題", [r for r in rows if r[5] and not r[4]]), ("1 度も止めなかった問題", [r for r in rows if not r[5]])):
    gm([(y["time"]+10)/(x["time"]+10) for _, x, y, *_ in S], f"{lab} 秒"); gm([r[3][1]/r[3][0] for r in S if r[3][0]], f"{lab} 手間")
print("解けた数", sum(r[1]["status"] == "optimal" for r in rows), "→", sum(r[2]["status"] == "optimal" for r in rows), "/", len(rows))
for p, x, y, *_ in rows:
    if x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-4 * (1 + abs(x["objective"])): print("目的値の食い違い", p, x["objective"], y["objective"])
    if x["status"] != y["status"]: print("状態の違い", p, x["status"], y["status"], x["objective"], y["objective"], x["bound"], y["bound"])
