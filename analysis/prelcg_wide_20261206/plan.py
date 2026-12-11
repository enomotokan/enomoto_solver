"""分担表: python analysis/prelcg_wide_20261206/plan.py '名前:ENV=値 ENV=値 ...' ['名前:...' ...] → shards.json (analysis/pset2_20261205/run.py と同じ形)。
- HEAD5 の依頼: EwwjY がまとめた前処理の LCG の設定 (PRECHAIN の L・段 1b / F・4T で探索役を持ち越さない形 k) を、今の既定と比べる。
- 問題は P (MIPLIB の 58 問、analysis/cbcimpl_20261029/probs.py)。pset2 の見張り 19 問 (guard.json) は P に含まれるので、同じ回を集計で分けて出す。
- 腕: def (今の既定) と、引数で渡す腕 (名前と環境変数の組。例 'A:ENOMOTO_MIP_PRELCG=A')。1T・4T、60 秒、種 1〜3。両方の腕に ENOMOTO_MIP_LOG=1 (受け渡しの行を拾う。道筋は変えない)。
- 同じ (問題, 種, スレッド数) の腕は続けて解く。順は組ごとにずらす。1 分担 (1 台)。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
ARMS = {}
for a in sys.argv[1:]:
    name, kv = a.split(":", 1)
    ARMS[name] = dict(x.split("=", 1) for x in kv.split())
if not ARMS:
    sys.exit("腕を引数で渡す (例: 'A:ENOMOTO_MIP_PRELCG=A' 'AB:ENOMOTO_MIP_PRELCG=AB')")
G = {"ENOMOTO_MIP_LOG": "1"}
NAMES = ["def"] + list(ARMS)
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(G)
    for name, env in ARMS.items():
        CFGS[f"{name}_{th}"] = dict(G, **env)
GU = {e["problem"] for e in json.loads((WT / "analysis" / "pset2_20261205" / "guard.json").read_text())["problems"]}
sh = []
for s in (1, 2, 3):
    for th in ("t4", "t1"):
        for i, p in enumerate(PROBS):
            k = (i + s) % len(NAMES)
            cf = [f"{n}_{th}" for n in NAMES[k:] + NAMES[:k]]
            for c in cf:
                sh.append([p, c, s, 60, "guard" if p in GU else "p"])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=0))
print(len(PROBS), "問、うち見張り", len(GU & set(PROBS)), "問、", len(sh), "回、build", build, "腕", ARMS)
