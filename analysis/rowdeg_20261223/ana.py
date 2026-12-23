"""logs/rd_*.log.gz の ROWDEG の行の集計: 問題ごとに、根の終わり (最初の根、restarts 0) のカットの行の 張り付き/緩い/退化 と、退化の割合・族の内訳。
最後に族ごとの合計。python3 ana.py"""
import gzip, re, glob, collections
from pathlib import Path
D = Path(__file__).resolve().parent
END = re.compile(r"ROWDEG root end \(restarts (\d+)\): LP rows (\d+) \(model (\d+)\), total tight/slack/degenerate (\d+)/(\d+)/(\d+) \(nnz (\d+)/(\d+)/(\d+)\) \|(.*)")
FAM = re.compile(r" (\S+) (\d+)/(\d+)/(\d+)")
rows = []; fam_tot = collections.defaultdict(lambda: [0, 0, 0])
for f in sorted(glob.glob(str(D / "logs" / "rd_*_ours.log.gz"))):
    p = Path(f).name[3:-len("_s1_ours.log.gz")]
    ends = [m for m in map(END.search, gzip.open(f, "rt", errors="replace")) if m]
    if not ends:
        rows.append((p, None)); continue
    m = ends[0]
    t, s, d = int(m[4]), int(m[5]), int(m[6])
    fams = {g[1]: tuple(map(int, g.groups()[1:])) for g in FAM.finditer(m[10])}
    for k, v in fams.items():
        for c in range(3): fam_tot[k][c] += v[c]
    rows.append((p, (int(m[2]), int(m[3]), t, s, d, int(m[9]), fams, len(ends))))
print("| 問題 | LP の行 (元の行) | カットの行 張り付き / 緩い / 退化 | 退化 ÷ カットの行 | 退化の多い族 | 根の数 |")
print("|---|---|---|---|---|---|")
for p, r in sorted(rows, key=lambda x: -(x[1][4] if x[1] else -1)):
    if r is None:
        print(f"| {p} | (根のカットのループなし) | | | | |"); continue
    lp, m, t, s, d, dn, fams, ne = r
    tot = t + s + d
    top = sorted(((v[2], k) for k, v in fams.items() if v[2] > 0), reverse=True)[:2]
    print(f"| {p} | {lp} ({m}) | {t} / {s} / {d} | {d / tot:.2f} | {', '.join(f'{k} {n}' for n, k in top)} | {ne} |" if tot else f"| {p} | {lp} ({m}) | 0 | — | | {ne} |")
print("\n| 族 | 張り付き | 緩い | 退化 |\n|---|---|---|---|")
for k, v in sorted(fam_tot.items(), key=lambda kv: -kv[1][2]):
    print(f"| {k} | {v[0]} | {v[1]} | {v[2]} |")
