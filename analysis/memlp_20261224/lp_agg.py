"""prof.py の出力 (out/*_<スレッド>t.json) から LP (src/simplex/) の行だけをまとめる。python3 lp_agg.py <スレッド> [関数の数] [行の数]
割合は全標本に対する %。標本 1000 以上の問題だけ。種類は確保・写し・0 埋めも LP の行から呼ばれた分を含む。"""
import collections, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent / "out"; TH = sys.argv[1]
NF = int(sys.argv[2]) if len(sys.argv) > 2 else 40; NL = int(sys.argv[3]) if len(sys.argv) > 3 else 80
fun, line, kinds, tot = (collections.defaultdict(dict) for _ in range(4))
P = []
for f in sorted(D.glob(f"*_{TH}t.json")):
    d = json.load(open(f)); p = f.stem[: -len(f"_{TH}t")]; t = d["total"]
    if t < 1000: continue
    P.append(p)
    for k, s, sub, loc, fn, n in d["rows"]:
        if not loc.startswith("src/simplex"): continue
        x = 100 * n / t; fn = fn.split("::")[-1] if "{closure" not in fn else fn[-60:]
        for T, key in ((fun, (loc.split(":")[0], fn)), (line, (loc, fn, k)), (kinds, k), (tot, "LP")): T[key][p] = T[key].get(p, 0) + x
N = len(P); print("問題", N)
def show(T, n):
    for key, v in sorted(T.items(), key=lambda x: -(sum(x[1].values()) / N + max(x[1].values()) / 8))[:n]:
        print(f"{sum(v.values())/N:5.2f} 最大 {max(v.values()):5.1f} {' '.join(key) if isinstance(key, tuple) else key} | " + " ".join(f"{p} {x:.1f}" for p, x in sorted(v.items(), key=lambda x: -x[1])[:3]))
show(tot, 1); show(kinds, 9); print("\n== 関数"); show(fun, NF); print("\n== 行"); show(line, NL)
