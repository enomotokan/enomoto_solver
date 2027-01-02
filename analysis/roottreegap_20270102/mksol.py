"""カットの正しさを見るためのデバッグ解を作る: python3 mksol.py <置き場>。MIPLIB の公開の解 (番号 1〜9 のうち目的値の一番よいもの) を列の順の値の並びに直す。→ <置き場>/<問題>.txt"""
import gzip, subprocess, sys
import highspy
from common import *
Q = Path(sys.argv[1]); Q.mkdir(exist_ok=True)
for p in B + C:
    if (Q / f"{p}.txt").exists(): continue
    best = None
    for k in range(1, 10):
        r = subprocess.run(["curl", "-sf", f"https://miplib.zib.de/downloads/solutions/{p}/{k}/{p}.sol.gz"], capture_output=True)
        if r.returncode or r.stdout[:2] != b"\x1f\x8b": break
        d = {}
        for l in gzip.decompress(r.stdout).decode().splitlines():
            t = l.split()
            if len(t) >= 2 and not l.startswith("#") and t[0] != "=obj=":
                try: d[t[0]] = float(t[1])
                except ValueError: pass
        if best is None or k > 0: L = (best or []) + [d]; best = L
    if not best: print(p, "解なし"); continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(MAIN / ".miplib_cache" / f"{p}.mps")); lp = h.getLp(); c = lp.col_cost_; N = lp.col_names_; sg = -1 if lp.sense_ == highspy.ObjSense.kMaximize else 1
    V = [[d.get(n, 0.0) for n in N] for d in best]; z = [sum(a * b for a, b in zip(c, v)) + lp.offset_ for v in V]; i = min(range(len(z)), key=lambda i: sg * z[i]); (Q / f"{p}.txt").write_text("\n".join(map(repr, V[i])) + "\n"); print(p, "番号", i + 1, "/", len(z), z[i], "最適", OPT[p], "名前の外れ", len(set(best[i]) - set(N)), flush=True)
