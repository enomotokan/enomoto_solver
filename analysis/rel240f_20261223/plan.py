"""rel240f の本番 (analysis/rel240f_20261223、rel240f_prep_20261214/plan.py の写し) の分担表を作る (analysis/rel240d_20261209/plan.py の考え方の写し): python analysis/rel240f_20261223/plan.py 台の数
  [--arms1=def,prev,highs] [--arms4=def,prev,highs] [--seeds=1] [--tl=600] [--out=shards.json]
- 問題は problems.json (rel240d と同じ 240 問)。
- 組 (unit) は (問題, 種)。同じ (問題, 種) の全部の腕 (1T・4T、今の版 def・前の版 prev・HiGHS など) を同じ分担 = 同じ台で続けて回す。
  台の違い (CPU・クロック) が腕の比べに入らないようにするため。新しい既定と前の版を並べるときは、def と prev を同じ組に入れる。
- 組の中は 1T の腕を先に、4T の腕を後に並べ、腕の順は組の通し番号で回す (rel240d と同じ。どの腕もいつも先・いつも後にならない)。
- 見積り (問題・腕・スレッドごとの実時間 wall。行がなければ 上限 + 30 秒):
  - def・prev: analysis/rel240d_20261209 の def_t1・def_t4 (同じ種・同じ上限の行)。
  - highs: rel240d の highs_t1・highs_t4。scip: rel240d の scip_t1。
- 組を見積りの大きい順に、積んだ見積りのいちばん小さい分担へ入れる (LPT)。台の速さは全部 1 とみる。
- 出力: {"shards": [[[問題, 腕, 種, 上限], ...], ...], "est_hours": [...], "arms": {...}}。分担 K は台 K で run.py K として回す。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
opt = {x.split("=", 1)[0][2:]: x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--") and "=" in x}
args = [x for x in sys.argv[1:] if not x.startswith("--")]
K = int(args[0]) if args else 12
ARMS1 = opt.get("arms1", "def,prev,highs").split(",")
ARMS4 = opt.get("arms4", "def,prev,highs").split(",")
ARMS1 = [a for a in ARMS1 if a]
ARMS4 = [a for a in ARMS4 if a and a != "scip"]  # SCIP は逐次なので 1T だけ
SEEDS = [int(s) for s in opt.get("seeds", "1").split(",")]
TL = int(opt.get("tl", "600"))
OUT = D / opt.get("out", "shards.json")
PR = json.loads((D / "problems.json").read_text())["all"]
W = {}
# 見積りは rel240e (2026-12-18 の既定) の def_t1・def_t4 を先に、なければ rel240d
for f in sorted(glob.glob(str(A / "rel240e_20261218/res_s*.jsonl"))) + sorted(glob.glob(str(A / "rel240d_20261209/res_s*.jsonl"))):
    for l in open(f, encoding="utf-8"):
        if not l.strip(): continue
        try: r = json.loads(l)
        except ValueError: continue
        if r.get("tl", TL) != TL or not r.get("wall"): continue
        W.setdefault((r["problem"], r.get("cfg"), r.get("seed")), r["wall"])


def est(p, cfg, seed):
    kind, th = cfg.rsplit("_", 1)
    if kind == "prev": kind = "def"
    for s in (seed, 1):
        v = W.get((p, f"{kind}_{th}", s))
        if v: return v
    return TL + 30.0


units = []
n = 0
for p in PR:
    for seed in SEEDS:
        a1 = ARMS1[n % len(ARMS1):] + ARMS1[:n % len(ARMS1)] if ARMS1 else []
        a4 = ARMS4[n % len(ARMS4):] + ARMS4[:n % len(ARMS4)] if ARMS4 else []
        n += 1
        runs = [[p, f"{c}_t1", seed, TL] for c in a1] + [[p, f"{c}_t4", seed, TL] for c in a4]
        units.append((sum(est(p, r[1], seed) for r in runs), runs))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]
ld = [0.0] * K
for w, runs in units:
    i = min(range(K), key=lambda j: ld[j])
    sh[i].extend(runs)
    ld[i] += w
OUT.write_text(json.dumps({"shards": sh, "est_hours": [round(x / 3600, 2) for x in ld],
                           "arms": {"t1": ARMS1, "t4": ARMS4, "seeds": SEEDS, "tl": TL}}, ensure_ascii=False) + "\n")
print(f"{OUT.name}: {K} 分担、{sum(len(s) for s in sh)} 回、見積り (時間) {[round(x / 3600, 1) for x in ld]}")
