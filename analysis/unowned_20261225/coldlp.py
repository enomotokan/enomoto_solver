"""サブ MIP の根の LP・再スタート後の根の LP の解き直しの量を、ログの「basis nb diag」の行から問題ごとに数える。
python coldlp.py <ログの glob> ...  (同じ問題は種・腕の平均。1T の既定の腕だけを渡すこと)"""
import glob, gzip, re, sys
from collections import defaultdict
from pathlib import Path
NAMES = sorted((p.stem for p in (Path(__file__).resolve().parents[2] / ".miplib_cache").glob("*.mps")), key=len, reverse=True)
P = re.compile(r"basis nb diag: .*?submip (\d+) lps (\d+) iters .*?LP\) ([\d.]+)s.*?restart (\d+) lps (\d+) iters .*?LP\) ([\d.]+)s, main (\d+) lps (\d+) iters .*?LP\) ([\d.]+)s")
A = defaultdict(list)
for g in sys.argv[1:]:
    for f in glob.glob(g):
        T = gzip.open(f, "rt", errors="replace").read(); m = P.findall(T)
        if not m: continue
        r = re.findall(r"solve(?:_mip ends| returned \S+ after) ([\d.]+)s", T); un = re.findall(r"root LP basis from before the restart: (\d+) of (\d+) rows matched(; not used)?", T)
        b = f.split("/")[-1]; n = next((q for q in NAMES if q in b), b)
        v = [float(x) for x in m[-1]]
        tl = sum(1 for l in T.splitlines() if "  sub-MIP:" in l and "TimeLimit, nodes 0," in l and "bound -inf" in l)
        A[n].append(v + [float(r[-1]) if r else 0.0, sum(bool(u[2]) for u in un), len(un), tl])
print("| 問題 | 回 | サブMIPの根 本・反復/本・秒 | 根の LP 未完で終わったサブMIP | 再スタート後の根 本・反復/本・秒 | 基底を捨てた/引いた | 最初の根 反復・秒 | 全体 秒 | 解き直しの割合 |\n|" + "---|" * 9)
rows = []
for n, L in A.items():
    k = len(L); a = [sum(c) / k for c in zip(*L)]
    rows.append(((a[2] + a[5]) / max(a[9], 1e-9), n, k, a))
for s, n, k, a in sorted(rows, reverse=True):
    print(f"| {n} | {k} | {a[0]:.1f}・{a[1]/max(a[0],1e-9):.0f}・{a[2]:.2f} | {a[12]:.1f} | {a[3]:.1f}・{a[4]/max(a[3],1e-9):.0f}・{a[5]:.2f} | {a[10]:.1f}/{a[11]:.1f} | {a[7]:.0f}・{a[8]:.2f} | {a[9]:.1f} | {100*s:.1f}% |")
