"""LCGBANK の r3+R・y+R と既定 (pieqo) の比べの分担表: python analysis/lcgbank1t_20261210/plan2.py shards2.json
→ 回すのは run.py (分担 K を 2 時間の窓 1 つずつ)。集計は summ.py。
- 腕: r3 (ENOMOTO_MIP_LCGBANK=pieqo3R)、yR (pieqoyR)、def (今の既定)。
- 分担 0: P58 1T 種 1、1: P58 1T 種 2 (各 116 回、60 秒、集合 p58)。
- 分担 2: lcgproof のうち P58 にない 11 問の 1T、種 1・2 (60 秒、集合 lcgp)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は問題ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
LCGP = [p for p in (r["problem"] for r in json.loads((WT / "analysis/lcgproof_20261207/picked.json").read_text())["picked"]) if p not in P58]
CFGS = {f"{a}_t1": ({"ENOMOTO_MIP_LCGBANK": {"r3": "pieqo3R", "yR": "pieqoyR"}[a]} if a != "def" else {}) for a in ("r3", "yR", "def")}
arms = ["r3", "yR", "def"]
shs = []
for s in (1, 2):
    rows = []
    for i, p in enumerate(P58):
        r = (i + s) % 3
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_t1", s, 60, "p58"])
    shs.append(rows)
rows = []
for s in (1, 2):
    for i, p in enumerate(LCGP):
        r = (i + s) % 3
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_t1", s, 60, "lcgp"])
shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards2.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, [len(s) for s in shs])
