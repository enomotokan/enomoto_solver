"""係数が ±1 でないために extend_clique_rows がクリーク行と見ていない行の数え。
使い方: python3 scaled.py 出力.jsonl 並列の数 秒の上限 問題... (@bench @p58 @coll も)。続きから回る
前処理 (クリーク行の拡張の後) の問題を ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2 で書き出し、0-1 列だけ・片側・係数の大きさが全部同じ (≠ 1) で、
割ると「文字の和 <= 1」になる行を数える。nlen2 = そのうち 2 列、dom = ほかの (±1 の) クリーク行に文字が全部含まれる = 消せる行"""
import json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]
def count(f):
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f)
    l = h.getLp(); A = l.a_matrix_
    lo, up, cl, cu = list(l.row_lower_), list(l.row_upper_), list(l.col_lower_), list(l.col_upper_)
    it = [str(t).endswith("kInteger") for t in l.integrality_] or [False] * l.num_col_
    s, i, v = list(A.start_), list(A.index_), list(A.value_)
    rows = [[] for _ in lo]
    for j in range(l.num_col_):
        for k in range(s[j], s[j + 1]):
            rows[i[k]].append((j, v[k]))
    b01 = [it[j] and cl[j] == 0 and cu[j] == 1 for j in range(l.num_col_)]
    unit, scaled, other2 = [], [], 0
    for r, a in enumerate(rows):
        if len(a) < 2 or not all(b01[j] for j, _ in a) or (lo[r] > -1e29) == (up[r] < 1e29):
            continue
        sg, b = (1, up[r]) if up[r] < 1e29 else (-1, -lo[r])
        c = abs(a[0][1])
        if any(abs(abs(x) - c) > 1e-9 * c for _, x in a):
            if len(a) == 2:
                bad = sum(sg * (a[0][1] * p + a[1][1] * q) > b + 1e-6 for p in (0, 1) for q in (0, 1))
                other2 += bad == 1
            continue
        k = (b + 1e-6) / c + sum(sg * x < 0 for _, x in a)
        if not 1 - 1e-9 <= k < 2:
            continue
        lits = frozenset((j, sg * x > 0) for j, x in a)
        (unit if abs(c - 1) <= 1e-12 and abs(k - 1) < 1e-5 else scaled).append(lits)
    by = {}
    for q, x in enumerate(unit):
        for t in x:
            by.setdefault(t, []).append(q)
    dom = sum(any(x <= unit[q] for q in by.get(min(x, key=lambda t: len(by.get(t, ()))), ())) for x in scaled)
    return {"m": len(rows), "unit": len(unit), "scaled": len(scaled), "nlen2": sum(len(x) == 2 for x in scaled), "dom": dom, "other2": other2}
if sys.argv[1] == "--file":
    print("C " + json.dumps(count(sys.argv[2])))
    sys.exit()
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
out, par, lim = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
sets = json.load(open(R / "analysis/pairrow_20261225/sets.json"))
probs = [p for a in sys.argv[4:] for p in (sets[a[1:]] if a[0] == "@" else [a])]
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
def one(p):
    r, t = {"p": p}, time.time()
    with tempfile.TemporaryDirectory() as d:
        f = d + "/a.mps"
        try:
            mps = rb.fetch(p, R / ".miplib_cache")
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(R / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_VIAGG="start", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f)
            try:
                subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/one.py"), str(mps), str(lim)], env=env, cwd=R, capture_output=True, timeout=lim + 300)
            except subprocess.TimeoutExpired:
                r["timeout"] = True
            if os.path.exists(f):
                q = subprocess.run([sys.executable, __file__, "--file", f], capture_output=True, text=True, timeout=900)
                c = [l for l in q.stdout.splitlines() if l.startswith("C ")]
                r.update(json.loads(c[0][2:]) if c else {"err": q.stderr[-200:]})
        except Exception as e:
            r["err"] = repr(e)[:200]
    r["wall"] = round(time.time() - t, 1)
    with open(out, "a") as g:
        g.write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex:
    list(ex.map(one, [p for p in dict.fromkeys(probs) if p not in done]))
