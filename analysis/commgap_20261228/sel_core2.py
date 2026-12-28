"""CORE2 (ENOMOTO_MIP_CORE2=1) の広い確かめに使う問題を、残った 33 問から機械的に選ぶ (HEAD5 の依頼、計測なし)。
python analysis/commgap_20261228/sel_core2.py > analysis/commgap_20261228/sel_core2.txt
- 残った 33 問 = commgap の 41 問のうち res_cg.jsonl (版 92308572d2、rel_gap 1e-4) で 600 秒以内に終わらなかった問題。
- MPS (.miplib_cache) を読み、目的の行の非零の列を整数 (MARKER INTORG の中、または BOUNDS の BV・UI・LI) と連続に分ける。
- 「整数」: 目的の非零がすべて整数列。
- 「展開」: 目的の非零が連続列 1 本だけで、その列を含む行のうち、ほかの非零がすべて整数列の行が 1 本以上ある
  (z = Σ c_j x_j や z ≥ Σ ... のように、目的を整数列の式に置き換えられる形)。行の向き・等号かは見ていない。
- 「混合」: それ以外 (CORE2 の対象外とみる)。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parent.parent

def read(path):
    rows = {}; obj = None; col_int = {}; ent = defaultdict(list); sec = None; intm = False; bint = set()
    for line in open(path, errors="replace"):
        if not line.strip() or line[0] == "*": continue
        if line[0] not in " \t":
            sec = line.split()[0]; continue
        t = line.split()
        if sec == "ROWS":
            rows[t[1]] = t[0]
            if t[0] == "N" and obj is None: obj = t[1]
        elif sec == "COLUMNS":
            if len(t) >= 3 and t[1] == "'MARKER'":
                intm = "'INTORG'" in t; continue
            c = t[0]; col_int.setdefault(c, intm)
            for i in range(1, len(t) - 1, 2):
                ent[c].append((t[i], float(t[i + 1])))
        elif sec == "BOUNDS":
            if t[0] in ("BV", "UI", "LI") and len(t) >= 3: bint.add(t[2])
    for c in bint: col_int[c] = True
    return obj, rows, col_int, ent

def classify(path):
    obj, rows, isint, ent = read(path)
    oc = [c for c, es in ent.items() for r, v in es if r == obj and v != 0]
    ni = sum(isint[c] for c in oc); nc = len(oc) - ni
    if nc == 0: return "整数", len(oc), ni, nc
    if nc == 1 and ni == 0:
        z = next(c for c in oc if not isint[c])
        zr = {r for r, v in ent[z] if r != obj and v != 0}
        other = defaultdict(lambda: True)
        for c, es in ent.items():
            if c == z: continue
            for r, v in es:
                if r in zr and v != 0 and not isint[c]: other[r] = False
        if any(other[r] for r in zr): return "展開", len(oc), ni, nc
    return "混合", len(oc), ni, nc

NEW = [json.loads(l) for l in open(D / "res_cg.jsonl") if l.strip()]
left = [r["problem"] for r in NEW if str(r["result"]["status"]).lower() not in ("optimal", "infeasible")]
print(f"残った問題 {len(left)} 問")
print(f"{'問題':28s} {'分け':4s} {'目的nnz':>8s} {'整数':>7s} {'連続':>6s}")
for p in left:
    k, n, ni, nc = classify(MAIN / ".miplib_cache" / f"{p}.mps")
    print(f"{p:28s} {k:4s} {n:8d} {ni:7d} {nc:6d}")
