"""nodesep 5.21: logs/*.log.gz の最後の RANGECHK の行から、範囲の確かめ (A2) の反転と、その後の仕上げの反復が全反復の何 % かを出す。
python3 ana_rc.py [札の頭 (既定 rc_)]"""
import gzip, glob, re, sys
pre = sys.argv[1] if len(sys.argv) > 1 else "rc_"
pat = re.compile(r"RANGECHK: dual simplex iterations (\d+) \(polish calls (\d+), polish iterations (\d+)\); range-check flips: polish calls with flips (\d+), columns flipped (\d+), polish iterations after a flip (\d+), of those calls ended by a limit (\d+)")
rows = []
for f in sorted(glob.glob(f"logs/{pre}*.log.gz")):
    last = None
    for l in gzip.open(f, "rt", errors="replace"):
        m = pat.search(l)
        if m: last = [int(g) for g in m.groups()]
    if last: rows.append((f.split("/")[-1].replace("_s1_ours.log.gz", ""), last))
tot = [0] * 7
print("| 札_問題 | 双対の反復 | 仕上げの回 | 反転した回 | 反転した列 | 反転の後の反復 | 割合 | 上限で終わった回 |")
print("|---|---|---|---|---|---|---|---|")
for name, v in sorted(rows, key=lambda r: -r[1][5] / max(r[1][0], 1)):
    tot = [a + b for a, b in zip(tot, v)]
    if v[3]: print(f"| {name} | {v[0]} | {v[1]} | {v[3]} | {v[4]} | {v[5]} | {100 * v[5] / max(v[0], 1):.1f}% | {v[6]} |")
print(f"\n{len(rows)} 本、反転のあった本 {sum(1 for _, v in rows if v[3])}。全体: 反復 {tot[0]}、仕上げの回 {tot[1]}、反転した回 {tot[3]}、反転の後の反復 {tot[5]} ({100 * tot[5] / max(tot[0], 1):.2f}%)")
