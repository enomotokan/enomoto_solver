"""out/<問題>_chains.json から、LP (src/simplex/) の標本を呼んだ MIP 側の文脈で数える。python3 ctx.py 問題 [上位]
文脈 = 鎖の src/mip/ の関数のうち lp_api.rs・lp.rs・domain.rs 以外で一番内側のもの。鎖に src/mip/ が無ければ一番外の src/ の関数"""
import collections, json, sys
d = json.load(open(f"/home/user/perf_w2/{sys.argv[1]}_chains.json")); N = int(sys.argv[2]) if len(sys.argv) > 2 else 30
tot = d["total"]; ctx = collections.Counter(); outer = collections.Counter()
SKIP = ("src/mip/lp_api.rs", "src/mip/lp.rs")
for fs, n in d["chains"]:
    if not fs: ctx[("(src なし)", "")] += n; continue
    m = [f for f in fs if f[0].startswith("src/mip/") and not f[0].startswith(SKIP)]
    k = tuple(m[0]) if m else ("外: " + fs[-1][0], fs[-1][1])
    ctx[k] += n
    if not m: outer[tuple(fs[-1])] += n
for (f, g), n in ctx.most_common(N): print(f"{100*n/tot:5.1f}% {f:40} {g}")
print("-- src/mip/ の無い鎖の一番外")
for (f, g), n in outer.most_common(8): print(f"{100*n/tot:5.1f}% {f:40} {g}")
