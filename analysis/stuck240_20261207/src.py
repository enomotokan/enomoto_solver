"""型 A の回で、最適 (または最後) の解をどの手が見つけたか: python src.py (summ.py の後、stages.json を読む)。
HiGHS は木の表の 1 文字目 (J = feasibility jump、L = sub-MIP (RINS・RENS など)、T = ノードの評価、B = 分枝、C = central rounding、
R = randomized rounding、S = LP を解く)、当方は「MIP: new incumbent … [手]」。それぞれ最後の 4 つ (時刻つき)。"""
import json, gzip, re
from pathlib import Path
D = Path(__file__).resolve().parent
for o in json.load(open(D / "stages.json")):
    if "A" not in o["typ"]: continue
    p, th = o["p"], o["th"]
    t = gzip.open(D / f"logs/{p}_highs_{th}.log.gz", "rt", errors="replace").read()
    src = [(m.group(1), float(m.group(2))) for m in (re.match(r"^ ([A-Za-z]) +\d+ +\d+ +\d+ +[0-9.]+% +\S+ +\S+ +.* ([0-9.]+)s$", ln) for ln in t.splitlines()) if m]
    d = gzip.open(D / f"logs/{p}_def_{th}.log.gz", "rt", errors="replace").read()
    inc = re.findall(r"MIP: new incumbent \S+ at node \d+ \(([0-9.]+)s\) \[([^\]]+)\]", d)
    print((f"{p} {th} {o['typ']} | HiGHS: " + " ".join(f"{a}@{b:.0f}" for a, b in src[-4:]) + " | 当方: " + " ".join(f"{s}@{float(x):.0f}" for x, s in inc[-4:])).rstrip())
