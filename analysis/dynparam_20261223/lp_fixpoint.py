"""FIXPOINT_RELTOL を 1e-9 にしたときの LP だけの求解への影響: Netlib 93 問 (scripts/setup_netlib_data.py で取る) を 1e-3 と 1e-9 で交互に解き、
状態・目的値・反復数と、秒 (3 回の最小) を比べる。直列、OPENBLAS_NUM_THREADS=1。python3 lp_fixpoint.py [出力]"""
import json, math, os, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
W = r"""
import json, sys, time
sys.path.insert(0, sys.argv[2])
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
t = []
for _ in range(3):
    m = bh._read_our_model(Path(sys.argv[1]))[0]
    t0 = time.perf_counter(); r = m.solve(lp_solver=None); t.append(time.perf_counter() - t0)
o = {"t": min(t), "status": r["status"], "obj": r["objective"]}
for k in ("iterations", "simplex_iterations", "lp_iterations"):
    try: o["it"] = r[k]
    except Exception: pass
print(json.dumps(o))
"""
out = open(sys.argv[1], "w") if len(sys.argv) > 1 else None
rows = []
for i, p in enumerate(sorted((R / ".netlib_cache/mps").iterdir())):
    q = {}
    for v in (("1e-3", "1e-9") if i % 2 else ("1e-9", "1e-3")):
        e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        e |= {"ENOMOTO_T_FIXPOINT_RELTOL": v, "OPENBLAS_NUM_THREADS": "1"}
        try:
            c = subprocess.run([sys.executable, "-c", W, str(p), str(R / "python")], capture_output=True, text=True, env=e, timeout=600)
            q[v] = json.loads(c.stdout.splitlines()[-1])
        except Exception as x: q[v] = {"t": 600, "status": "err " + repr(x)[:80], "obj": None}
    rows.append((p.stem, q["1e-3"], q["1e-9"]))
    if out: out.write(json.dumps(rows[-1]) + "\n"); out.flush()
bad = [r for r in rows if r[1]["status"] != r[2]["status"] or r[1]["obj"] is None or abs(r[1]["obj"] - r[2]["obj"]) > 1e-6 * max(1, abs(r[1]["obj"]))]
print("問題", len(rows), "食い違い", bad)
print("反復数・目的値 (全桁) が同じ", sum(r[1].get("it") == r[2].get("it") and r[1]["obj"] == r[2]["obj"] for r in rows), "反復の欄", rows[0][1].get("it"))
l = [math.log(r[2]["t"] / r[1]["t"]) for r in rows]
print("秒の比 (幾何平均) 全部 %.4f" % math.exp(sum(l) / len(l)), " 0.05 秒以上", *(lambda z: (len(z), "%.4f" % math.exp(sum(z) / max(1, len(z)))))([a for a, r in zip(l, rows) if r[1]["t"] >= .05]))
for r in rows:
    if r[1].get("it") != r[2].get("it") or r[1]["obj"] != r[2]["obj"]: print("変わった", r)
