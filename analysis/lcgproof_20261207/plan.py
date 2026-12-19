"""分担表: python analysis/lcgproof_20261207/plan.py → picked.json・shards.json (analysis/pset2_20261205/run.py と同じ形)。
- HEAD5 の依頼 (2026-12-07、利用者の了承): LCG の「証明役」としての効き目を、証明が主の問題で測る。
- 問題: pick.py の候補 (cand.json、既定で「最後の暫定解の改善が全体の 2 割以内」かつ「解けた、または上限で下界だけが残った」回が半分以上) から、
  2 回中 1 回だけの曖昧な問題を外し、名指しの 10teams (既定では探すのが主。対照) を足した 19 問。
- 腕: def (今の既定)・nolcg (木の LCG を切る: LCGTHREAD=0 と LCGBANK=0。LCGTHREAD=0 だけでは 4T は 0 番のスレッドの取り分の LCG に戻り、
  1T は何も変わらないため)・A (PRELCG=A)・AZ (PRELCG=AZ、再スタートの後の前処理の LCG を続きとして回す)。
- 1T・4T、種 1・2、300 秒。同じ (問題, 種, スレッド数) の 4 腕は続けて解き、順は組ごとにずらす。1 分担 (1 台)。
- 全部の腕に ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_LCGPROOF=1 (診断。道筋は変えない) を run.py が付ける。"""
import json, subprocess
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
DROP = {"CMS750_4": "2 回中 1 回 (1T は最後の改善 569 秒 / 600 秒)", "graphdraw-domain": "2 回中 1 回", "neos-1445765": "2 回中 1 回 (1T は 27.4 / 29.5 秒)",
        "neos-2657525-crna": "2 回中 1 回", "neos-3046615-murg": "2 回中 1 回", "neos-3754480-nidda": "2 回中 1 回",
        "fhnw-binpack4-4": "2 回中 1 回 (実行不能の型は bnatt500・neos859080 で足りる)"}
cand = json.loads((D / "cand.json").read_text())
picked = [dict(problem=e["problem"], why=f"証明が主 {e['n_proof']}/{e['n_runs']}") for e in cand if e["problem"] not in DROP]
picked.append(dict(problem="10teams", why="名指し (既定では探すのが主: 最後の改善が最後の 1 割。A では速い。対照)"))
picked.sort(key=lambda e: e["problem"])
(D / "picked.json").write_text(json.dumps({"picked": picked, "dropped": DROP}, ensure_ascii=False, indent=1))
ARMS = {"def": {}, "nolcg": {"ENOMOTO_MIP_LCGTHREAD": "0", "ENOMOTO_MIP_LCGBANK": "0"}, "A": {"ENOMOTO_MIP_PRELCG": "A"}, "AZ": {"ENOMOTO_MIP_PRELCG": "AZ"}}
NAMES = list(ARMS)
CFGS = {f"{n}_{th}": dict(e) for th in ("t1", "t4") for n, e in ARMS.items()}
sh = []
for s in (1, 2):
    for th in ("t4", "t1"):
        for i, e in enumerate(picked):
            k = (i + s) % len(NAMES)
            for n in NAMES[k:] + NAMES[:k]:
                sh.append([e["problem"], f"{n}_{th}", s, 300, "proof"])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=0))
print(len(picked), "問、", len(sh), "回、build", build)
