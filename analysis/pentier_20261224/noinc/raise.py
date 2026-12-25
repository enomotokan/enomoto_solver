"""罰金の列を上げきった問題は解きやすいかの診断: python3 raise.py 分 種 [問題...] → raise.jsonl (続きから)。1T・TL 秒 (既定 300)、版は es_pen (PENTIER=0)。
腕: def = 元のまま、up = 上げきれば必ず満たされる行 (cover.py の「覆う」) を消し、その行にしか出ない罰金の列の費用を 0 にする (= 罰金の列を先に上げた形)、
zero = up の目的をすべて 0 にする (実行可能性だけ)。obj0 = 行は消さず、元の問題の目的だけ 0 にする (罰金の列を見分ける必要があるかの切り分け)。環境変数 ARMS=obj0 で腕を選ぶ (既定 def,up,zero)。first = 最初の解の秒。up・zero の解は、整数列を固定して元の問題の LP を解き、元でも成り立つかを確かめる (back)。"""
import atexit, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A = sys.argv[1:]; sys.argv[1:] = ["1"]
import cover, numpy as np, highspy
V = cover.V; D = Path(__file__).resolve().parent; WT = V.ROOT.parent / "es_pen"; O = D / "raise.jsonl"; TMP = V.FULL / "raise"; TMP.mkdir(exist_ok=True)
MIN, SEED, PS = float(A[0]), A[1], A[2:]; TL = int(os.environ.get("TL", "300"))
W = '''
import json, sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[1])); t = time.perf_counter(); r = m.solve(None, False, float(sys.argv[2]), None, None, 1)
print(json.dumps(dict(status=r["status"], objective=r["objective"], nodes=r["nodes"], time=time.perf_counter() - t, first=r.get("first_solution_time"), x=None if r["x"] is None else list(map(float, r["x"])))))
'''
def build(p, arm):
    m, _ = V.fetch(p)
    if arm == "def": return m, None
    g = {}; cover.get(p, g); h = g["h"]; n = h.getNumCol(); lp = h.getLp(); a = lp.a_matrix_; C = np.repeat(np.arange(n), np.diff(np.array(a.start_))); I = np.array(a.index_)
    
    if arm == "obj0":
        h.changeColsCost(n, np.arange(n, dtype=np.int32), np.zeros(n)); f = TMP / f"{p}_{arm}.mps"; h.writeModel(str(f)); return f, f
    left = np.bincount(C[~g["cov"][I]], minlength=n) > 0; c = np.array(lp.col_cost_); c[g["q"] & ~left] = 0
    if arm == "zero": c[:] = 0
    idx = np.arange(n, dtype=np.int32); h.changeColsCost(n, idx, c); r = np.flatnonzero(g["cov"]).astype(np.int32); h.deleteRows(len(r), r)
    f = TMP / f"{p}_{arm}.mps"; h.writeModel(str(f)); return f, f
def back(p, x):
    m, _ = V.fetch(p); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", 120.0); h.readModel(str(m)); lp = h.getLp(); n = lp.num_col_
    I = np.array([k != highspy.HighsVarType.kContinuous for k in lp.integrality_]); g = {}; cover.get(p, g); j = np.flatnonzero(I & ~g["q"]).astype(np.int32); v = np.round(np.array(x)[j])
    h.changeColsBounds(len(j), j, v, v); h.run(); i = h.getInfo(); return [str(h.getModelStatus()).split(".k")[-1], i.objective_function_value if i.primal_solution_status == 2 else None]
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow pentier raise\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_PENTIER="0", ENOMOTO_T_MIP_SEED=SEED)
    done = {(r["problem"], r["seed"], r["arm"], r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set()
    def job(p):
        for a in os.environ.get("ARMS", "def,up,zero").split(","):
            if (p, SEED, a, TL) in done or time.time() - V.T0 > MIN * 60: continue
            f, tmp = build(p, a); q = subprocess.run([sys.executable, "-c", W, str(f), str(TL)], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd="/")
            r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "x": None}); x = r.pop("x")
            r = dict(problem=p, seed=SEED, arm=a, tl=TL, rc=q.returncode, **r, back=back(p, x) if x and a != "def" else None)
            with V.LOCK: open(O, "a").write(json.dumps(r) + "\n"); print(time.strftime("%H:%M:%S"), *r.values(), flush=True)
            if tmp: tmp.unlink()
    with ThreadPoolExecutor(3) as ex: list(ex.map(job, PS))
