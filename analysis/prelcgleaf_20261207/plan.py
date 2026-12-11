"""分担表: python analysis/prelcgleaf_20261207/plan.py → shards.json (回すのは run.py)。
- 腕: pre (ENOMOTO_MIP_PRELCG=1、今の形) と preq (=1q、前処理の LCG の葉で LP を解く)。どちらも診断 ENOMOTO_MIP_PRELCG_DIAG=1。
- 問題: 連続列の混ざる 9 問。1T・4T、種 1、120 秒。同じ (問題, スレッド数) の 2 腕は続けて解く。1 分担 (1 台)。"""
import json, subprocess
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
G = {"ENOMOTO_MIP_PRELCG_DIAG": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"pre_{th}"] = dict(G, ENOMOTO_MIP_PRELCG="1")
    CFGS[f"preq_{th}"] = dict(G, ENOMOTO_MIP_PRELCG="1q")
PROBS = ["mzzv42z", "swath1", "neos17", "timtab1", "qiu", "rocI-4-11", "neos-911970", "rout", "pk1"]
sh = []
for th in ("t1", "t4"):
    for i, p in enumerate(PROBS):
        cf = [f"pre_{th}", f"preq_{th}"] if i % 2 == 0 else [f"preq_{th}", f"pre_{th}"]
        for c in cf:
            sh.append([p, c, 1, 120, "mixed"])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / "shards.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [sh]}, ensure_ascii=False, indent=0))
print(len(PROBS), "問、", len(sh), "回、build", build)
