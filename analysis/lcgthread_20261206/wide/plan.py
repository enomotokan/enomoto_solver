"""分担表: python analysis/lcgthread_20261206/wide/plan.py → shards.json (analysis/pset2_20261205/run.py と同じ形)。
- 問題は P (MIPLIB の 58 問、analysis/cbcimpl_20261029/probs.py)。pset2 の見張り 19 問 (guard.json) は P に含まれるので、同じ回を集計で分けて出す。
- 腕: def (今の既定) と ef (ENOMOTO_MIP_LCGTHREAD=ef)。どちらも診断 ENOMOTO_MIP_LCGSHARE_DIAG (取り分の LCG の秒、解き方は変えない)。4T、60 秒、種 1〜3。
- 同じ (問題, 種) の 2 腕は続けて解く。順は組ごとに入れ替える。1 分担 (1 台)。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
G = {"ENOMOTO_MIP_LCGSHARE_DIAG": "1"}
CFGS = {"def_t4": dict(G), "ef_t4": dict(G, ENOMOTO_MIP_LCGTHREAD="ef")}
GU = {e["problem"] for e in json.loads((WT / "analysis" / "pset2_20261205" / "guard.json").read_text())["problems"]}
sh = []
for s in (1, 2, 3):
    for i, p in enumerate(PROBS):
        cf = ["def_t4", "ef_t4"] if (i + s) % 2 == 0 else ["ef_t4", "def_t4"]
        for c in cf:
            sh.append([p, c, s, 60, "guard" if p in GU else "p"])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=0))
print(len(PROBS), "問、うち見張り", len(GU & set(PROBS)), "問、", len(sh), "回、build", build)
