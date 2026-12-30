"""python3 check2.py 置き場 [並列=2] [秒=600] → chk2.jsonl。analyze.py の 20 秒では解が出ず、検査が 0 本だった点だけを、書き出した問題 (元の行だけ) を長く解いて検査する。
改良のたびの解を全部集めて使う (最後の 1 つだけにしない)。解が出なければ nsol=0 と残す (= 検査できていない)。"""
import json, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from analyze import model, parse_cut, read_lp
def one(a):
    f, tl = a; rd = read_lp(f); h = model(rd, rd["m"], True); h.setOptionValue("time_limit", tl); sols = []
    h.cbMipImprovingSolution.subscribe(lambda e: sols.append(np.array(e.data_out.mip_solution)))
    h.run(); i = h.getInfo()
    if i.primal_solution_status == 2: sols.append(np.array(h.getSolution().col_value))
    n = bad = 0; worst = {}
    for e in (".highs", ".ours"):
        g = Path(f).with_suffix(e)
        for l in open(g) if g.exists() and sols else []:
            w = l.split()
            if w[0] != "K": continue
            k = parse_cut(w); n += 1; v = max(k[6] @ s[k[5]] for s in sols) - k[7]
            if v > 1e-6 * max(1, abs(k[7]), np.max(np.abs(k[6]))): bad += 1; worst[k[0]] = max(worst.get(k[0], 0), float(v))
    return dict(p=Path(f).parent.name, stem=Path(f).stem, nsol=len(sols), mip=i.objective_function_value if sols else None, bound=i.mip_dual_bound, n=n, bad=bad, worst=worst)
if __name__ == "__main__":
    R = Path(sys.argv[1]); o = R / "chk2.jsonl"; done = {(r["p"], r["stem"]) for r in map(json.loads, open(o))} if o.exists() else set()
    rs = [r for r in map(json.loads, open(R / ("res.jsonl" if (R / "res.jsonl").exists() else "wide.jsonl"))) if r.get("nchk") == 0 and (R / f"{r['p']}_{r['pt']}" / (r["stem"] + ".ours")).exists()]
    J = [(str(R / f"{r['p']}_{r['pt']}" / (r["stem"] + ".lp")), float(sys.argv[3]) if len(sys.argv) > 3 else 600.0) for r in rs if (f"{r['p']}_{r['pt']}", r["stem"]) not in done]
    with Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 2, maxtasksperchild=1) as P:
        for r in P.imap_unordered(one, J):
            with open(o, "a") as g: g.write(json.dumps(r) + "\n")
            print(r, flush=True)
