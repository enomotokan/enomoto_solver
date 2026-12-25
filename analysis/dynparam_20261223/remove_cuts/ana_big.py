"""big.py の表: python3 ana_big.py。ログから、主の根のカットのラウンドの数・分離の秒の和・根の終わりの時刻 (SHRINK root end、なければ「木に入らず」) を取る。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "logs"
R = {(r["problem"], r["tag"][4:]): r["result"] for r in map(json.loads, open(D / "res_big.jsonl"))}
print("| 問題 | 腕 | 根の LP 秒 | ラウンド | 根の分離の秒 | 最後のラウンドの時刻 | 根の終わり | ノード | 下界 | 解 |\n|---|---|---|---|---|---|---|---|---|---|")
for p in dict.fromkeys(k[0] for k in R):
    for a in ("new", "old", "b2d"):
        x = R.get((p, a))
        if not x: continue
        t = gzip.open(next(L.glob(f"big_{a}_{p}_s1*")), "rt", errors="replace").read()
        rd = re.findall(r"^MIP: cut round (\d+): \d+ cuts \(of \d+, sep ([\d.]+)s.*\(([\d.]+)s\)$", t, re.M); e = re.findall(r"SHRINK root end: restart \d+, t ([\d.]+)s", t)
        f = lambda v: "—" if v is None else f"{v:.7g}"
        print(f"| {p} | {a} | {x.get('root_lp_time') or 0:.1f} | {len(rd)} | {sum(float(s) for _, s, _ in rd):.1f} | {rd[-1][2] if rd else '—'} | {e[0] if e else '木に入らず'} | {x['nodes']} | {f(x['bound'])} | {f(x['objective'])} |")
