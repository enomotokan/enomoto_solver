"""候補の洗い出し: benchmark 240 問は rel240d (HiGHS 1.16.1 1T、2026-12-09) と rel240e (今に近い既定 1f2b738e2 1T、2026-12-18) を、
P58 は既存の HiGHS 1T の結果と今の既定の結果があれば突き合わせる。解けた = optimal か infeasible。時間は解けなければ 600。
出力 cand_b240.json: HiGHS が速いか HiGHS だけ解けた問題 (時間の比つき)。"""
import json, glob, math
from pathlib import Path
A = Path(__file__).resolve().parents[1]
SOLVED = ("optimal", "infeasible")
def load(d, cfg):
    out = {}
    for f in sorted(glob.glob(str(A / d / "res*.jsonl"))):
        for l in open(f):
            try: r = json.loads(l)
            except Exception: continue
            if r.get("cfg") == cfg and r.get("tl") == 600: out[r["problem"]] = r["result"]
    return out
H = load("rel240d_20261209", "highs_t1"); E = load("rel240e_20261218", "def_t1")
def st(x): return {"Optimal": "optimal", "Infeasible": "infeasible"}.get(x.get("status"), x.get("status"))
def t(x): return x.get("time") if st(x) in SOLVED and x.get("time") is not None else 600.0
rows = []
for p in sorted(set(H) & set(E)):
    h, e = H[p], E[p]
    hs, es = st(h) in SOLVED, st(e) in SOLVED
    if not hs and not es: cls = "both_unsolved"
    elif hs and not es: cls = "highs_only"
    elif es and not hs: cls = "ours_only"
    else: cls = "highs_faster" if t(h) < t(e) else "ours_faster"
    rows.append({"problem": p, "cls": cls, "highs": [h.get("status"), round(t(h), 1)], "ours": [e.get("status"), round(t(e), 1)],
                 "ratio": round((t(e) + 1) / (t(h) + 1), 2)})
from collections import Counter
print(len(H), len(E), Counter(r["cls"] for r in rows))
json.dump(rows, open(Path(__file__).parent / "cand_b240.json", "w"), indent=0)
hf = sorted([r for r in rows if r["cls"] in ("highs_faster", "highs_only")], key=lambda r: -r["ratio"])
for r in hf: print(r["problem"], r["cls"], r["highs"], r["ours"], r["ratio"])
