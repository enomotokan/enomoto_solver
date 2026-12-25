"""実行不能の証明の確かめ: python3 verify.py 問題 双対.npz [pre|orig]。
dw.py --phase1 --savepi の双対 π を 1000 倍して整数に丸め、L(π) = Σ π_i・(左右辺) − Σ_k K_k・max (Aᵀπ)x を整数の計算で出す。L > 0 なら、つなぐ行と
ブロックの整数条件を同時に満たす点はない。ブロックの最大は HiGHS と ENOMOTO の 2 つで、隙間 0 まで解く (費用が整数なので値も整数)。
orig は、前処理をしない元の問題の上で同じことをする (つなぐ行は同じ検出の名前で選び直し、双対もその上で作ったものを渡す)。"""
import json, os, sys
import numpy as np, highspy
import common as C, dw
p, npz = sys.argv[1:3]
if len(sys.argv) > 3 and sys.argv[3] == "orig":
    os.environ["DWAGG_ORIG"] = "1"
f = next(r for r in map(json.loads, open(C.HERE / "find.jsonl")) if r["problem"] == p)["best"][0]
d = dw.DW(p, 0, f["how"], False, True, len(sys.argv) <= 3); Q = d.Q  # orig ではブロックも集約しない
z = np.load(npz); assert np.array_equal(z["rows"], Q["rowidx"][d.lrows])
rl, ru = Q["rl"][d.lrows], Q["ru"][d.lrows]
isint = lambda a: np.all(a == np.round(a))
pi = np.round(1000 * z["pi"]).astype(int)
pi[(pi > 0) & ~np.isfinite(rl)] = 0; pi[(pi < 0) & ~np.isfinite(ru)] = 0
A = d.A
print("つなぐ行の係数・左右辺・列の整数性がすべて整数か", isint(A.data), isint(rl[np.isfinite(rl)]), isint(ru[np.isfinite(ru)]), bool(Q["isint"].all()), "主問題だけの列", len(d.mcols))
rhs = sum(int(a) * int(round(rl[i] if a > 0 else ru[i])) for i, a in enumerate(pi) if a)
tot = {"highs": rhs, "enomoto": rhs}
from enomoto_solver import benchmark_highs as bh
from pathlib import Path
sys.path.insert(0, str(C.HERE.parents[1] / "scripts")); import run_miplib_benchmark as b
for k, B in enumerate(d.blocks):
    o = B["AB"].T @ pi; assert isint(o); o = -o.astype(int)  # 費用は丸めなしで整数 (係数は 2 進で正確に表せる値だけ)
    h = B["h"]; nv = len(o); h.changeColsCost(nv, np.arange(nv, dtype=np.int32), o.astype(float))
    h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 0.0); h.setOptionValue("time_limit", 1e6); h.run()
    v1, l1 = h.getInfo().objective_function_value, h.getInfo().mip_dual_bound
    fn = f"/tmp/verify_{os.getpid()}_{k}.mps"; h.writeModel(fn)
    r = b._read_our_model_compat(bh, Path(fn))[0].solve(None, False, 600.0, None, None, 1); os.unlink(fn)
    g = lambda a: r.get(a) if hasattr(r, "get") else getattr(r, a, None)
    v2 = g("objective")
    if k < 3 or v1 != v2 or v1 != l1:
        print(f"ブロック {k}: K {B['K']} HiGHS {h.modelStatusToString(h.getModelStatus())} {v1} (下界 {l1}) ENOMOTO {g('status')} {v2}")
    tot["highs"] += B["K"] * int(round(v1)); tot["enomoto"] += B["K"] * int(round(v2))
print("ブロック", len(d.blocks), "個"); print("L(π) (整数) =", tot, "→ どちらも正なら実行不能")
