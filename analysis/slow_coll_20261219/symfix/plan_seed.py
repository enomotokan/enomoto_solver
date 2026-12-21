"""A+B と既定の種 2・3 の追加の比べ (HEAD5 の依頼。既定に諮る前に、P58 で A+B が遅く・解けなくなった問題がゆらぎかを見る):
python analysis/slow_coll_20261219/symfix/plan_seed.py [shards_seed.json] → analysis/lcgbank1t_20261210/run.py 0 分担表 結果。
- 4T: supportcase26・physiciansched6-2、1T: gen-ip054。種 2・3、600 秒、集合 p58。腕 ab・def を続けて解き、腕の順は回ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
ARM = {"ab": {"ENOMOTO_MIP_DEPDROP": "sa", "ENOMOTO_MIP_SYM_OF_ORBIT_AUTO": "1"}, "def": {}}
CFGS = {f"{a}_{t}": v for a, v in ARM.items() for t in ("t1", "t4")}
rows, i = [], 0
for p, t in (("supportcase26", "t4"), ("physiciansched6-2", "t4"), ("gen-ip054", "t1")):
    for s in (2, 3):
        for a in (["ab", "def"] if i % 2 == 0 else ["def", "ab"]):
            rows.append([p, f"{a}_{t}", s, 600, "p58"])
        i += 1
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards_seed.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [rows]}, ensure_ascii=False, indent=1))
print(out, build, len(rows))
