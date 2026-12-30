"""PYTHONPATH=<当方の版> python3 check3.py 秒 点.lp ... : check2.py で解が出ない点を、当方のソルバーで (元の行だけの問題を) 解いて検査する。
解は元の行・境界・整数性を満たすかを先に見る (満たさない解では検査しない)。"""
import sys, tempfile
from pathlib import Path
import numpy as np
from analyze import model, parse_cut, read_lp
from enomoto_solver import benchmark_highs as bh
for a in sys.argv[2:]:
    f = Path(a); rd = read_lp(f); h = model(rd, rd["m"], True); t = tempfile.mkdtemp(); h.writeModel(t + "/a.mps")
    m = bh._read_our_model(Path(t + "/a.mps"))[0]; r = m.solve(None, False, float(sys.argv[1]), None, None, 1, False)
    x = r.get("x"); x = r.get("solution") if x is None else x
    if x is None: print(f.parent.name, f.stem, "解なし", {k: r.get(k) for k in ("status", "best_bound")}, sorted(r)[:40], flush=True); continue
    x = np.array(x); I = [j for j, q in enumerate(rd["t"]) if q == 1]; x[I] = np.round(x[I]); v = max(0.0, np.max(rd["lo"] - x), np.max(x - rd["up"]))
    for lo, up, ix, va in rd["rows"][:rd["m"]]: ac = va @ x[ix]; v = max(v, (lo - ac) / max(1, abs(lo)) if lo > -1e29 else 0, (ac - up) / max(1, abs(up)) if up < 1e29 else 0)
    n = bad = 0; w = {}
    for e in (".highs", ".ours"):
        g = f.with_suffix(e)
        for l in open(g) if g.exists() and v < 1e-5 else []:
            if l[0] != "K": continue
            k = parse_cut(l.split()); n += 1; d = k[6] @ x[k[5]] - k[7]
            if d > 1e-6 * max(1, abs(k[7]), np.max(np.abs(k[6]))): bad += 1; w[k[0]] = max(w.get(k[0], 0), float(d))
    print(f.parent.name, f.stem, "目的値", r.get("objective"), "下界", r.get("best_bound"), "解の違反 %.1e" % v, "検査", n, "違反", bad, w, flush=True)
