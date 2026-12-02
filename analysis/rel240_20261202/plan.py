"""分担表を作る (analysis/combo3_20261126/s2/plan.py の写しを 3 設定の組に直したもの): python plan.py [分担の数 (既定 16)] → shards.json。
- 240 問 × {1, 4 スレッド} × {v021, def, cand} × 種 1、上限 600 秒 = 1440 回。
- 同じ (問題, スレッド) の 3 設定は同じ分担で続けて回す (組)。組の中の順は組の通し番号で回す (i % 3 だけずらす)。
- 見積り: analysis/combo3_20261126/s2 の既定 (def_t1・def_t4、上限 600 秒) の 1 回の実時間 (wall) を 3 設定すべてに使う。行がなければ 630 秒。
- 組を見積りの大きい順に、そのとき (積んだ見積り / 機械の速さ) がいちばん小さい分担へ入れる (LPT)。機械の速さは分担 0 (GGo5、
  ほかの機械より 20〜25% 遅い) だけ 0.8、ほかは 1。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
K = int(sys.argv[1]) if len(sys.argv) > 1 else 16
SPEED = [0.8] + [1.0] * (K - 1)
TL, SEED = 600, 1
PR = json.loads((D / "problems.json").read_text())["all"]
CF = ["v021", "def", "cand"]
W = {}
for f in glob.glob(str(D.parent / "combo3_20261126" / "s2" / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            th = {"def_t1": 1, "def_t4": 4}.get(r["cfg"])
            if th and r.get("wall"):
                W[(r["problem"], th)] = r["wall"]
units = []
for i, (p, th) in enumerate((p, th) for p in PR for th in (1, 4)):
    w = W.get((p, th), TL + 30.0)
    cf = CF[i % 3:] + CF[:i % 3]
    units.append((3 * w, [[p, f"{c}_t{th}", SEED, TL] for c in cf]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: (load[j] + w) / SPEED[j])
    sh[k] += runs; load[k] += w
known = sum(1 for p in PR for th in (1, 4) if (p, th) in W)
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in load], "speed": SPEED, "known_units": known}, open(D / "shards.json", "w"))
print(f"{K} 分担、{sum(len(s) for s in sh)} 回、見積りのある (問題, スレッド) {known} / {2 * len(PR)}")
print("分担ごとの見積り (時間、速さ 1 の機械で):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
