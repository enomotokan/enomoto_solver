"""DFPROBE (ENOMOTO_MIP_DFPROBE) の専用の fuzz (HEAD5 の依頼、2026-12-28)。
同値の対が多い小さな問題 (最適解が多数ある形) を作り、既定・DFPROBE・HiGHS の最適値を比べ、DFPROBE の解が元の問題で実行可能かを確かめる。

形 (mod011 を小さくしたもの、6 割は下の「2 段の道」): 施設 F 個に 2 値の列の組 (x_f, x'_f) (費用が同じか近い)。施設の組ごとに「どれか 1 つまで」の行 (GUB)。
流れ y_{f,k} ≥ 0 (k = 客) に容量の行 Σ_k y_{f,k} ≤ U_f x_f と Σ_k y'_{f,k} ≤ U_f x'_f、客ごとの需要の行 Σ_f (y_{f,k} + y'_{f,k}) = d_k。
費用は x の固定費と y の運び賃。x と x' が同じ働きをするので、最適解は多数ある。

使い方: python3 fuzz_dfprobe.py 回数 [種の始め] (リポジトリの根から。ソルバーは本体の作業木の python/ を読む)
"""
import json, os, random, subprocess, sys, tempfile
from pathlib import Path
import highspy

ROOT = Path(__file__).resolve().parents[3]


def gen(seed):
    r = random.Random(seed)
    F = r.randint(3, 7); K = r.randint(2, 5); G = r.randint(1, 3)
    same = r.random() < 0.7
    fc = [r.randint(5, 50) for _ in range(F)]
    fc2 = [c if same else c + r.choice([-1, 0, 1]) for c in fc]
    U = [r.randint(5, 20) for _ in range(F)]
    d = [r.randint(1, 8) for _ in range(K)]
    tc = [[r.randint(1, 9) for _ in range(K)] for _ in range(F)]
    grp = [r.randrange(G) for _ in range(F)]
    cols = []  # (名前, 費用, 下限, 上限, 整数か)
    for f in range(F):
        cols.append((f"x{f}", fc[f], 0, 1, True)); cols.append((f"z{f}", fc2[f], 0, 1, True))
    for f in range(F):
        for k in range(K):
            cols.append((f"y{f}_{k}", tc[f][k], 0, None, False)); cols.append((f"w{f}_{k}", tc[f][k], 0, None, False))
    rows = []  # (名前, 型, {列: 係数}, 右辺)
    for g in range(G):
        mem = [f for f in range(F) if grp[f] == g]
        if len(mem) >= 2:
            rows.append((f"g{g}", "L", {**{f"x{f}": 1 for f in mem}, **{f"z{f}": 1 for f in mem}}, max(1, len(mem) - 1)))
    for f in range(F):
        rows.append((f"cx{f}", "L", {**{f"y{f}_{k}": 1 for k in range(K)}, f"x{f}": -U[f]}, 0))
        rows.append((f"cz{f}", "L", {**{f"w{f}_{k}": 1 for k in range(K)}, f"z{f}": -U[f]}, 0))
    chain = r.random() < 0.6
    if chain:
        # 2 段の道: y_{f,k} は x_f の段、w_{f,k} は z_f の段を通る同じ流れ (y = w)。需要は w で満たす。x_f と z_f は最適な解の 1 つで同じ値
        for f in range(F):
            for k in range(K):
                rows.append((f"p{f}_{k}", "E", {f"y{f}_{k}": 1, f"w{f}_{k}": -1}, 0))
        for k in range(K):
            rows.append((f"d{k}", "E", {f"w{f}_{k}": 1 for f in range(F)}, d[k]))
    else:
        for k in range(K):
            rows.append((f"d{k}", "E", {**{f"y{f}_{k}": 1 for f in range(F)}, **{f"w{f}_{k}": 1 for f in range(F)}}, d[k]))
    return cols, rows


def write_mps(path, cols, rows):
    by_col = {c[0]: [] for c in cols}
    for rn, _, coef, _ in rows:
        for c, a in coef.items():
            by_col[c].append((rn, a))
    L = ["NAME fz", "ROWS", " N obj"] + [f" {t} {rn}" for rn, t, _, _ in rows] + ["COLUMNS"]
    inint = False
    for name, c, lo, up, integ in cols:
        if integ != inint:
            L.append(f"    M{len(L)} 'MARKER' '{'INTORG' if integ else 'INTEND'}'"); inint = integ
        L.append(f"    {name} obj {c}")
        for rn, a in by_col[name]:
            L.append(f"    {name} {rn} {a}")
    if inint:
        L.append(f"    M{len(L)} 'MARKER' 'INTEND'")
    L += ["RHS"] + [f"    RHS {rn} {b}" for rn, _, _, b in rows if b != 0] + ["BOUNDS"]
    for name, c, lo, up, integ in cols:
        if integ:
            L.append(f" BV BND {name}")
    L.append("ENDATA")
    Path(path).write_text("\n".join(L) + "\n")


def ours(mps, env_extra):
    code = ("import json,sys;from pathlib import Path;from enomoto_solver import benchmark_highs as bh;"
            "m,_,_,_=bh._read_our_model(Path(sys.argv[1]));q=m.solve(None,False,20.0,0.0,None,1);"
            "print(json.dumps({'status':q['status'],'obj':q['objective'],'x':list(q.get('x') or q.get('solution') or [])}))")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(env_extra); env["PYTHONPATH"] = str(ROOT / "python"); env["OPENBLAS_NUM_THREADS"] = "1"
    out = subprocess.run([sys.executable, "-c", code, str(mps)], capture_output=True, text=True, env=env, cwd="/")
    line = [l for l in out.stdout.splitlines() if l.startswith("{")]
    return json.loads(line[-1]) if line else {"status": "crash", "err": out.stderr[-300:]}


def highs(mps):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.readModel(str(mps)); h.run()
    s = h.modelStatusToString(h.getModelStatus())
    return s, h.getInfo().objective_function_value


def main():
    n = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        for s in range(s0, s0 + n):
            cols, rows = gen(s); f = Path(td) / f"fz{s}.mps"; write_mps(f, cols, rows)
            hs, ho = highs(f)
            a = ours(f, {}); b = ours(f, {"ENOMOTO_MIP_DFPROBE": "1", "ENOMOTO_MIP_LOG": "1"})
            def same(r):
                if hs != "Optimal":
                    return r["status"] in ("infeasible", "Infeasible")
                return r["status"] == "optimal" and r["obj"] is not None and abs(r["obj"] - ho) <= 1e-6 * (1 + abs(ho))
            ok = same(a) and same(b)
            if not ok:
                bad += 1; (ROOT / "analysis/lbgap3_20261228/fuzz_bad").mkdir(exist_ok=True); write_mps(ROOT / f"analysis/lbgap3_20261228/fuzz_bad/fz{s}.mps", cols, rows)
            print(json.dumps({"seed": s, "highs": [hs, ho], "def": [a["status"], a.get("obj")], "dfprobe": [b["status"], b.get("obj")], "ok": ok}), flush=True)
    print(f"bad {bad} of {n}")


if __name__ == "__main__":
    main()
