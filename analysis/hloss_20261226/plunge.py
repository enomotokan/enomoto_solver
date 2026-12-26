"""潜りの終わり方: python plunge.py。DFSBB の行 (W = 潜り 1 回の反復の上限、根の最初の LP の反復から決まる)、最後の木の分だけ。
待ち行列から取ったノードの最初の LP の反復 (nb diag) が W の何割か。"""
import gzip, re
from pathlib import Path
print("| ログ | W | 根の LP の反復 | 潜り | W で終わり | 葉・刈りで終わり | 待ち行列の最初の LP (反復/本) | W に対する割合 | ノード | 開いたまま |\n|" + "---|" * 10)
for f in sorted(Path("logs").glob("[ab]_*_ours.log.gz")):
    s = "\n".join(l for l in gzip.open(f, "rt", errors="replace").read().splitlines() if "sub-MIP" not in l)
    m = re.findall(r"^MIP: DFSBB: kind \d+, W (\d+) \(root LP iterations (\d+)\), plunges (\d+), ended by the work limit (\d+), ended at a leaf or by pruning (\d+)", s, re.M)
    if not m or int(m[-1][2]) < 5: continue
    b = re.findall(r"tree first LPs restored \d+ iters \d+ \(([\d.]+)/LP\)", s); o = re.findall(r"^MIP: +[\d.]+s nodes +(\d+) open +(\d+)", s, re.M)
    W, r, p, w, l = map(int, m[-1]); q = float(b[-1]) if b else 0
    print(f"| {f.name[:-15]} | {W} | {r} | {p} | {w} ({w / p:.0%}) | {l} | {q:.0f} | {q / max(W, 1):.0%} | {o[-1][0] if o else ''} | {o[-1][1] if o else ''} |")
