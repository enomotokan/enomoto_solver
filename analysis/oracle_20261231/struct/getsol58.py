"""対照 P58 の最適解: python3 getsol58.py <置く所>。../getsol.py と同じ取り方 (値の並びを <置く所>/<問題>.txt に)。"""
import json, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor as TP
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parents[1]; S = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(A / "proofcmp_20261222")); sys.path.insert(0, str(A.parent / "scripts"))
import sol, run_miplib_benchmark as rb
sol.D = S; P = json.load(open(A / "lcggain_20261208" / "p58.json")); P = P if isinstance(P, list) else P.get("p58") or list(P); P = [x if isinstance(x, str) else x["problem"] for x in P]; U = "https://miplib.zib.de/"
def dl(p):
    if (S / f"{p}.txt").exists(): return p, []
    try:
        h = urllib.request.urlopen(U + f"instance_details_{p}.html", timeout=60).read().decode("utf-8", "replace"); L = sorted({int(n) for n in re.findall(rf"downloads/solutions/{re.escape(p)}/(\d+)/", h)}) or [1]
        return p, [urllib.request.urlopen(U + f"downloads/solutions/{p}/{n}/{p}.sol.gz", timeout=60).read() for n in L]
    except Exception as e: return p, repr(e)
for p, L in TP(8).map(dl, P):
    if isinstance(L, str): print(p, "失敗", L); continue
    best = None
    for b in L:
        try: rb.fetch(p, A.parent / ".miplib_cache"); (S / "sol" / f"{p}.sol.gz").write_bytes(b); x, o, rv, iv, bv = sol.dense(p)
        except Exception as e: print(p, "読めない", repr(e)[:80]); continue
        k = max(rv, iv, bv) > 1e-5; best = (k, o, x) if best is None or not k else best  # 番号の大きい物を取る
    if best: (S / f"{p}.txt").write_text("\n".join(repr(float(v)) for v in best[2]) + "\n")
print("ある", sum((S / f"{p}.txt").exists() for p in P))
