"""試作 ENOMOTO_MIP_PRR_SMALLER (prrepeat.md の 5 節) の集計。python3 prrs_ana.py res.jsonl [札の前置き 既定 prrs] [P の問題数 既定 58]
- 問題ごと: 種ごとの秒 (時間切れは上限)、(秒 + 10) の相乗平均の比 sm/def。
- 全体: 動いた問題の比と、判断が変わらない残りの問題を比 1 として P の問題数に直した比。どちらも問題で引き直す bootstrap の 95% 区間。
- 道筋の揺れを除いた見方: 最初の根の LP の行・非零、根の LP の 1 反復の tick-s、木の LP の 1 反復の秒 (node diag)、採ったか。"""
import gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
res = sys.argv[1]; pre = sys.argv[2] if len(sys.argv) > 2 else "prrs"; NP = int(sys.argv[3]) if len(sys.argv) > 3 else 58
R = {}
for l in open(D / res):
    r = json.loads(l)
    if not r["tag"].startswith(pre + "_"): continue
    arm = r["tag"][len(pre) + 1:]
    x = r["result"]; t = x.get("time") or r["tl"]
    if x.get("status") != "optimal": t = r["tl"]
    lg = D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz"
    txt = gzip.open(lg, "rt", errors="replace").read() if lg.exists() else ""
    m = re.search(r"root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", txt)
    w = re.search(r"root LP work: ([\d.]+) tick-s \((\d+) iters", txt)
    nd = re.findall(r"node diag: nodes (\d+) node LPs (\d+) mean rows ([\d.]+) iters (\d+) \(([\d.]+)/LP\) LP secs ([\d.]+)", txt)
    disc = len(re.findall(r"presolve again after probing: .*the result is not used", txt))
    rnd = len(re.findall(r"presolve again after probing \(round", txt))
    R.setdefault(r["problem"], {}).setdefault(arm, {})[r["seed"]] = dict(
        t=t, st=x.get("status"), nodes=x.get("nodes"),
        rows=int(m.group(1)) if m else None, nnz=int(m.group(3)) if m else None,
        rtick=(float(w.group(1)) / max(1, int(w.group(2)))) if w else None,
        nlp_sit=(float(nd[-1][5]) / max(1, int(nd[-1][3]))) if nd else None, nrows=float(nd[-1][2]) if nd else None,
        used=rnd - disc, disc=disc)
gm = lambda v: math.exp(sum(math.log(a + 10) for a in v) / len(v))
print("| 問題 | def の秒 | sm の秒 | sm/def | 根の LP の行 def → sm | 非零 def → sm | 根の LP の 1 反復 (tick-s) def → sm | 木の LP の 1 反復 (ms) def → sm | 木の LP の平均の行 def → sm | 採った回 / 捨てた回 def; sm |")
print("|---|---|---|---|---|---|---|---|---|---|")
lr = []
f = lambda v, k: "—" if v is None else (f"{v:.{k}f}" if k else str(v))
for p, a in R.items():
    if "def" not in a or "sm" not in a: continue
    ss = sorted(set(a["def"]) & set(a["sm"]))
    if not ss: continue
    rr = gm([a["sm"][s]["t"] for s in ss]) / gm([a["def"][s]["t"] for s in ss]); lr.append(math.log(rr))
    d1, s1 = a["def"][ss[0]], a["sm"][ss[0]]
    print(f"| {p} | {' · '.join(f(a['def'][s]['t'],1) for s in ss)} | {' · '.join(f(a['sm'][s]['t'],1) for s in ss)} | {rr:.3f} | {f(d1['rows'],0)} → {f(s1['rows'],0)} | {f(d1['nnz'],0)} → {f(s1['nnz'],0)} | "
          f"{f(d1['rtick'] and d1['rtick']*1e3,3)} → {f(s1['rtick'] and s1['rtick']*1e3,3)} (×1e-3) | "
          f"{' · '.join(f(a['def'][s]['nlp_sit'] and a['def'][s]['nlp_sit']*1e3,3) for s in ss)} → {' · '.join(f(a['sm'][s]['nlp_sit'] and a['sm'][s]['nlp_sit']*1e3,3) for s in ss)} | "
          f"{f(d1['nrows'],1)} → {f(s1['nrows'],1)} | {d1['used']}/{d1['disc']}; {s1['used']}/{s1['disc']} |")
def boot(v, n):
    random.seed(1); bs = []
    for _ in range(10000):
        smp = [random.choice(v) for _ in range(n)]
        bs.append(math.exp(sum(smp) / n))
    bs.sort(); return bs[250], bs[9749]
k = len(lr)
lo, hi = boot(lr, k)
print(f"\n動いた {k} 問の比 sm/def: {math.exp(sum(lr)/k):.3f} [{lo:.3f}, {hi:.3f}]")
v58 = lr + [0.0] * (NP - k)
lo, hi = boot(v58, NP)
print(f"{NP} 問に直した比 (残り {NP - k} 問を 1): {math.exp(sum(v58)/NP):.3f} [{lo:.3f}, {hi:.3f}]")
