"""分担表を作る: python analysis/stuck240_20261207/plan.py [分担の数 (既定 3)] → shards.json。
- screen.py の候補 (picked.json、53 問) × {def, highs} × {1, 4 スレッド} × 種 1、上限 600 秒 (親の依頼で 240 問全部から絞った)。
  同じ (問題, 種) の 4 回は同じ分担で続けて回す (同じ機械)。
- 見積り: def は analysis/rel240c_20261204 の def の wall。HiGHS は vshighs の 4 スレッドの wall (1 スレッドも同じとみる。HiGHS 1.15.1 の
  既定 parallel=choose では木は 1 本)、losses_20261123 の highs_t1 があればそれ。なければ 630 秒。
- 組 (問題ごとの 4 回) を見積りの大きい順に、そのとき積んだ見積り / 機械の速さがいちばん小さい分担へ入れる (LPT)。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
K = int(sys.argv[1]) if len(sys.argv) > 1 else 3
SPEED = [1.0] * K
TL, SEED = 600, 1
PR = list(json.loads((D / "picked.json").read_text())) if (D / "picked.json").exists() else json.loads((D / "problems.json").read_text())["all"]
W = {}
def load(pat, f):
    for g in glob.glob(str(A / pat)):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                c = f(r)
                if c and r.get("wall") and r.get("seed", 1) == 1: W[(r["problem"], c)] = r["wall"]
load("rel240c_20261204/res_s*.jsonl", lambda r: r["cfg"] if r["cfg"].startswith("def_") else None)
load("vshighs_20261117/res_*.jsonl", lambda r: "highs_t4" if r["cfg"] == "highs" and r.get("tl") == 600 else None)
load("losses_20261123/res_s*.jsonl", lambda r: r["cfg"] if r["cfg"] in ("highs_t1",) else None)
def est(p, c):
    if c == "highs_t1": return W.get((p, "highs_t1"), W.get((p, "highs_t4"), TL + 30.0))
    return W.get((p, c), TL + 30.0)
units = []
for i, p in enumerate(PR):
    CF = ["def", "highs"]
    cf = CF[i % 2:] + CF[:i % 2]
    runs = [[p, f"{c}_t{th}", SEED, TL] for th in (1, 4) for c in cf]
    units.append((sum(est(p, c) for p, c, _, _ in runs), runs))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load_ = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: (load_[j] + w) / SPEED[j])
    sh[k] += runs; load_[k] += w
known = sum(1 for p in PR for c in ("def_t1", "def_t4", "highs_t4") if (p, c) in W)
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in load_], "speed": SPEED}, open(D / "shards.json", "w"))
print(f"{K} 分担、{sum(len(s) for s in sh)} 回、見積りのある (問題, def_t1・def_t4・highs_t4) {known} / {3 * len(PR)}")
print("分担ごとの見積り (時間):", [round(x / 3600, 2) for x in load_], "計", round(sum(load_) / 3600, 1))
print("回の数:", [len(s) for s in sh])
