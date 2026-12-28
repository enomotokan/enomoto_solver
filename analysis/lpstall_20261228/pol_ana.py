"""cnt.sh のログから、双対の仕上げ (polish) の反復・反転の後の反復と秒・解き直しで捨てた秒を問題ごとにまとめる"""
import gzip, glob, re, os
R = []; N = 0
for f in sorted(glob.glob("logs/cnt/*.gz")):
    t = gzip.open(f, "rt").read(); N += 1
    m = re.search(r"RANGECHK: dual simplex iterations (\d+) \(polish calls (\d+), polish iterations (\d+)\).*?flips (\d+), columns flipped (\d+), polish iterations after a flip (\d+)", t)
    fl = [(int(a), float(b)) for a, b in re.findall(r"LPFLIP m \d+ cols \d+ iters (\d+) secs ([\d.]+)", t)]
    rt = [float(a) for a in re.findall(r"LPRETRY m \d+ \w+ first secs ([\d.]+)", t)]
    if m: R.append((int(m[3]), int(m[1]), int(m[2]), len(fl), sum(a for a, _ in fl), sum(b for _, b in fl), max([b for _, b in fl], default=0), len(rt), sum(rt), os.path.basename(f)[:-7]))
R.sort(reverse=True); print(f"{N} 問 (数えの行のある {len(R)} 問)。仕上げの反復が双対の反復の 1% 以上: {sum(r[0] >= .01 * r[1] for r in R)}、10% 以上: {sum(r[0] >= .1 * r[1] for r in R)}。反転のあった問題 {sum(r[3] > 0 for r in R)}、反転の後の秒の合計 {sum(r[5] for r in R):.1f}、1 秒以上 {sum(r[5] >= 1 for r in R)} 問。解き直しに入った 1 回目の秒の合計 (打ち切られた求解を含む) {sum(r[8] for r in R):.1f}、1 秒以上 {sum(r[8] >= 1 for r in R)} 問")
print("問題 | 仕上げの反復 / 双対の反復 (%) | 反転の LP・反復・秒・最大の秒 | 解き直しに入った求解・1 回目の秒")
for r in sorted(R, key=lambda r: -max(r[5], r[8], 20 * r[0] / max(r[1], 1)))[:30]: print(f"{r[9]} | {r[0]} / {r[1]} ({100*r[0]/max(r[1],1):.1f}) | {r[3]}・{r[4]}・{r[5]:.1f}・{r[6]:.1f} | {r[7]}・{r[8]:.1f}")
