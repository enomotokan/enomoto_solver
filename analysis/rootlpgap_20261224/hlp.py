"""HiGHS の前処理の後の LP の値。python3 hlp.py 問題[,..] [規則を切るビット番号のコンマ区切り | all | none] [LP の秒の上限]
all は 0〜24 を 1 つずつ切る。1 行 1 JSON (問題、切った規則、行・列・非零、LP の値 (元の問題の目的の単位)、秒)。"""
import json, sys, time
from pathlib import Path
import highspy
C = Path(__file__).resolve().parents[2] / ".miplib_cache"
def one(p, off, tl):
    h = highspy.Highs()
    for k, v in (("output_flag", False), ("threads", 1), ("presolve_rule_off", off)): h.setOptionValue(k, v)
    if h.readModel(str(C / f"{p}.mps")) == highspy.HighsStatus.kError: sys.exit(f"{p}: 読めない")
    t0 = time.time()
    if h.presolve() == highspy.HighsStatus.kError: sys.exit(f"{p}: 前処理が誤りを返した")
    t1 = time.time()
    lp = h.getPresolvedLp()
    r = {"problem": p, "off": off, "rows": lp.num_row_, "cols": lp.num_col_, "nnz": len(lp.a_matrix_.index_), "pre": round(t1 - t0, 2)}
    if lp.num_col_ == 0: r.update(status="reduced", obj=lp.offset_); return r
    lp.integrality_ = []
    g = highspy.Highs()
    for k, v in (("output_flag", False), ("threads", 1), ("time_limit", tl)): g.setOptionValue(k, v)
    g.passModel(lp); g.run()
    r.update(status=g.modelStatusToString(g.getModelStatus()), obj=g.getInfo().objective_function_value, lp=round(time.time() - t1, 2))
    return r
if __name__ == "__main__":
    a = sys.argv[2] if len(sys.argv) > 2 else "none"; tl = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0
    offs = [0] if a == "none" else [0] + [1 << b for b in range(25)] if a == "all" else [sum(1 << int(b) for b in a.split("+"))]
    for p in sys.argv[1].split(","):
        for o in offs: print(json.dumps(one(p, o, tl)), flush=True)
