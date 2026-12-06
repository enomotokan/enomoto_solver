"""分担表: python analysis/prelcg_wide_20261206/plan.py 'ENV=値 ENV=値 ...' → shards.json (analysis/pset2_20261205/run.py と同じ形)。
- HEAD5 の依頼: EwwjY がまとめた前処理の LCG の設定 (PRECHAIN の L・段 1b / F・4T で探索役を持ち越さない形 k) を、今の既定と比べる。
- 問題は P (MIPLIB の 58 問、analysis/cbcimpl_20261029/probs.py)。pset2 の見張り 19 問 (guard.json) は P に含まれるので、同じ回を集計で分けて出す。
- 腕: def (今の既定) と new (引数で渡す環境変数の組)。1T・4T、60 秒、種 1〜3。両方の腕に ENOMOTO_MIP_LOG=1 (受け渡しの行を拾う。道筋は変えない)。
- 同じ (問題, 種, スレッド数) の 2 腕は続けて解く。順は組ごとに入れ替える。1 分担 (1 台)。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
NEW = dict(kv.split("=", 1) for kv in sys.argv[1].split()) if len(sys.argv) > 1 else {}
if not NEW:
    sys.exit("new の腕の環境変数を引数で渡す (例: 'ENOMOTO_MIP_PRELCG=1 ENOMOTO_MIP_PRECHAIN=ebiL')")
G = {"ENOMOTO_MIP_LOG": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(G)
    CFGS[f"new_{th}"] = dict(G, **NEW)
GU = {e["problem"] for e in json.loads((WT / "analysis" / "pset2_20261205" / "guard.json").read_text())["problems"]}
sh = []
for s in (1, 2, 3):
    for th in ("t4", "t1"):
        for i, p in enumerate(PROBS):
            cf = [f"def_{th}", f"new_{th}"] if (i + s) % 2 == 0 else [f"new_{th}", f"def_{th}"]
            for c in cf:
                sh.append([p, c, s, 60, "guard" if p in GU else "p"])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=0))
print(len(PROBS), "問、うち見張り", len(GU & set(PROBS)), "問、", len(sh), "回、build", build, "new", NEW)
