"""M (Mittelmann MIP 48 問、analysis/cand1116_20261115 の M と同じ組) の分担表: python planM.py ビルド N [種...] → shards_M.json
設定 def・s (runM.py の CFGS。s は ENOMOTO_MIP_PROPROW=s、analysis/worse_dual_20261211 の 12 節)、600 秒・4 スレッド。同じ (問題, 種) の 2 組は
同じ分担で続けて解き、順は種で入れ替える。両腕に共通に足す env は環境変数 PLAN_ENV (例 ENOMOTO_MIP_LCGLEAFLEN=0) で分担表に書く。
(analysis/lpwarm_20261211/planM.py の写し。PROPROW 2026-12-12)
見積りは cand1116 の M の回 (cand1116) の時間 + 30 秒。"""
import json, glob, os, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
BUILD = sys.argv[1]
N = int(sys.argv[2]); SEEDS = [int(x) for x in sys.argv[3:]] or [1]
ENV = dict(a.split("=", 1) for a in os.environ.get("PLAN_ENV", "").split() if "=" in a)
T = defaultdict(list)
for f in glob.glob(str(D.parent / "cand1116_20261115" / "res_M_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] == "cand1116":
            T[r["problem"]].append(min(r["result"].get("time") or 600, 600))
est = {p: sum(v) / len(v) + 30 for p, v in T.items()}
C3 = ["def", "s"]
groups = {(p, s): [(p, c, s) for c in (C3 if s % 2 else C3[::-1])] for p in est for s in SEEDS}
load = [0.0] * N; shards = [[] for _ in range(N)]
for (p, s), ts in sorted(groups.items(), key=lambda kv: -est[kv[0][0]]):
    i = min(range(N), key=lambda j: load[j]); shards[i] += [list(t) + [600] for t in ts]; load[i] += len(C3) * est[p]
(D / "shards_M.json").write_text(json.dumps({"build": BUILD, "env": ENV, "shards": shards, "est_hours": [round(x / 3600, 2) for x in load]}, indent=0))
print(len(est), "問", sum(len(s) for s in shards), "回、見積り (時間):", [round(x / 3600, 2) for x in load])
