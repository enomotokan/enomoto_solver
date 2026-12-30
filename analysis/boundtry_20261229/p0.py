"""LCGBANK の事前の取り分に掛かる p0 (src/mip/hybrid.rs の `p0`) を元の問題で数える (前処理の前の値。縮んだ後とは違いうる): python3 p0.py > p0.jsonl"""
import json
from concurrent.futures import ProcessPoolExecutor as E
from pathlib import Path
from objrow import objrow
D = Path(__file__).resolve().parent; S = json.loads((D / "sets.json").read_text())
def one(n):
    f = D.parents[1] / f".miplib_cache/{n}.mps"; c, _, _ = objrow(f); sec = ""; it = False; I = set(); A = set()
    for l in open(f, errors="replace"):
        if l[0] in "*\n": continue
        if l[0] not in " \t": sec = l.split()[0]; continue
        if sec == "COLUMNS":
            t = l.split(None, 3)
            if len(t) > 2 and t[1] == "'MARKER'": it = "INTORG" in l; continue
            A.add(t[0]); it and I.add(t[0])
        elif sec == "BOUNDS":
            t = l.split()
            if t[0] in ("BV", "LI", "UI"): I.add(t[2] if len(t) > 3 or (t[0] == "BV" and len(t) == 3 and t[2] in A) else t[1])
    ca = sum(abs(float(v)) for v in c.values()); ci = sum(abs(float(v)) for k, v in c.items() if k in I); s = len(I) / len(A)
    return dict(problem=n, cols=len(A), ints=len(I), int_obj=None if ca == 0 else ci / ca, p0=s if ca == 0 or ci >= ca else s * ci / ca)
if __name__ == "__main__":
    ps = [*S["pilot"], *S["known"], *S["rest"]]
    with E(4) as ex:
        for r in ex.map(one, ps): print(json.dumps(r), flush=True)
