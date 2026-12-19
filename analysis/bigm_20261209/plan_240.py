"""BIGMCYC=ce の MIPLIB 240 の段 (README の 11 節、HEAD5 の依頼・利用者の承認) の分担表: python analysis/bigm_20261209/plan_240.py <build> <分担の数> [種の数 (既定 3)]
- 問題: MIPLIB 240 のうち大 M の行のある 101 問 (scan.jsonl_0 の rows > 0、§1)
- 腕: def と ce (ENOMOTO_MIP_BIGMCYC=ce)、上限 600 秒 (rel240 と同じ)
  - 順序の型 (prec) の行のある 26 問 (節が作れるのはこの型の行だけ): {1T, 4T} × 種 1〜S
  - 残りの 75 問: 1T × 種 1 だけ (節が 0 本なら ce は def と同じ道筋。診断 `MIP: BIGMCYC e: ... clauses N` で 0 本を確かめ、答えの食い違い・crash も見る)
- 同じ (問題, スレッド, 種) の 2 腕は同じ分担で続けて回す (組。腕の順は組の通し番号でずらす)
- 見積り: analysis/combo3_20261126/s2 の既定 (def_t1・def_t4、上限 600 秒) の 1 回の実時間。なければ 630 秒。見積りの大きい組から、積んだ見積りの小さい分担へ (LPT)
回し方: python analysis/bigm_20261209/run.py K analysis/bigm_20261209/shards_240.json analysis/bigm_20261209/res_240_sK.jsonl"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
b, K = sys.argv[1], int(sys.argv[2])
S = int(sys.argv[3]) if len(sys.argv) > 3 else 3
TL = 600
RS = [r for r in map(json.loads, open(D / "scan.jsonl_0")) if "miplib240" in r["sets"] and "error" not in r and r.get("rows", 0)]
PR = sorted(r["problem"] for r in RS)
PREC = {r["problem"] for r in RS if r.get("prec_bnd", 0) + r.get("prec_unb", 0) > 0}
W = {}
for f in glob.glob(str(D.parent / "combo3_20261126" / "s2" / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            th = {"def_t1": 1, "def_t4": 4}.get(r["cfg"])
            if th and r.get("wall"):
                W[(r["problem"], th)] = r["wall"]
CF = ["def", "ce"]
units = []
for i, (p, th, s) in enumerate((p, th, s) for p in PR for th in (1, 4) for s in range(1, S + 1) if p in PREC or (th == 1 and s == 1)):
    w = W.get((p, th), TL + 30.0)
    cf = CF[i % 2:] + CF[:i % 2]
    units.append((2 * w, [[p, f"{c}_t{th}", s, TL, "m240"] for c in cf]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: load[j])
    sh[k] += runs; load[k] += w
cfgs = {"def_t1": {}, "ce_t1": {"ENOMOTO_MIP_BIGMCYC": "ce"}, "def_t4": {}, "ce_t4": {"ENOMOTO_MIP_BIGMCYC": "ce"}}
(D / "shards_240.json").write_text(json.dumps({"build": b, "cfgs": cfgs, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(len(PR), "問,", sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1),
      "見積りなし", sum(1 for p in PR for th in (1, 4) if (p, th) not in W))
