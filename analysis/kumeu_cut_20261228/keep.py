"""前処理が解を切るかの検査 (木は探さない): python3 keep.py 作業木 解の置き場 出力.jsonl [--exact=1] [--perms=0,1,2,3,4] [--par=4] [--tl=100] [--reorder=0] [--keep=1] [問題…]
- 解 x* (解の置き場/<問題>.sol.gz、miplib.zib.de) を持つ問題の目的を「x* からの距離」に替える: 上下限の端にある整数列だけ、下限なら +(x - lo)、上限なら +(up - x)。
  どの実行可能点でも 0 以上で、x* で 0。だから正しい縮約なら (双対の縮約・対称性・消去があっても) 前処理後の問題の最適値は 0 のまま、LP の値も 0 以下。
- 前処理後の問題を書き出して止め、その LP を HiGHS で解く。実行不能か 0 を越えれば、x* を (同じ値の解ごと) 切っている = 誤り。
- 発見法が前処理の途中で x* を見つけると、暫定値より良い解だけを残す正しい絞り込みで x* が消える (air05) ので、前処理の中の発見法は切る (ENOMOTO_MIP_PRECHAIN=0)。
- 定数項は書き出した MPS の目的の右辺に入っているので、足さない。
- 前処理が問題を解き終えたときは返った値を見る (0 でなければ誤り)。発見法が先に x* を見つけて終えた回は、切っていても 0 が返るので「解き終えた」と分けて数える。
- 目的が変わるので、元の目的のときと前処理の道は同じではない (元の目的だけで起こる誤りは見えない)。"""
import gzip, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import highspy, numpy as np
D = Path(__file__).resolve().parent; WT = D.parents[1]; C = WT / ".miplib_cache"
opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--")); a = [x for x in sys.argv[1:] if not x.startswith("--")]
SRC, SOL, O = Path(a[0]).resolve(), Path(a[1]).resolve(), Path(a[2]).resolve(); PS = a[3:]
EX, RE, TL = opt.get("exact", "1"), opt.get("reorder", "0"), int(opt.get("tl", 100)); W = SOL.parent / "work"; W.mkdir(exist_ok=True)
if not PS: PS = json.load(open(WT / "analysis/rel240g_20261228/problems.json"))["all"]
done = {(r["p"], r["q"]) for r in map(json.loads, open(O))} if O.exists() else set()
def load(mps, **kw):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    for k, v in kw.items(): h.setOptionValue(k, v)
    if h.readModel(str(mps)) == highspy.HighsStatus.kError: raise RuntimeError(f"HiGHS が読めない {mps}")
    return h
