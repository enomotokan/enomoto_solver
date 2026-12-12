"""前後比べ (cmp.jsonl など) を問題 × スレッドごとに 3 設定で並べる (python agg_cmp.py [名前、既定 cmp])。"""
import json, sys
NAME = sys.argv[1] if len(sys.argv) > 1 else "cmp"
R = {}
for l in open(f"{NAME}.jsonl"):
    r = json.loads(l)
    R[(r["problem"], r["threads"], r["cfg"])] = r
probs = list(dict.fromkeys(k[0] for k in R))
def cell(r):
    f = r.get("final") or {}
    st = f.get("status", "-")
    o = f.get("objective")
    res = f"最適 {f.get('time', 0):.1f}s" if st == "optimal" else (f"{o:.6g}" if o is not None else "解なし")
    b = f.get("bound")
    bs = "" if st == "optimal" or b is None or b == float("-inf") else f" 界 {b:.6g}"
    fac = r.get("factor", "")
    sv = ""
    if "saved nnz" in fac:
        sv = " 減" + fac.split("saved nnz ")[1].split(" of")[0]
    return f"{res}{bs} | 根LP {r.get('root_secs', '-')}s/{r.get('root_iters', '-')} 非零 {r.get('root_nnz', '-')} 切 {r.get('cuts', '-')} 切後 {r.get('cut_obj', '-')} 対称 {r.get('sym_gens', '-')}{sv}"
for p in probs:
    for th in (1, 4):
        print(f"== {p} {th}T")
        for c in ("def", "fac", "facu"):
            if (p, th, c) in R:
                print(f"  {c:4s} {cell(R[(p, th, c)])}")
