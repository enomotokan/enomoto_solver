"""res_winner.jsonl (4T・120 秒・種 1〜8、尺度つきの写しを切って、早い者勝ち rsx と内点法に答えさせる rip) を、
最初の根の LP で実際に答えた走者で分けて、秒とノードを比べる。p は同じ種の中で符号を入れ替える検定 (両側、全 2^k 通り)"""
import collections, gzip, itertools, json, math, re, statistics as st
from pathlib import Path
D = Path(__file__).resolve().parent; R = collections.defaultdict(lambda: collections.defaultdict(dict)); C = collections.Counter(); objs = collections.defaultdict(set)
for l in open(D / "res_winner.jsonl"):
    r = json.loads(l); x = r["result"]
    s = gzip.open(D.parent / f"lcgol_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}_t4_ours.log.gz", "rt").read()
    m = re.search(r"solving the root LP(.*?)root LP work", s, re.S)  # その前の「won」は前処理の検査の LP (多くは Infeasible)
    m = m and re.search(r"MIP root race: (simplex|ipm_crossover) won", m[1]); w = {"simplex": "単体法", "ipm_crossover": "内点法"}[m[1]] if m else "?"
    C[r["tag"], w] += 1; C["状態", x["status"]] += 1; C["警告", len(x.get("warn") or [])] += 1
    R[r["problem"]][r["tag"]][r["seed"]] = (w, x["time"], x["nodes"], x["root_lp_value"], x["root_bound"], x["status"])
    if x["status"] == "optimal": objs[r["problem"]].add(round(x["objective"], 4))
print(dict(C)); print("値が割れた問題", {p: v for p, v in objs.items() if len(v) > 1})
def perm(d):
    o = abs(sum(d)); return sum(abs(sum(a * b for a, b in zip(d, sg))) >= o - 1e-12 for sg in itertools.product((1, -1), repeat=len(d))) / 2 ** len(d)
print("| 問題 | 組 | 秒 単体法 | 秒 内点法 | (秒+1) の比 | p | ノード 単体法 | ノード 内点法 | (ノード+1) の比 | p | 単体法の種による揺れ (秒+1、倍率) |\n|---|---|---|---|---|---|---|---|---|---|---|"); T = []; N = []
for p, d in sorted(R.items()):
    k = [s for s in d["rsx_4T"] if d["rsx_4T"][s][0] == "単体法" and d["rip_4T"][s][0] == "内点法"]
    a = [d["rsx_4T"][s] for s in k]; b = [d["rip_4T"][s] for s in k]
    if not k: print(p, "組なし"); continue
    q = lambda i: [math.log(y[i] + 1) - math.log(x[i] + 1) for x, y in zip(a, b)]; t, n = q(1), q(2); T.append(st.mean(t)); N.append(st.mean(n))
    f = lambda v, i, z: f"{st.median(x[i] for x in v):{z}} ({min(x[i] for x in v):{z}}〜{max(x[i] for x in v):{z}})"
    print(f"| {p} | {len(k)} | {f(a,1,'.2f')} | {f(b,1,'.2f')} | {math.exp(st.mean(t)):.3f} | {perm(t):.2f} | {f(a,2,'.0f')} | {f(b,2,'.0f')} | {math.exp(st.mean(n)):.2f} | {perm(n):.2f} | {math.exp(st.pstdev(math.log(x[1]+1) for x in a)):.2f} |")
import random; random.seed(1)
for nm, V in (("秒+1", T), ("ノード+1", N)):
    B = sorted(st.mean(random.choices(V, k=len(V))) for _ in range(20000)); print(f"{nm}: {len(V)} 問の幾何平均 {math.exp(st.mean(V)):.3f} [{math.exp(B[500]):.3f}, {math.exp(B[19500]):.3f}]、p {perm(V):.2f}")
print("早い者勝ちで内点法が答えた走 (同じ種の「内点法に答えさせる」走と並べる): 問題 種 秒 ノード | 秒 ノード")
for p, d in sorted(R.items()):
    for k, a in sorted(d["rsx_4T"].items()):
        if a[0] == "内点法": b = d["rip_4T"][k]; print(f"  {p} {k}: {a[1]:.2f} {a[2]:.0f} | {b[1]:.2f} {b[2]:.0f}")
