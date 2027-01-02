"""遅い・負けた問題の段ごとの秒: python3 stage.py。印は HiGHS の最小 (測った腕の中) より 1.3 倍以上遅い、または解けなかったもの"""
import io, contextlib, json
with contextlib.redirect_stdout(io.StringIO()):
    from sum import *
for k in sorted(D):
    r = D[k]
    if "our" not in r or "hi" not in r: continue
    o = t(r["our"]); b = min(t(r[a]) for a in ("hi", "ipx", "hipo") if a in r)
    if ok(r["our"]) and (o < 5 or (o + 1) / (b + 1) < 1.3): continue
    keep = ("presolve_end", "xo_ipm_start", "xo_ipm_iters", "ipm_end", "basis_end", "simplex_end")
    ex = [(a, v) for a, v in r["our"].get("ev", [])]
    print(*k, f"当方 {o:.0f}{'' if ok(r['our']) else '*'}", *(f"{a} {t(r[a]):.0f}{'' if ok(r[a]) else '*'}" for a in ("hi", "ipx", "hipo") if a in r), "|", " ".join(f"{a}={v:.0f}" if isinstance(v, (int, float)) else f"{a}={v}" for a, v in ex)[-420:])
