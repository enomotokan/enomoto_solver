"""prof.py の出力をまとめる。python3 agg.py <スレッド> [札] [上位] → 種類 × 問題の表と、自前の行 (関数) ごとの上位。
自前の行の割合は、LP (src/simplex/)・前処理 (src/mip/pre*、src/presolve*) を除いた「木の側」を対象に、最大の問題と平均で並べる。"""
import collections, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent / "out"
TH = sys.argv[1]; TAG = sys.argv[2] if len(sys.argv) > 2 else ""; TOP = int(sys.argv[3]) if len(sys.argv) > 3 else 60
F = sorted(D.glob(f"{TAG}*_{TH}t.json"))
line, fun = collections.defaultdict(dict), collections.defaultdict(dict); kt = collections.defaultdict(dict)
for f in F:
    d = json.load(open(f)); p = f.stem[len(TAG):-len(f"_{TH}t")]; t = d["total"]
    if t < 1000: continue
    for k, s, sub, loc, fn, n in d["rows"]:
        kt[k][p] = kt[k].get(p, 0) + 100 * n / t
        if loc.startswith("src/simplex/") or loc.startswith("src/presolve") or loc.startswith("(外)"): continue
        for T, key in ((line, (k, loc, fn)), (fun, (k, loc.split(":")[0], fn))): T[key][p] = T[key].get(p, 0) + 100 * n / t
N = len({p for v in kt.values() for p in v})
print("問題", N)
for k, v in sorted(kt.items(), key=lambda x: -sum(x[1].values())): print(f"{k:6} 平均 {sum(v.values())/N:5.2f}  上位", " ".join(f"{p} {x:.1f}" for p, x in sorted(v.items(), key=lambda x: -x[1])[:6]))
def show(T, title, flt=lambda k: True):
    print("\n==", title)
    for key, v in sorted((x for x in T.items() if flt(x[0])), key=lambda x: -(sum(x[1].values()) / N + max(x[1].values()) / 5))[:TOP]:
        print(f"{sum(v.values())/N:5.2f} 最大 {max(v.values()):5.1f} {key[0]:5} {key[1]} [{key[2][-60:]}] " + " ".join(f"{p} {x:.1f}" for p, x in sorted(v.items(), key=lambda x: -x[1])[:3]))
show(line, "メモリの仕事 (set・copy・alloc・fault・hash) の行", lambda k: k[0] != "own")
show(fun, "関数", lambda k: k[0] == "own")
show(line, "行", lambda k: k[0] == "own")
