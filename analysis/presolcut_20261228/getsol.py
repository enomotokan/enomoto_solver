"""最適解を集めて元の問題で磨く: python getsol.py <作業場所> [並列]
対象は 240 問 (csched_20261225/list240.json) と P58。miplib.zib.de/downloads/solutions/<問題>/1/ の .sol.gz を落とし、整数列を丸めて固定した LP を HiGHS で解き直して、
{列の名: 値}・目的値を <作業場所>/sol/<問題>.json に書く。最適値 (.solu) と目的が合うかは best に入れる。LP が解けなければ ok は偽"""
import gzip, json, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[2]; W = Path(sys.argv[1]); (W / "sol").mkdir(parents=True, exist_ok=True)
PS = sorted(set(json.load(open(M / "analysis/csched_20261225/list240.json"))) | set(json.load(open(M / "analysis/lcggain_20261208/p58.json"))))
SOLU = {t[1]: (t[0], float(t[2])) for t in (l.split() for l in open(M / "scripts/miplib2017-v31.solu")) if len(t) > 2}


def one(p):
    out = W / "sol" / f"{p}.json"
    if out.exists(): return
    import highspy, numpy as np
    r = dict(p=p, solu=SOLU.get(p), ok=False)
    try:
        v = {}
        for k in range(1, 9):  # 1 番が無い問題は次の番号
            z = subprocess.run(["curl", "-sfL", "-m", "120", "--retry", "3", f"https://miplib.zib.de/downloads/solutions/{p}/{k}/{p}.sol.gz"], capture_output=True).stdout
            if z[:2] != b"\x1f\x8b": continue
            for l in gzip.decompress(z).decode(errors="replace").splitlines():
                t = l.split()
                if len(t) >= 2 and not t[0].startswith(("=", "#")):
                    try: v[t[0]] = float(t[1])
                    except ValueError: pass
            if v: r["id"] = k; break
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 300.0)
        h.setOptionValue("primal_feasibility_tolerance", 1e-9); h.readModel(str(M / f".miplib_cache/{p}.mps"))
        lp = h.getLp(); n = lp.num_col_; nm = list(lp.col_names_); integ = [int(v) for v in lp.integrality_]; nms = set(nm)
        x = np.array([v.get(c, 0.0) for c in nm]); I = [j for j in range(n) if integ and integ[j] != 0]
        lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_)
        r["miss"] = int(sum(c not in nms for c in v)); r["sol_obj"] = float(np.array(lp.col_cost_) @ x + lp.offset_)
        xi = np.round(x[I]); r["intdev"] = float(np.max(np.abs(x[I] - xi), initial=0)); r["bnd"] = float(np.max(np.maximum(lo[I] - xi, xi - up[I]), initial=0))
        semi = any(integ[j] not in (0, 1) for j in I); r["semi"] = semi
        k = np.array(I, dtype=np.int32); h.changeColsIntegrality(len(k), k, np.array([highspy.HighsVarType.kContinuous] * len(k)))
        h.changeColsBounds(len(k), k, xi, xi); h.run()
        st = str(h.getModelStatus()).split(".")[-1]
        if st == "kInfeasible" and v: h.setOptionValue("primal_feasibility_tolerance", 1e-6); h.clearSolver(); h.run(); st = str(h.getModelStatus()).split(".")[-1]; r["loose"] = 1
        r["lp"] = st
        if st == "kOptimal":
            y = np.array(h.getSolution().col_value); y[I] = xi; r["obj"] = h.getInfo().objective_function_value
            r["sense"] = int(lp.sense_); r["x"] = {nm[j]: float(y[j]) for j in range(n) if y[j] != 0}
            s = r["solu"]; r["best"] = bool(s and abs(r["obj"] - s[1]) <= 1e-6 * max(1, abs(s[1]))); r["ok"] = not semi  # 最適でなくても、その目的以下の点が残るかは同じに見られる
    except Exception as e:
        r["err"] = repr(e)[:200]
    out.write_text(json.dumps(r))


if __name__ == "__main__":
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 4) as ex: list(ex.map(one, PS))
    R = [json.load(open(W / "sol" / f"{p}.json")) for p in PS]
    print("問題", len(R), "使える", sum(r["ok"] for r in R))
    for r in R:
        if not r["ok"]: print({k: v for k, v in r.items() if k != "x"})
