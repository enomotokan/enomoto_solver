"""FMELIM 段 3 の分担表 (HEAD5 経由の利用者の判断): python analysis/fmelim_20261211/plan3.py <build> <分担の数>
- 問題と腕は段 2 (plan.py) と同じ: 23 問 (fm23、600 秒) と P58 のうち 23 問に入らない 54 問 (p58、60 秒)、{def, fm} × {1T, 4T} × 種 1〜3。
  fm の腕は `ENOMOTO_MIP_FMELIM=1` (段 3 の形: 行・非零を増やす列は消さない、消した解きではかけ直しを PRR_PRECHECK で止める)。
- 種を増やす組 (種 4〜6 を足す): 段 2 で悪くなった 4 問 (physiciansched6-2 1T、unitcal_7・supportcase40・irish-electricity 4T) と、
  neos-873061・satellites2-40・satellites2-60-fs (1T・4T)。
- 同じ (問題, スレッド, 種) の 2 腕は同じ分担で続けて回す (腕の順は組の通し番号でずらす)。
- 見積り: 段 2 の結果 (res_s*.jsonl) のその組の 2 腕の秒の和 + 1 回 15 秒 (種 4〜6 は種 1〜3 の平均)。見積りの大きい組から、積んだ見積りの小さい分担へ (LPT)。
回し方 (OPENBLAS_NUM_THREADS=1 を付ける): OPENBLAS_NUM_THREADS=1 python analysis/bigm_20261209/run.py K analysis/fmelim_20261211/shards_fm3.json analysis/fmelim_20261211/res3_sK.jsonl"""
import glob, json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
b, K = sys.argv[1], int(sys.argv[2])
T = {}
ST = {}
for f in glob.glob(str(D / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            arm, th = r["cfg"].split("_t")
            T[(r["problem"], int(th), r["seed"], arm)] = min(r["result"]["time"], r["tl"]) + 15.0
            ST[r["problem"]] = (r["tl"], r["set"])
MORE = [("physiciansched6-2", 1), ("unitcal_7", 4), ("supportcase40", 4), ("irish-electricity", 4)]
MORE += [(p, th) for p in ("neos-873061", "satellites2-40", "satellites2-60-fs") for th in (1, 4)]
CF = ["def", "fm"]
units = []
i = 0
for p in sorted(ST, key=lambda p: (ST[p][1], p)):
    tl, st = ST[p]
    for th in (1, 4):
        seeds = [1, 2, 3] + ([4, 5, 6] if (p, th) in MORE else [])
        avg = sum(T[(p, th, s, a)] for s in (1, 2, 3) for a in CF) / 3
        for s in seeds:
            w = sum(T[(p, th, s, a)] for a in CF) if s <= 3 else avg
            cf = CF[i % 2:] + CF[:i % 2]
            i += 1
            units.append((w, [[p, f"{c}_t{th}", s, tl, st] for c in cf]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]
load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: load[j])
    sh[k] += runs
    load[k] += w
cfgs = {"def_t1": {}, "fm_t1": {"ENOMOTO_MIP_FMELIM": "1"}, "def_t4": {}, "fm_t4": {"ENOMOTO_MIP_FMELIM": "1"}}
(D / "shards_fm3.json").write_text(json.dumps({"build": b, "cfgs": cfgs, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(len(ST), "問,", sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
