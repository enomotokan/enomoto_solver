"""分担表を作る: python analysis/pset2_20261205/plan.py [--arms def,X] [--threads 1,4] [--seeds-g 1] [--seeds-guard 1,2,3] [--shards 4] [--sets g,guard]
                                                   [--slow K:倍率,...] [--build コミット] [--probs a,b] [--tl-g 300] [--tl-guard 60] [--out shards.json]
- 問題: G 集合 (gset.json、上限 300 秒) と見張りの集合 (guard.json、上限 60 秒)。--sets で片方だけにもできる。--probs で問題を絞る (試し回し用)。
- 腕: --arms の名前は cfg.ARMS の名前か、`名前:ENOMOTO_X=値+ENOMOTO_Y=値` (その場で定義)。設定の名前は `腕_t1`・`腕_t4` (_t1 は 1 スレッド)。
- 種: G は既定で 1 だけ (--seeds-g 1,2 で足す)、見張りは軽いので既定で 1・2・3 (--seeds-guard)。
- 同じ (問題, 種) の全部の回 (腕 × スレッド) は同じ分担で続けて解く (組。同じ機械で比べるため)。組の中の順は組の通し番号で回して入れ替える。
- 見積り (1 回、秒): G は analysis/rel240_20261202 の def の同じ (問題, スレッド) の実時間 (上限で切って + 10)、見張りは guard.json の平均の実時間 (noise.py が P の計測から出した値)。
  試作の腕も同じとみる。行がなければ上限 + 10。
- 組を見積りの大きい順に、そのとき積んだ見積り × 倍率がいちばん小さい分担へ入れる (LPT)。--slow "K:倍率" の分担は遅い台 (例 "0:1.25")。
- 分担表 (shards.json) に、BUILD (既定は今の HEAD)、各設定の環境変数、各回の [問題, 設定, 種, 上限, 集合] を書く。run.py はこれだけを読む。"""
import argparse, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(D))
import cfg  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--arms", default="def")
ap.add_argument("--threads", default="1,4")
ap.add_argument("--seeds-g", default="1")
ap.add_argument("--seeds-guard", default="1,2,3")
ap.add_argument("--shards", type=int, default=4)
ap.add_argument("--sets", default="g,guard")
ap.add_argument("--slow", default="")
ap.add_argument("--build", default="")
ap.add_argument("--probs", default="")
ap.add_argument("--tl-g", type=float, default=300)
ap.add_argument("--tl-guard", type=float, default=60)
ap.add_argument("--out", default=str(D / "shards.json"))
a = ap.parse_args()

CFGS = {}
for arm in a.arms.split(","):
    if ":" in arm:
        name, spec = arm.split(":", 1)
        env = dict(kv.split("=", 1) for kv in spec.split("+") if kv)
    else:
        name, env = arm, cfg.ARMS[arm]
    for th in a.threads.split(","):
        CFGS[f"{name}_t{th}"] = env
CF = list(CFGS)
SEEDS = {"g": [int(s) for s in a.seeds_g.split(",")], "guard": [int(s) for s in a.seeds_guard.split(",")]}
SETS = a.sets.split(",")
ONLY = set(a.probs.split(",")) if a.probs else None
G = [e["problem"] for e in json.loads((D / "gset.json").read_text())["problems"]]
GU = json.loads((D / "guard.json").read_text())["problems"]
probs = [(p, "g", a.tl_g) for p in G if "g" in SETS] + [(e["problem"], "guard", a.tl_guard) for e in GU if "guard" in SETS]
if ONLY: probs = [x for x in probs if x[0] in ONLY]

W = {}
for f in sorted((WT / "analysis" / "rel240_20261202").glob("res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r["cfg"] in ("def_t1", "def_t4") and r.get("wall"):
                W[("g", r["problem"], r["cfg"][-2:])] = r["wall"]
for e in GU:
    for th in ("t1", "t4"):
        if e[th].get("mean_wall"): W[("guard", e["problem"], th)] = e[th]["mean_wall"]
def est(p, c, st, tl):
    w = W.get((st, p, c[-2:]))
    return min(w, tl + 10) if w else tl + 10

groups = []
for i, (p, st, tl) in enumerate(probs):
    for s in SEEDS[st]:
        k = (i + s) % len(CF)
        groups.append([[p, c, s, tl, st] for c in CF[k:] + CF[:k]])
groups.sort(key=lambda ts: -sum(est(t[0], t[1], t[4], t[3]) for t in ts))
SLOW = {int(x): float(y) for x, y in (z.split(":") for z in a.slow.split(",") if z)}
sp = [SLOW.get(j, 1.0) for j in range(a.shards)]
load = [0.0] * a.shards; shards = [[] for _ in range(a.shards)]
for ts in groups:
    e = sum(est(t[0], t[1], t[4], t[3]) for t in ts)
    j = min(range(a.shards), key=lambda j: (load[j] + e) * sp[j]); shards[j] += ts; load[j] += e
build = a.build or subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
hours = [round(x * f / 3600, 2) for x, f in zip(load, sp)]
Path(a.out).write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shards, "est_hours": hours}, ensure_ascii=False, indent=0))
print(f"{len(probs)} 問 (G {sum(1 for x in probs if x[1] == 'g')}・見張り {sum(1 for x in probs if x[1] == 'guard')}) × 種 (G {SEEDS['g']}・見張り {SEEDS['guard']}) × 設定 {CF} = "
      f"{sum(len(s) for s in shards)} 回、{a.shards} 分担、見積り (時間) 各 {min(hours)}〜{max(hours)}、計 {sum(load) / 3600:.1f}、BUILD {build[:9]} → {a.out}")
