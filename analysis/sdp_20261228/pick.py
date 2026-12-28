"""段 1: SDP の下界を試す問題を挙げる。rel240g の 4T・元の並びで ENOMOTO が 600 秒で解けなかった問題のうち、HiGHS の前処理の後に、
0-1 列だけで係数が全部そろった集合詰め込み・分割・被覆の行が半分を越えるもの。隙間の大きい順。問題は .miplib_cache (なければ「なし」)。"""
import concurrent.futures as cf, glob, json, subprocess, sys
from pathlib import Path
import highspy, numpy as np
D = Path(__file__).resolve().parent; WT = D.parents[1]; R = {}
for f in sorted(glob.glob(str(WT / "analysis/rel240g_20261228/res*s?.jsonl"))):
    for r in map(json.loads, open(f)):
        if r["solver"] == "ours" and r["th"] == 4 and r["perm"] == 0 and r["gap"] == 1e-4 and (r["problem"] not in R or "fix" in f):
            R[r["problem"]] = r
T = {p: r for p, r in R.items() if r["status"] == "time_limit"}


def one(p):
    r = T[p]
    e = dict(problem=p, bound=r["bound"], obj=r["objective"])
    f = WT / ".miplib_cache" / f"{p}.mps"
    if not f.exists():
        return dict(e, note="なし")
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", 60.0); h.setOptionValue("threads", 1)
    h.readModel(str(f)); st = h.presolve(); lp = h.getPresolvedLp()
    n, m = lp.num_col_, lp.num_row_
    if m == 0:
        return dict(e, note=str(st))
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); it = np.array([str(t).endswith("kInteger") for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    b = it & (lo == 0) & (up == 1)
    A = lp.a_matrix_; s, ix, v = np.array(A.start_), np.array(A.index_), np.array(A.value_)
    if A.format_ == highspy.MatrixFormat.kColwise:
        co = np.repeat(np.arange(n), np.diff(s)); ro = ix
    else:
        ro = np.repeat(np.arange(m), np.diff(s)); co = ix
    k = dict(pack=0, part=0, cover=0, card=0); bad = np.zeros(m, bool); mn = np.full(m, np.inf); mx = np.full(m, -np.inf); q = np.zeros(m)
    np.logical_or.at(bad, ro, ~b[co]); np.minimum.at(mn, ro, v); np.maximum.at(mx, ro, v)
    ne = np.zeros(m); np.add.at(ne, ro, v < 0); np.add.at(q, ro, np.abs(v))
    L, U = np.array(lp.row_lower_), np.array(lp.row_upper_); a = np.maximum(abs(mn), abs(mx)); same = ~bad & (np.minimum(abs(mn), abs(mx)) == a)
    cnt = np.bincount(ro, minlength=m); same &= abs(q - a * cnt) < 1e-9
    # 負の係数の列は補数にとって数える
    l2, u2 = np.ceil(L / a + ne - 1e-9), np.floor(U / a + ne + 1e-9)
    k["part"] = int((same & (l2 == 1) & (u2 == 1)).sum()); k["pack"] = int((same & (l2 <= 0) & (u2 == 1)).sum())
    k["cover"] = int((same & (l2 == 1) & (u2 >= cnt)).sum()); k["card"] = int((same & ((l2 > 1) | ((u2 > 1) & (u2 < cnt)))).sum())
    return dict(e, n=n, m=m, bin=int(b.sum()), nnz=len(v), **k, share=round((k["pack"] + k["part"] + k["cover"]) / m, 3))


if len(sys.argv) > 1:
    print(json.dumps(one(sys.argv[1]), ensure_ascii=False)); sys.exit()


def sub(p):
    try:
        return json.loads(subprocess.run([sys.executable, __file__, p], capture_output=True, text=True, timeout=100).stdout)
    except Exception as ex:  # noqa: BLE001
        return dict(problem=p, bound=T[p]["bound"], obj=T[p]["objective"], note=type(ex).__name__)


with cf.ThreadPoolExecutor(4) as ex:
    out = list(ex.map(sub, sorted(T)))
(D / "pick.jsonl").write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in out))
print("未解決", len(T), "ファイルなし", sum("n" not in o for o in out))
g = lambda o: abs(o["obj"] - o["bound"]) / max(abs(o["obj"]), abs(o["bound"]), 1e-9) if o["obj"] is not None and o["bound"] is not None else 9
for o in sorted((o for o in out if o.get("share", 0) > 0.5), key=g, reverse=True):
    print(f"{o['problem']:28s} 隙間 {g(o):.3f} 下界 {o['bound']} 上限 {o['obj']} n {o['n']} (01 {o['bin']}) m {o['m']} 詰 {o['pack']} 分 {o['part']} 被 {o['cover']} 数 {o['card']} 割合 {o['share']}")
print("なし・時間切れ:", *[(o["problem"], o["note"]) for o in out if "n" not in o])
