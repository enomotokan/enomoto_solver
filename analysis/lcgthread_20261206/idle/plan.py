"""分担表: python analysis/lcgthread_20261206/idle/plan.py → shards.json (回すのは wide/run.py)。
- 比べる腕: def (今の既定)・ef (ENOMOTO_MIP_LCGTHREAD=ef)・efi (ef に、根の段は空きのコアがあるときだけ LCG を回す `i` を足したもの)。
  どれも診断 ENOMOTO_MIP_LCGSHARE_DIAG (取り分の LCG の秒、解き方は変えない)。4T。
- 組 guard: pset2 の見張り 19 問 (analysis/pset2_20261205/guard.json) × 種 1〜3、60 秒。
- 組 nine: 段 2 の 9 問 (plan2.json と同じ) × 種 1・2、300 秒。
- 同じ (問題, 種) の 3 腕は続けて解く。順は組ごとに回す。1 分担 (1 台)。"""
import json, subprocess
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
G = {"ENOMOTO_MIP_LCGSHARE_DIAG": "1"}
CFGS = {"def_t4": dict(G), "ef_t4": dict(G, ENOMOTO_MIP_LCGTHREAD="ef"), "efi_t4": dict(G, ENOMOTO_MIP_LCGTHREAD="efi")}
ARMS = list(CFGS)
GU = [e["problem"] for e in json.loads((WT / "analysis" / "pset2_20261205" / "guard.json").read_text())["problems"]]
NINE = sorted({s[0] for s in json.loads((D.parent / "plan2.json").read_text())["shards"][0]})
sh = []
for setname, probs, seeds, tl in (("guard", GU, (1, 2, 3), 60), ("nine", NINE, (1, 2), 300)):
    for s in seeds:
        for i, p in enumerate(probs):
            k = (i + s) % 3
            for c in ARMS[k:] + ARMS[:k]:
                sh.append([p, c, s, tl, setname])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=0))
print(len(GU), "+", len(NINE), "問、", len(sh), "回、build", build)
