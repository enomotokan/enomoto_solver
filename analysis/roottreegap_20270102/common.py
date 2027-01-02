"""roottreegap の共通: 問題の組と最適値。B = 根の途中で差が付く 8 問、C = 木で差が付く 13 問 + satellites2-40 (依頼の「satellites2」は 60-fs と 40 の 2 問)。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path("/home/user/es_rtg")
B = "app1-2 neos-4300652-rahue neos-3555904-turama supportcase42 traininstance2 nexp-150-20-8-5 neos-2746589-doon neos-3216931-puriri".split()
C = "n3div36 blp-ic98 leo1 50v-10 milo-v12-6-r2-40-1 uct-subprob map10 lotsize neos-1354092 neos-3024952-loue sing44 neos-5195221-niemur satellites2-60-fs satellites2-40".split()
OPT = {p: v["opt"] for p, v in json.load(open(D.parent / "oracle_20261231/groups.json"))["info"].items()}
short = lambda p: p if not p.startswith("neos-") or p.count("-") < 2 else p.split("-", 2)[2]
