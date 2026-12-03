"""分担表を作る (analysis/rel240_20261202/plan.py を 4 設定・問題ごとの組に直したもの): python analysis/rel240b_20261203/plan.py [分担の数 (既定 22)] → shards.json。
- 240 問 × {1, 4 スレッド} × {v021, def, sms, rseq} × 種 1、上限 600 秒 = 1920 回。
- 同じ問題の 8 回 (4 設定 × 1T・4T) は同じ分担で続けて回す (組。同じ (問題, 種) の構成を同じ機械で測るため)。組の中の設定の順は組の通し番号で回す。
- 見積り: analysis/rel240_20261202 の同じ (問題, 設定, スレッド) の実時間 (wall)。v021 は v021 の行、def・sms・rseq は def の行。行がなければ 630 秒。
- 組を見積りの大きい順に、そのとき (積んだ見積り / 機械の速さ) がいちばん小さい分担へ入れる (LPT)。機械の速さは分担 0 (GGo5、
  ほかの機械より 20〜25% 遅い) だけ 0.8、ほかは 1。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
K = int(sys.argv[1]) if len(sys.argv) > 1 else 22
SPEED = [0.8] + [1.0] * (K - 1)
TL, SEED = 600, 1
PR = json.loads((D / "problems.json").read_text())["all"]
CF = ["v021", "def", "sms", "rseq"]
W = {}
for f in glob.glob(str(D.parent / "rel240_20261202" / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("wall") and r["cfg"].split("_")[0] in ("v021", "def"):
                W[(r["problem"], r["cfg"])] = r["wall"]
def est(p, c, th): return W.get((p, f"{'v021' if c == 'v021' else 'def'}_t{th}"), TL + 30.0)
units = []
for i, p in enumerate(PR):
    cf = CF[i % 4:] + CF[:i % 4]
    runs = [[p, f"{c}_t{th}", SEED, TL] for th in (1, 4) for c in cf]
    units.append((sum(est(p, c, th) for th in (1, 4) for c in cf), runs))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: (load[j] + w) / SPEED[j])
    sh[k] += runs; load[k] += w
known = sum(1 for p in PR for th in (1, 4) if (p, f"def_t{th}") in W)
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in load], "speed": SPEED, "known_units": known}, open(D / "shards.json", "w"))
print(f"{K} 分担、{sum(len(s) for s in sh)} 回、見積りのある (問題, スレッド) {known} / {2 * len(PR)}")
print("分担ごとの見積り (時間、速さ 1 の機械で):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
