"""整数を固定した LP (研磨) と、求解が戻った後の後始末の秒を、ログから問題ごとに数える。
python polishlp.py <ログの glob> ...   (秒は計測したときの台のもの。割合だけを見る)"""
import glob, gzip, json, re, sys
from collections import defaultdict
from pathlib import Path
NAMES = sorted((p.stem for p in (Path(__file__).resolve().parents[2] / ".miplib_cache").glob("*.mps")), key=len, reverse=True)
A, n_all = defaultdict(list), 0
for g in sys.argv[1:]:
    for f in glob.glob(g):
        T = gzip.open(f, "rt", errors="replace").read()
        ret = re.findall(r"solve returned \S+ after [\d.]+s \(time limit [\d.]+s; ([\d.]+)s from", T)
        if not ret: continue
        tot = re.search(r'"time": ([\d.]+)', T); p = re.findall(r"POLISH_WARM: LPs (\d+).*?, ([\d.]+)s, (\d+) iters", T)
        ret = float(ret[-1]); tot = float(tot[1]) if tot else ret; b = f.split("/")[-1]; n_all += 1
        A[next((q for q in NAMES if q in b), b)].append((tot, max(tot - ret, 0.0), float(p[-1][1]) if p else 0.0, float(p[-1][2]) if p else 0.0))
rows = [(max(sum(c) for c in ([x[1] for x in L], [x[2] for x in L])) / sum(x[0] for x in L), n, L) for n, L in A.items()]
print(f"ログ {n_all} 本・{len(A)} 問\n| 問題 | 本 | 全体 平均秒 | 戻った後 秒 | 研磨 LP の計 秒 | 反復 | 割合 |\n" + "|---" * 7 + "|")
for s, n, L in sorted(rows, reverse=True)[:25]:
    a = [sum(c) / len(L) for c in zip(*L)]; print(f"| {n} | {len(L)} | {a[0]:.1f} | {a[1]:.2f} | {a[2]:.2f} | {a[3]:.0f} | {100*s:.1f}% |")
