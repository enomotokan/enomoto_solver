"""MEMLP 段 1: ENOMOTO_MIP_XPROF の区間計時から、LP 1 本ごとの準備と後始末の割合を出す。
python3 analysis/memlp_20261224/xprof_ana.py res_xprof_big.jsonl [res_xprof_p58.jsonl ...]  (ログは dynparam_20261223/logs)
- 準備: 主ループの前の列・行の表の作り (outside = nb_hint など呼び出しの側、s_*・setup1・w_d)。s_rest (DSE の重みの作り直しなどを含む) と
  分解 (w_lu・setup_lu) は手間の本体なので別に出す。
- 打ち切り検査 bound (lower_bound_from_basis、主ループの中で全部の列と非零を走査) は求解ごとの準備ではないので別に出す。
- 後始末: finish・pol_*・polish・duals・impl_drop・wrapper・after (polish はピボットの反復も含む)。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
PRE = "outside s_cost s_delta s_cache s_crash s_warm setup1 w_d s_alloc s_price s_pre_xb s_xb s_fresh_d".split()
POST = "finish pol_cost pol_d pol_xb polish duals impl_drop wrapper after".split()
LUW = "w_lu setup_lu".split(); MAIN = "main main_ext main_inf main_lim".split()
rows = []
for f in sys.argv[1:]:
    for r in map(json.loads, open(D / f)):
        p = r["problem"]; t = (r["result"].get("time") or 0) * 1e3
        lg = gzip.open(L / f"{r['tag']}_{p}_s{r['seed']}_ours.log.gz", "rt", errors="replace").read()
        x = {}
        for m in re.finditer(r"^XPROFW? (\S+) +([\d.]+) ms", lg, re.M): x[m[1]] = x.get(m[1], 0) + float(m[2])
        g = lambda ks: sum(x.get(k, 0) for k in ks)
        dc = r.get("dyncount") or {}
        n = next((dc[k] for k in ("lp_solves",) if k in dc), None)
        rows.append((p, t, g(PRE), g(POST), g(LUW), x.get("s_rest", 0), g(MAIN), x, n, x.get("bound", 0)))
print("| 問題 | 秒 | LP 本数 | 準備 % | 後始末 % | 準備+後始末 % | 分解 % | s_rest % | 主ループ % | bound % | 1 本の準備+後始末 ms | 準備+後始末の大きい順 (%) |\n|" + "---|" * 12)
for p, t, a, b, c, d, e, x, n, bd in sorted(rows, key=lambda r: -(r[2] + r[3]) / max(r[1], 1)):
    q = lambda v: f"{100 * v / max(t, 1):.1f}"
    top = sorted(((x.get(k, 0), k) for k in PRE + POST), reverse=True)[:5]
    print(f"| {p} | {t / 1e3:.1f} | {n if n is not None else '-'} | {q(a)} | {q(b)} | {q(a + b)} | {q(c)} | {q(d)} | {q(e)} | {q(bd)} | {(a + b) / n:.3f} | " .replace("nan", "-") if n else f"| {p} | {t / 1e3:.1f} | - | {q(a)} | {q(b)} | {q(a + b)} | {q(c)} | {q(d)} | {q(e)} | {q(bd)} | - | ", end="")
    print(" ".join(f"{k} {q(v)}" for v, k in top) + " |")
T = sum(r[1] for r in rows)
for nm, i in (("準備", 2), ("後始末", 3), ("分解", 4), ("s_rest", 5), ("主ループ", 6), ("bound", 9)): print(f"{nm}: 全問の秒の和の {100 * sum(r[i] for r in rows) / T:.2f}%、問題ごとの割合の平均 {sum(100 * r[i] / max(r[1], 1) for r in rows) / len(rows):.2f}%")
A = {}
for r in rows:
    for k in PRE + POST: A[k] = A.get(k, 0) + r[7].get(k, 0)
print("場所ごと (秒の和の %):", " ".join(f"{k} {100 * v / T:.2f}" for k, v in sorted(A.items(), key=lambda z: -z[1])))
