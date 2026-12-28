"""版の差を見る 30 問を選ぶ (新しい版を回す前に固定): python vpick.py 行のある場所 → vpick.json
4T・元の並び・1e-4 で片方だけ解けた問題を、ENOMOTO だけ・HiGHS だけの 2 層に分け、数に比例して乱数 (種 1228) で 30 問選ぶ。元の行 (res_s*.jsonl) だけを使い、測り直し (res_fix_*) は使わない。"""
import json, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent; S = {}
for f in sorted(Path(sys.argv[1]).glob("res_s?.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if (r["th"], r["perm"], r["gap"]) == (4, 0, 1e-4): S.setdefault(r["problem"], {})[r["solver"]] = r["status"] in ("optimal", "infeasible")
E = sorted(p for p, v in S.items() if v["ours"] and not v["highs"]); H = sorted(p for p, v in S.items() if v["highs"] and not v["ours"]); assert (len(S), len(E), len(H)) == (240, 31, 8), (len(S), len(E), len(H))
nh = round(30 * len(H) / (len(E) + len(H))); g = random.Random(1228); o = {"E だけ": sorted(g.sample(E, 30 - nh)), "H だけ": sorted(g.sample(H, nh))}
(D / "vpick.json").write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n"); print({k: len(v) for k, v in o.items()}, o)
