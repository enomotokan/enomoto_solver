"""見るべき問題の def / nobal の秒: python focus.py → 標準出力。
- 1T: newold で旧い既定だけ解けた 9 問と、cut1t の段 2 の 8 問 (戻るか)。
- 4T: refacbal の既定化のとき (analysis/lpgap_20261126 9.7 節、P 4 スレッド) に k で得た 10teams・neos5・mzzv42z と、nw04 (k で遅くなった)。"""
import glob, json
from pathlib import Path
D = Path(__file__).resolve().parent
TL = 600.0
R = {}
for f in sorted(glob.glob(str(D / "res_s*.jsonl"))):
    for l in open(f):
        if l.strip():
            r = json.loads(l); k = (r["problem"], r["cfg"])
            if k not in R or str(r["result"].get("status")) not in ("crash", "fetch_error"): R[k] = r
def t(r):
    if r is None: return "—"
    st = str(r["result"].get("status") or "").lower()
    return f"{min(r['result'].get('time') or TL, TL):.0f}" if st in ("optimal", "infeasible") else ("TL" if st == "time_limit" else st)
G1 = ["ns1208400", "neos-933966", "pg5_34", "traininstance6", "mushroom-best", "rococoC10-001000", "fast0507", "dano3_5", "neos-1456979",
      "swath3", "qap10", "neos-3627168-kasai", "n2seq36q", "rail507"]
G4 = ["10teams", "neos5", "mzzv42z", "nw04"]
for th, G in (("t1", G1), ("t4", G4)):
    print(f"\n| 問題 ({th}) | def | nobal |\n|---|---:|---:|")
    for p in G: print(f"| {p} | {t(R.get((p, 'def_' + th)))} | {t(R.get((p, 'nobal_' + th)))} |")