def rewrite(src, dst, sol):
    """目的を距離に替えた MPS を書く。返り値は (列の数, 目的に入れた列の数, 定数, x* の元の問題での破れ)"""
    h = load(src); lp = h.getLp(); n = lp.num_col_; names = lp.col_names_; ix = {c: j for j, c in enumerate(names)}; x = np.zeros(n)
    for l in gzip.open(sol, "rt"):
        t = l.split()
        if len(t) >= 2 and t[0] in ix: x[ix[t[0]]] = float(t[1])
    I = (np.array([int(v) for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(n)) != 0; x = np.where(I, np.round(x), x)
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); m = lp.a_matrix_; ax = np.zeros(lp.num_row_)
    np.add.at(ax, np.array(m.index_), np.array(m.value_) * np.repeat(x, np.diff(np.array(m.start_))))
    v = max(np.max(np.maximum(np.array(lp.row_lower_) - ax, ax - np.array(lp.row_upper_)), initial=0), np.max(np.maximum(lo - x, x - up), initial=0))
    c = np.where(I & (lo < up) & (x <= lo), 1, np.where(I & (lo < up) & (x >= up), -1, 0)); const = float(-(c[c > 0] @ lo[c > 0]) - c[c < 0] @ up[c < 0])
    obj = sec = None; seen = set()
    with open(src) as f, open(dst, "w") as g:
        skip = False
        for l in f:
            if l[:1] not in (" ", "\t") and l.strip():
                sec = l.split()[0]; skip = sec in ("OBJSENSE", "OBJSENSE:")
                if not skip: g.write(l)
                continue
            if skip or not l.strip() or l.startswith("*"): continue
            t = l.split()
            if sec == "ROWS" and t[0] == "N" and obj is None: obj = t[1]
            if sec == "COLUMNS" and "'MARKER'" not in l:
                if t[0] not in seen:
                    seen.add(t[0]); k = c[ix[t[0]]]; g.write(f"    {t[0]}  {obj}  {k}\n")
                for i in range(1, len(t) - 1, 2):
                    if t[i] != obj: g.write(f"    {t[0]}  {t[i]}  {t[i + 1]}\n")
                continue
            if sec == "RHS" and obj in t:
                o = len(t) % 2
                for i in range(o, len(t) - 1, 2):
                    if t[i] != obj: g.write(f"    RHS  {t[i]}  {t[i + 1]}\n")
                continue
            g.write(l)
    return n, int((c != 0).sum()), const, float(v)
def one(u):
    p, q = u; src, sol = C / f"{p}.mps", SOL / f"{p}.sol.gz"; r = dict(p=p, q=q, exact=EX, reorder=RE)
    if not src.exists() or not sol.exists(): return r | dict(s="解がない" if src.exists() else "問題がない")
    f = W / f"{p}_{q}_{EX}"; perm, mps, pre, err = (Path(f"{f}{e}") for e in (".p.mps", ".mps", ".pre.mps", ".err"))
    try:
        if q: subprocess.run([sys.executable, "-I", str(WT / "analysis/frac_20261226/permute_mps.py"), str(src), str(perm), str(q)], check=True)
        n, k, const, v = rewrite(perm if q else src, mps, sol); r |= dict(n=n, k=k, viol=v)
        if v > 1e-6: return r | dict(s="解が元の問題を破る")
        env = {k: w for k, w in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(SRC / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1",
            ENOMOTO_MIP_PRECHAIN="0", ENOMOTO_MIP_REORDER=RE, ENOMOTO_T_COEF_TIGHTEN_EXACT=EX, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(pre), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1"); t = time.time(); pre.unlink(missing_ok=True)
        with open(err, "w") as ef:
            try: z = subprocess.run([sys.executable, str(WT / "analysis/rel240g_20261228/worker.py"), "ours", str(mps), str(TL), "1", "0"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 60)
            except subprocess.TimeoutExpired: return r | dict(s="前処理が時間切れ")
        r["sec"] = round(time.time() - t, 1); tol = 1e-5
        if pre.exists():
            h = load(pre, time_limit=60.0, solve_relaxation=True); h.run(); st = h.modelStatusToString(h.getModelStatus())
            val = h.getInfo().objective_function_value + const; r |= dict(how="LP", lp=st, val=val, free=int((np.array(h.getLp().col_lower_) < np.array(h.getLp().col_upper_)).sum()))
            r["s"] = "切る" if st == "Infeasible" or st == "Optimal" and val > tol else "残る" if st == "Optimal" else "LP が決まらない"
        else:
            j = json.loads(z.stdout.splitlines()[-1]); r |= dict(how="解き終えた", st=j["status"], val=None if j["objective"] is None else j["objective"] + const)
            r["s"] = "残る" if j["status"] == "optimal" and abs(r["val"]) <= tol else "時間切れ" if j["status"] in ("time_limit", "memory_limit") else "切る"
        return r
    except Exception as e:  # noqa: BLE001
        return r | dict(s="失敗", err=repr(e)[:300])
    finally:
        perm.unlink(missing_ok=True)
        if r.get("s") != "切る": [z.unlink(missing_ok=True) for z in (mps, pre, err)]
qs = [int(v) for v in opt.get("perms", "0,1,2,3,4").split(",")]; todo = [(p, q) for q in qs for p in PS if (p, q) not in done]
with ThreadPoolExecutor(int(opt.get("par", 4))) as ex:
    for r in ex.map(one, todo):
        with open(O, "a") as g: g.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(r["p"], r["q"], r["s"], r.get("how"), r.get("lp") or r.get("st"), r.get("val"), "自由", r.get("free"), r.get("sec"), r.get("err", ""), flush=True)
print("### 済み", flush=True)
