"""FMELIM 段 2 の分担表 (HEAD5 の依頼・利用者の承認): python analysis/fmelim_20261211/plan.py <build> <分担の数>
- 問題: 段 1 で FM が列を消した 23 問 (scan_fm.jsonl、上限 600 秒、集合 fm23) と見張りの P58 (scipslow の shards_P.json、上限 60 秒、集合 p58)。
  両方に入る問題は 600 秒の fm23 だけで回す。
- 腕: def と fm (ENOMOTO_MIP_FMELIM=1、再スタートの前処理では回さない形)。{1T, 4T} × 種 1〜3。
- 同じ (問題, スレッド, 種) の 2 腕は同じ分担で続けて回す (腕の順は組の通し番号でずらす)。
- 見積り: 600 秒の問題は analysis/combo3_20261126/s2 の既定 (def_t1・def_t4) の実時間 (なければ 630 秒)、60 秒の問題は 65 秒。
  見積りの大きい組から、積んだ見積りの小さい分担へ (LPT)。
回し方 (OPENBLAS_NUM_THREADS=1 を付ける): OPENBLAS_NUM_THREADS=1 python analysis/bigm_20261209/run.py K analysis/fmelim_20261211/shards_fm.json analysis/fmelim_20261211/res_sK.jsonl"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
b, K = sys.argv[1], int(sys.argv[2])
FM = sorted(r["problem"] for r in map(json.loads, open(D / "scan_fm.jsonl")) if any(x[0] > 0 for x in r.get("fm", [])))
P58 = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s} - set(FM))
W = {}
for f in glob.glob(str(WT / "analysis/combo3_20261126/s2/res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            th = {"def_t1": 1, "def_t4": 4}.get(r["cfg"])
            if th and r.get("wall"):
                W[(r["problem"], th)] = r["wall"]
CF = ["def", "fm"]
units = []
i = 0
for p, tl, st in [(p, 600, "fm23") for p in FM] + [(p, 60, "p58") for p in P58]:
    for th in (1, 4):
        for s in (1, 2, 3):
            w = min(W.get((p, th), tl + 30.0), tl + 30.0) if tl == 600 else 65.0
            cf = CF[i % 2:] + CF[:i % 2]
            i += 1
            units.append((2 * w, [[p, f"{c}_t{th}", s, tl, st] for c in cf]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]
load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: load[j])
    sh[k] += runs
    load[k] += w
cfgs = {"def_t1": {}, "fm_t1": {"ENOMOTO_MIP_FMELIM": "1"}, "def_t4": {}, "fm_t4": {"ENOMOTO_MIP_FMELIM": "1"}}
(D / "shards_fm.json").write_text(json.dumps({"build": b, "cfgs": cfgs, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(len(FM), "+", len(P58), "問,", sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
