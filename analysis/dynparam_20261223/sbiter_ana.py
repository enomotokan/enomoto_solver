"""診断 `ENOMOTO_MIP_SBERR` の行 (強分枝の子の LP が反復の上限で止まった子を、写しで最後まで解き直した結果) をまとめる (sbiter.md)。
使い方: python3 sbiter_ana.py <問題.err> ...
問題ごとに: 止まった子の数 (うち根)、本当に解くと打ち切り値に届いた (子が刈れる) 数、途中の値の伸び ÷ 本当の伸び の中央値、
伸びを 0 と見た (途中の値がノードの値のまま) 割合、最後まで解くのに足りなかった反復 ÷ 上限 の中央値・最大。"""
import re
import statistics as st
import sys
from pathlib import Path

PAT = re.compile(r"^SBERR node (\d+) depth (\d+) col (\d+) up (\d) limit (\d+) avg_it (\d+) node (\S+) est (\S+) true (\S+) st (\w+) extra (\d+) cutoff (\S+)(?: caplb (\S+))?")


def rows(path):
    for l in Path(path).read_text(errors="replace").splitlines():
        m = PAT.match(l)
        if m:
            g = m.groups()
            yield dict(node=int(g[0]), depth=int(g[1]), col=int(g[2]), up=int(g[3]), limit=int(g[4]), avg=int(g[5]),
                       nobj=float(g[6]), est=float(g[7]), tru=float(g[8]), st=g[9], extra=int(g[10]), cutoff=float(g[11]), caplb=float(g[12]) if g[12] else float('nan'))


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else float("nan")


print("| 問題 | 止まった子 | うち根 | 刈れる子 | 伸び 0 の割合 | 途中 ÷ 本当 (中央値) | 足りない反復 ÷ 上限 (中央値・最大) | 上限 (中央値) | 双対の下界 ÷ 本当 (10%・中央値) | 双対の下界で刈れる子 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for f in sys.argv[1:]:
    rs = list(rows(f))
    if not rs:
        print(f"| {Path(f).stem} | 0 | | | | | | | | |")
        continue
    root = sum(r["depth"] == 0 for r in rs)
    cut = sum(r["st"] == "ObjectiveBound" or r["st"] == "Infeasible" or (r["st"] == "Optimal" and r["tru"] >= r["cutoff"] - 1e-6 * max(1.0, abs(r["cutoff"]))) for r in rs)
    ok = [r for r in rs if r["st"] == "Optimal"]
    tg = [(r["est"] - r["nobj"], r["tru"] - r["nobj"]) for r in ok]
    zero = sum(e <= 1e-9 * max(1.0, abs(r["nobj"])) for (e, _), r in zip(tg, ok)) / max(1, len(ok))
    ratio = [e / t for e, t in tg if t > 1e-9]
    ex = [r["extra"] / max(1, r["limit"]) for r in rs]
    # 止めた時点の双対からの下界 (caplb) が、本当の伸びの何割まで来ているか (伸びが正の子だけ)
    cr = [max(0.0, r["caplb"] - r["nobj"]) / (r["tru"] - r["nobj"]) for r in ok if r["tru"] - r["nobj"] > 1e-9 and r["caplb"] == r["caplb"]]
    cl = f"{q(cr, 0.1):.2f}・{st.median(cr):.2f}" if cr else ""
    clcut = sum(r["caplb"] == r["caplb"] and r["caplb"] >= r["cutoff"] for r in rs)
    print(f"| {Path(f).stem} | {len(rs)} | {root} | {cut} | {zero:.2f} | {st.median(ratio) if ratio else float('nan'):.2f} | "
          f"{st.median(ex):.2f}・{max(ex):.1f} | {int(st.median([r['limit'] for r in rs]))} | {cl} | {clcut} |")
