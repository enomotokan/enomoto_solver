"""coll2017 の分担表を作る (analysis/rel240e_20261218/plan.py の写し): python analysis/coll2017_20261219/plan.py 台の数
  [--arms1=def,v021,highs] [--arms4=def,v021,highs] [--seeds=1] [--tl=600] [--out=shards.json] [--problems=all]
- 問題は problems.json の "all" (372 問)。--problems=extra_hard_opt で外した hard の 62 問にもできる。
- 組 (unit) は (問題, 種)。同じ (問題, 種) の全部の腕 (1T・4T、def・v021・highs) を同じ分担 = 同じ台で続けて回す (台の違いが比べに入らないように)。
- 組の中は 1T の腕を先に、4T の腕を後に並べ、腕の順は組の通し番号で回す (rel240d と同じ。どの腕もいつも先にならない)。
- 見積り: この 372 問は rel240d (benchmark 240 問) にないので、rel240d の種 1・600 秒の実時間を、MIPLIB の状態 (easy・hard・open) ごとに
  腕ごとに平均した値を使う (README 2 節)。状態の行がなければ 上限 + 30 秒。
- 組を見積りの大きい順に、積んだ見積りのいちばん小さい分担へ入れる (LPT)。見積りが同じ組は、非零の数の大きい順 (大きいものを先に散らす)。
- 出力: {"shards": [[[問題, 腕, 種, 上限], ...], ...], "est_hours": [...], "arms": {...}}。分担 K は台 K で run.py K として回す。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
opt = {x.split("=", 1)[0][2:]: x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--") and "=" in x}
args = [x for x in sys.argv[1:] if not x.startswith("--")]
K = int(args[0]) if args else 8
ARMS1 = [a for a in opt.get("arms1", "def,v021,highs").split(",") if a]
ARMS4 = [a for a in opt.get("arms4", "def,v021,highs").split(",") if a]
SEEDS = [int(s) for s in opt.get("seeds", "1").split(",")]
TL = int(opt.get("tl", "600"))
OUT = D / opt.get("out", "shards.json")
PR = json.loads((D / "problems.json").read_text())[opt.get("problems", "all")]
META = json.loads((D / "meta.json").read_text())
B = json.loads((A / "rel240d_20261209/problems.json").read_text())["all"]
S = {}
for f in glob.glob(str(A / "rel240d_20261209/res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if not l.strip(): continue
        try: r = json.loads(l)
        except ValueError: continue
        if r.get("tl", TL) != TL or not r.get("wall") or r.get("seed") != 1 or r["problem"] not in META: continue
        S.setdefault((META[r["problem"]]["status"], r["cfg"]), {})[r["problem"]] = r["wall"]
EST = {k: sum(v.values()) / len(v) for k, v in S.items()}


def est(p, cfg):
    return EST.get((META[p]["status"], cfg), TL + 30.0)


units = []
n = 0
for p in PR:
    for seed in SEEDS:
        a1 = ARMS1[n % len(ARMS1):] + ARMS1[:n % len(ARMS1)] if ARMS1 else []
        a4 = ARMS4[n % len(ARMS4):] + ARMS4[:n % len(ARMS4)] if ARMS4 else []
        n += 1
        runs = [[p, f"{c}_t1", seed, TL] for c in a1] + [[p, f"{c}_t4", seed, TL] for c in a4]
        units.append((sum(est(p, r[1]) for r in runs), META[p]["nnz"] or 0, runs))
units.sort(key=lambda u: (-u[0], -u[1]))
sh = [[] for _ in range(K)]
ld = [0.0] * K
for w, _, runs in units:
    i = min(range(K), key=lambda j: ld[j])
    sh[i].extend(runs)
    ld[i] += w
OUT.write_text(json.dumps({"shards": sh, "est_hours": [round(x / 3600, 2) for x in ld],
                           "arms": {"t1": ARMS1, "t4": ARMS4, "seeds": SEEDS, "tl": TL},
                           "est_per_arm_s": {f"{k[0]}/{k[1]}": round(v, 1) for k, v in sorted(EST.items()) if k[1].split("_")[0] in ("def", "v021", "highs")}},
                          ensure_ascii=False) + "\n")
print(f"{OUT.name}: {K} 分担、{sum(len(s) for s in sh)} 回、見積り (時間) {[round(x / 3600, 1) for x in ld]}、計 {sum(ld) / 3600:.1f}")
print({f"{k[0]}/{k[1]}": round(v) for k, v in sorted(EST.items()) if k[1].split("_")[0] in ("def", "v021", "highs")})
