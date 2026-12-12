"""分担表を作る: python analysis/rel240d_20261209/plan.py [分担の数 (既定 12)] [--no-nolcg] → shards.json。
- 240 問 (problems.json = rel240c と同じ) × 種 1 × 上限 600 秒。腕は cfg.py:
  1T: def・nolcg・v021・highs・scip、4T: def・nolcg・v021・highs (SCIP は逐次なので 1T だけ)。1 問 9 回、計 2160 回。
  `--no-nolcg` なら nolcg を外す (1 問 7 回、計 1680 回)。
- 同じ問題の回 (全腕 × 1T・4T) は同じ分担で続けて回す (組。同じ (問題, スレッド) の全腕を同じ機械で測るため)。
  組の中は 1T の腕を先に、4T の腕を後に並べ、腕の順は組の通し番号で回す。
- 見積り (問題・腕・スレッドごとの実時間 wall。行がなければ 630 秒):
  - def・nolcg: analysis/rel240c_20261204 の def_t1・def_t4。v021: 同じく v021_t1・v021_t4。
  - highs_t4: analysis/vshighs_20261117 の highs (種 1、600 秒)。なければ analysis/losses_20261123 の highs_t4。
  - highs_t1: analysis/losses_20261123 の highs_t1 (48 問)。なければ highs_t4 の見積り (1.15.1 は既定の parallel=choose で木の探索が 1 本なので、
    1T と 4T の実時間は近いとみる)。
  - scip_t1: analysis/vsscip_20261117 の scip (種 1、600 秒)。なければ analysis/losses_20261123 の scip。
- 組を見積りの大きい順に、そのとき (積んだ見積り / 機械の速さ) がいちばん小さい分担へ入れる (LPT)。機械の速さは全部 1。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
args = [x for x in sys.argv[1:] if not x.startswith("--")]
K = int(args[0]) if args else 12
NOLCG = "--no-nolcg" not in sys.argv
TL, SEED = 600, 1
PR = json.loads((D / "problems.json").read_text())["all"]
W = {}


def load(pat, conv):
    for f in glob.glob(str(A / pat)):
        for l in open(f, encoding="utf-8"):
            if not l.strip(): continue
            try: r = json.loads(l)
            except ValueError: continue
            if r.get("seed") != SEED or r.get("tl", TL) != TL or not r.get("wall"): continue
            c = conv(r.get("cfg"))
            if c and (r["problem"], c) not in W:
                W[(r["problem"], c)] = r["wall"]


load("rel240c_20261204/res_s*.jsonl", lambda c: c if c in ("def_t1", "def_t4", "v021_t1", "v021_t4") else None)
load("vshighs_20261117/res_*.jsonl", lambda c: "highs_t4" if c == "highs" else None)
load("vsscip_20261117/res_*.jsonl", lambda c: "scip_t1" if c == "scip" else None)
load("losses_20261123/*.jsonl", lambda c: {"highs_t1": "highs_t1", "highs_t4": "highs_t4", "scip": "scip_t1"}.get(c))


def est(p, cfg):
    kind, th = cfg.rsplit("_", 1)
    if kind == "nolcg": cfg = f"def_{th}"
    if cfg == "highs_t1" and (p, cfg) not in W: cfg = "highs_t4"
    return W.get((p, cfg), TL + 30.0)


ARMS1 = ["def", "v021", "highs", "scip"] + (["nolcg"] if NOLCG else [])
ARMS4 = ["def", "v021", "highs"] + (["nolcg"] if NOLCG else [])
units = []
for i, p in enumerate(PR):
    a1 = ARMS1[i % len(ARMS1):] + ARMS1[:i % len(ARMS1)]
    a4 = ARMS4[i % len(ARMS4):] + ARMS4[:i % len(ARMS4)]
    runs = [[p, f"{c}_t1", SEED, TL] for c in a1] + [[p, f"{c}_t4", SEED, TL] for c in a4]
    units.append((sum(est(p, r[1]) for r in runs), runs))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; ld = [0.0] * K
for w, runs in units:
    j = min(range(K), key=lambda j: ld[j] + w)
    sh[j] += runs; ld[j] += w
arms = sorted({r[1] for u in units for r in u[1]})
known = {a: sum(1 for p in PR if (p, a if not a.startswith("nolcg") else "def_" + a.split("_")[1]) in W) for a in arms}
by_arm = {a: round(sum(est(p, a) for p in PR) / 3600, 1) for a in arms}
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in ld], "known": known, "arm_hours": by_arm}, open(D / "shards.json", "w"))
print(f"{K} 分担、{sum(len(s) for s in sh)} 回、計 {sum(ld) / 3600:.1f} 時間 (速さ 1 の機械で)")
print("分担ごとの見積り (時間):", [round(x / 3600, 2) for x in ld])
print("腕ごとの見積り (時間):", by_arm)
print("見積りのある問題の数:", known)
