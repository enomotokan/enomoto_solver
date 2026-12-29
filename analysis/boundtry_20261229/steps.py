"""256 問 + 確かめ用の目的の刻みを先に計算して steps.json に置く (大きい MPS は読むだけで数十秒かかるので、計測の台本から外す)"""
import json, sys, concurrent.futures as cf
from pathlib import Path
D = Path(__file__).resolve().parent; sys.path[:0] = [str(D), str(D.parent / "binpackcut_20261229")]
from step import step
def f(n):
    try: s, w = step(n)
    except Exception as e: s, w = None, f"誤り {e!r}"
    return n, None if s is None else str(s), w
if __name__ == "__main__":
    S = json.loads((D / "sets.json").read_text()); o = D / "steps.json"; R = json.loads(o.read_text()) if o.exists() else {}
    with cf.ProcessPoolExecutor(2) as ex:
        for i, (n, s, w) in enumerate(ex.map(f, [n for k in ("pilot", "known", "rest") for n in S[k] if n not in R])):
            R[n] = [s, w]
            if i % 10 == 0: o.write_text(json.dumps(R, ensure_ascii=False, indent=0))
    o.write_text(json.dumps(R, ensure_ascii=False, indent=0)); print("済み", len(R), sum(v[0] not in (None, "0") for v in R.values()))
