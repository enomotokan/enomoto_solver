"""まとめ: python cntsum.py raw|pre"""
import json, os, sys
D = os.path.dirname(os.path.abspath(__file__)); R = [json.loads(l) for l in open(f"{D}/scan_{sys.argv[1]}.jsonl")]
opt = {l.split()[1]: float(l.split()[2]) for l in open(D + "/../../../scripts/miplib2017-v31.solu") if l.startswith(("=opt=", "=best=")) and len(l.split()) > 2}
S = lambda k, Q=R: sum(r.get(k) or 0 for r in Q); C = lambda k: sum((r.get(k) or 0) > 0 for r in R)
print(len(R), "問、数え終わり", sum(bool(r.get("done")) for r in R), "| 問題の数: 範囲の行", C("range"), " 等式", C("eq"), " 1 本の形", C("one_rows"), " 分ける形", C("split_rows"), " 等式で当てはまり (列が固定)", C("eq_rows"), " 一般の整数も入れた形", C("gen_rows"), " 割れた組", C("pairs"))
for r in R:
    if r.get("err"): print("  誤り", r["p"], r["err"][-90:].replace("\n", " "))
for r in R:
    if r.get("split_rows") or r.get("gen_rows") or (r.get("pairs") or 0) >= 0.05 * r.get("m", 1e9):
        o, b = opt.get(r["p"]), r.get("lp"); g = lambda k: f"{r[k]:.8g}" + (f" (閉 {100 * (r[k] - b) / (o - b):.2f}%)" if o is not None and abs(o - b) > 1e-9 and r["lpst"] == "Optimal" else "") if k in r else "-"
        print(f"  {r['p']}: 行 {r['m']} 範囲 {r['range']} | 1 本 {r['one_rows']}/{r['one_coef']} 分ける {r['split_rows']}/{r['split_coef']} 一般 {r.get('gen_rows')} 組 {r.get('pairs')} | LP {b} {r.get('lpst', '')} {r.get('lpt', '')} 秒 → 1 本 {g('lp_one')} {r.get('t_one', '')} 秒、分ける {g('lp_split')} {r.get('t_split', '')} 秒 | 最適 {o}")
