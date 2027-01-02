"""秒の比べの問題を選ぶ (測る前に固定): python3.13 pick_sec.py 版 → sets.json の `sec_hit`・`sec_miss`。
hit = hold2 のうち am で根の終わりの下界が隙間の 5% 以上伸びた問題の全部。
miss = hold2 の残りで、am が分離の手間を使った (呼ばれた) のに伸びが 5% 未満で、元が根で閉じていない問題から、種 20270104 で無作為に 15 問 (足りなければ全部)。"""
import json, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ver = sys.argv[1]; S = json.load(open(D / "sets.json"))
opt = {t[1]: float(t[2]) for t in map(str.split, open(D.parents[0] / "coll2017_20261219/raw/miplib2017-v38.solu")) if len(t) > 2 and t[0] in ("=opt=", "=best=")}
R = {(r["p"], r["arm"]): r for r in map(json.loads, open(D / "rootcmp.jsonl")) if r["ver"] == ver}; hit = []; miss = []; no = []
for p in S["hold2"]:
    a, b = R.get((p, "base")), R.get((p, "capam"))
    if not a or not b or p not in opt or a["bound"] is None or b["bound"] is None: no.append(p); continue
    g = abs(opt[p] - a["bound"])
    if a["st"] == "optimal" or g <= 1e-4 * max(abs(opt[p]), 1e-3): continue
    if abs(b["bound"] - a["bound"]) >= .05 * g: hit.append(p)
    elif b["calls"]: miss.append(p)
S["sec_hit"] = hit; S["sec_miss"] = sorted(random.Random(20270104).sample(miss, min(15, len(miss)))); json.dump(S, open(D / "sets.json", "w"), ensure_ascii=False, indent=0)
print("値なし", no, "\nhit", len(hit), hit, "\nmiss", len(miss), "→", S["sec_miss"])
