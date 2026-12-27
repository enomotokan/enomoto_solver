"""答え合わせ (最適値の一覧 scripts/miplib2017-v31.solu と、腕どうし) と、生成元の残り方の表。python3 chk.py ファイル..."""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; S = {}
for l in open(D.parents[1] / "scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 2: S[t[1]] = (t[0], float(t[2]) if len(t) > 2 else None)
R = [json.loads(l) for f in sys.argv[1:] for l in open(D / f)]; bad = []; seen = {}; no = set()
tol = lambda a: 1.1e-4 * max(1.0, abs(a))  # 既定の相対差 1e-4 で止まるので、それより細かい食い違いは誤りとしない
for r in R:
    k, v = S.get(r["p"], ("", None)); z, b, id_ = r["objective"], r["bound"], (r["p"], r["s"], r["th"], r["arm"], r["status"], r["objective"], r["bound"])
    if r["rc"] or r["panic"]: bad.append(("異常終了", id_))
    if v is None: no.add(r["p"])
    elif k == "=opt=" and r["status"] == "optimal" and abs(z - v) > tol(v): bad.append(("最適値が違う", id_, v))
    elif k == "=opt=" and None not in (z, b) and min(abs(z - v), abs(b - v)) > tol(v) and (z - v) * (b - v) > 0: bad.append(("下界と解が最適値の同じ側", id_, v))
    if r["status"] == "infeasible" and k != "=inf=": bad.append(("実行不能と答えた", id_))
    if r["status"] == "optimal":
        o = seen.setdefault(r["p"], z)
        if abs(o - z) > 2 * tol(o): bad.append(("走どうしで違う", id_, o))
print(f"走 {len(R)}、誤りの疑い {len(bad)}、最適値の一覧に値がない問題 {sorted(no)}"); [print("  !", *b) for b in bad]
print("| 問題 | 種 | 腕 | 状態 | 秒 | 再スタート時のノード | 残った/元 | SYMCUT (札なし→札あり/元) | SYMFIXW で写した境界 |\n|---|---|---|---|---|---|---|---|---|")
for r in sorted(R, key=lambda r: (r["p"], r["s"], r["arm"])):
    if r["rst"]: print(f"| {r['p']} | {r['s']} | {r['arm']} | {r['status']} | {r['time'] or 0:.0f} | {r['rst']} | {' '.join('/'.join(k) for k in r['keeps'])} | {' '.join(f'{x[1]}→{x[2]}/{x[3]}' for x in r['cut'])} | {' '.join(x[1] for x in r['fixw'])} |")
