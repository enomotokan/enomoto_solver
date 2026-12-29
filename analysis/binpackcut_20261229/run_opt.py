"""既知の最適値 (最小化の形)"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
S = {k: v.get("value") for k, v in json.loads((D.parent / "rel240c_20261204/solu.json").read_text()).items()}
for l in (WT / "scripts/miplib2017-v31.solu").read_text().splitlines():
    t = l.split()
    if len(t) == 3 and t[0] in ("=opt=", "=best=") and S.get(t[1]) is None: S[t[1]] = float(t[2])
def opt(n):
    """既知の最適値を最小化の形で (OBJSENSE が MAX なら符号を返す)"""
    v = S.get(n); h = (WT / ".miplib_cache" / f"{n}.mps").open(errors="replace").read(20000).upper().split("ROWS")[0]
    return None if v is None else -v if "MAX" in h.split("OBJSENSE")[-1] and "OBJSENSE" in h else v
def strict(n):
    """最適値より良い解だけに限る値: 目的の係数がみな整数 (整数列だけ) と分かる印に、最適値が整数なら 1 引き、そうでなければ相対 1e-4 引く"""
    v = opt(n)
    return None if v is None else v - 1 if abs(v - round(v)) < 1e-9 and n in INTOBJ else v - 1e-4 * abs(v)
INTOBJ = set(json.loads((D / "intobj.json").read_text())) if (D / "intobj.json").exists() else set()
