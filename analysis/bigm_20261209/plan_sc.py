"""試作 STRUCTCUT の段 0 (粗い比べ、README の 13 節) の分担表: python analysis/bigm_20261209/plan_sc.py <build> <分担の数>
- 問題: 必ず入れる 5 問 (lectsched-5-obj・neos-3046615-murg・supportcase33・timtab1・neos-5107597-kakapo。HEAD5 の指示)
- 腕: def・ce (BIGMCYC=ce)・k (STRUCTCUT=k)・kq (STRUCTCUT=kq)・cek (BIGMCYC=ce + STRUCTCUT=k)、1T × 種 1〜3、上限 600 秒
- 同じ (問題, 種) の 5 腕は同じ分担で続けて回す (腕の順は組の通し番号でずらす)。見積りは §12 の def・ce の実時間 (なければ 630 秒)、LPT
回し方: python analysis/bigm_20261209/run.py K analysis/bigm_20261209/shards_sc0.json analysis/bigm_20261209/res_sc0_sK.jsonl"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
b, K = sys.argv[1], int(sys.argv[2])
TL = 600
PR = ["lectsched-5-obj", "neos-3046615-murg", "supportcase33", "timtab1", "neos-5107597-kakapo"]
W = {}
for f in glob.glob(str(D / "res_240_*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"].endswith("_t1") and r.get("wall"):
            W.setdefault((r["problem"], r["seed"]), []).append(r["wall"])
CF = ["def", "ce", "k", "kq", "cek"]
units = []
for i, (p, s) in enumerate((p, s) for p in PR for s in (1, 2, 3)):
    w = W.get((p, s), [TL + 30.0])
    cf = CF[i % 5:] + CF[:i % 5]
    units.append((5 * sum(w) / len(w), [[p, f"{c}_t1", s, TL, "m240"] for c in cf]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: load[j])
    sh[k] += runs; load[k] += w
cfgs = {"def_t1": {}, "ce_t1": {"ENOMOTO_MIP_BIGMCYC": "ce"}, "k_t1": {"ENOMOTO_MIP_STRUCTCUT": "k"}, "kq_t1": {"ENOMOTO_MIP_STRUCTCUT": "kq"},
        "cek_t1": {"ENOMOTO_MIP_BIGMCYC": "ce", "ENOMOTO_MIP_STRUCTCUT": "k"}}
(D / "shards_sc0.json").write_text(json.dumps({"build": b, "cfgs": cfgs, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load])
