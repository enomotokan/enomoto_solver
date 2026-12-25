"""LP の反復の数と 1 反復の秒: 当方 (根の LP・再スタート後の根・サブ MIP の根・ノードの LP・強分枝) と HiGHS (全部・根の LP)。python lpiters.py"""
import gzip, re, json
from pathlib import Path
D = Path(__file__).resolve().parent
rd = lambda n: gzip.open(D / "logs" / n, "rt", errors="replace").read()
P = sorted({(r["problem"], r["threads"], r["seed"]) for r in map(json.loads, open(D / "res.jsonl")) if r["solver"] == "ours" and r["seed"] == 1}, key=lambda x: (x[1], x[0]))
print("| 問題 | 本 | 根の LP 当方 反復 / 秒 | HiGHS 反復 (前処理込みの秒) | 再スタート後の根 反復 / 秒 | サブMIP の根 本・反復/本・秒 | ノードLP 本・反復/本・秒・ms/反復 | 強分枝 反復・ms/反復 | HiGHS 全反復・ノード・全体の秒 |\n|" + "---|" * 9)
for p, th, s in P:
    x = "" if th == 1 else f"_t{th}"
    T = "\n".join(l for l in rd(f"def_t{th}_{p}_s{s}{x}_ours.log.gz").splitlines() if "sub-MIP: " not in l)
    r = re.search(r"root LP \S+ \((\d+) iters, ([\d.]+)s", T)
    rs = re.search(r"restart (\d+) lps (\d+) iters \([^)]*\) ([\d.]+)s", T); sm = re.search(r"submip (\d+) lps (\d+) iters \(([\d.]+|NaN)/LP\) ([\d.]+)s", T)
    nd = re.search(r"node LPs (\d+) mean rows [\d.]+ iters (\d+) \(([\d.]+)/LP\) LP secs ([\d.]+)", T)
    sb = re.findall(r"sb_iters (\d+) sb_lps (\d+) sb_secs ([\d.]+)", T)
    H = rd(f"highs_t{th}_{p}_s{s}{x}_highs.log.gz")
    ev = [(int(l.split()[-2]), float(l.split()[-1][:-1])) for l in H.splitlines() if re.match(r"^ *([A-Za-z] )? *0 +\d+ +\d+ .* [\d.]+s$", l)]
    h0 = next(((i, t) for i, t in ev if i > 0), ("—", "—")); ha = re.search(r"LP iterations +(\d+)", H); hn = re.search(r"^  Nodes +(\d+)", H, re.M); ht = re.search(r"Timing +([\d.]+)", H)
    ms = lambda sec, it: f"{1e3 * float(sec) / int(it):.3f}" if it and int(it) else "—"
    print(f"| {p} | {th}T | {r and r[1]} / {r and r[2]} | {h0[0]} ({h0[1]}) | {rs[2] + ' / ' + rs[3] if rs and rs[1] != '0' else '—'} | {sm and '・'.join((sm[1], sm[3], sm[4]))} | {nd and '・'.join((nd[1], nd[3], nd[4], ms(nd[4], nd[2])))} | {sb and sb[-1][0]}・{sb and ms(sb[-1][2], sb[-1][0])} | {ha and ha[1]}・{hn and hn[1]}・{ht and ht[1]} |")
