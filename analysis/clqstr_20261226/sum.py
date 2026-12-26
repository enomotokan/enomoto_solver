"""res.jsonl の表。下界は lp_* の最後に解けた値 (最小化の向き)、伸びは始めの LP 値から。python3 sum.py [all]"""
import json, sys
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).resolve().parent / "res.jsonl")]
def last(d, k):
    v = [r[2] for r in d["lp_" + k]["rounds"] if r[2] is not None]; return v[-1] if v else d["obj"]
print("問題 時点 LP行 表 obj 分数列 | 上限f | いま(100本) 本/最大 | 上限なし | 行から | 新(対 上限なし) | 新(対 いま) | 組 抜かない組 | 伸び: いま / 上限なし / 行だけ / 両方 | 秒 分離(いま,なし,行) LP込み(4腕)")
for r in R:
    if not r["diag"]: print(r["p"], r["wall"], r["rc"], "数えなし", (r.get("end") or {}).get("status"), r.get("tail", "")[-150:].replace("\n", " ")); continue
    for d in r["diag"]:
        if not d["all"][0] and not d["row"][0] and "all" not in sys.argv: print(r["p"], d["at"], "破れなし", "表", d["cliques"], "張り付き", d["tight"]); continue
        g = [last(d, k) - d["obj"] for k in ("cur", "all", "row", "all+row")]
        print(r["p"], d["at"], d["lp_rows"], d["cliques"], f"{d['obj']:.8g}", d["nfrac"], "|", d["sig_max"], "|", *(f"{d[k][0]}/{d[k][1]:.3f} |" for k in ("cur", "all", "row", "row_new_all", "row_new_cur")), d["pairs"], d["pairs_nodrop"], f"抜{d['skipped']}" + ("期限" if d["capped"] else ""), "|", *(f"{v:.6g}" for v in g), "|", *(d[k][2] for k in ("cur", "all", "row")), "|", *(d["lp_" + k]["secs"] for k in ("cur", "all", "row", "all+row")), "|回", *(len(d["lp_" + k]["rounds"]) for k in ("cur", "all", "row", "all+row")), "未完" if any(x[2] is None for k in ("cur", "all", "row", "all+row") for x in d["lp_" + k]["rounds"]) else "")
