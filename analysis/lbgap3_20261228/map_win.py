"""既定 (lbmdef_1T) の経過の行から、時刻 t での窓の下界の伸び s(t) = (lb(t) − lb(t/2)) / (lb(t) − 根の LP) を出す (止まっていれば 0 に近い)。
得・害の問題の分かれ目の候補。res_map.jsonl と removeC_20261224/logs/lbmdef_1T_*。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "removeC_20261224" / "logs"
R = {r["problem"]: r for r in map(json.loads, open(D / "res_map.jsonl")) if r["tag"] == "lbmdef_1T"}
G = {"graphdraw-domain", "mas74", "gen-ip054", "gen-ip002", "neos5", "timtab1", "blp-ic98"}; H = {"mas76", "mik-250-20-75-4", "pk1", "roll3000"}
def series(p):
    x = gzip.open(L / f"lbmdef_1T_{p}_s1.log.gz", "rt").read()
    return [(float(t), float(lb)) for t, lb in re.findall(r"MIP: +(\S+)s nodes +\d+ open +\d+ lb (\S+) ub", x) if lb not in ("inf", "-inf")]
def at(sr, t):
    v = [lb for tt, lb in sr if tt <= t]
    return v[-1] if v else None
rows = []
for p, r in R.items():
    lp = r["result"].get("root_lp_value"); sr = series(p)
    if lp is None or not sr: continue
    out = []
    for t in (10, 20, 40):
        a, b = at(sr, t), at(sr, t / 2)
        out.append(None if a is None or b is None or abs(a - lp) < 1e-12 else (a - b) / (a - lp))
    rows.append(("得" if p in G else "害" if p in H else "", p, r["result"]["status"][:3], out))
for lab, p, st, o in sorted(rows, key=lambda x: (x[0] == "", x[0], x[1])):
    print(f"{lab:2} {p:26} {st} " + " ".join("-" if v is None else f"{v:.3f}" for v in o))
