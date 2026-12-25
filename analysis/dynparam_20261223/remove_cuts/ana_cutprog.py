"""cutprog.py の表: python3 ana_cutprog.py。ログから根のカットのラウンドの数・最後のラウンドの時刻・CUTPROG の止めた理由・根の終わりの時刻を取る。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "logs"
R = {(r["tl"], r["problem"], r["seed"], r["tag"].split("_")[1]): r["result"] for r in map(json.loads, open(D / "res_cutprog.jsonl"))}
f = lambda v: "—" if v is None else f"{v:.7g}"
print("| 制限 | 問題 | 種 | 腕 | 根の LP 秒 | ラウンド | 最後のラウンドの時刻 | CUTPROG: 続けた回数・止めた理由 | 根の終わり | 最初の解の時刻 | 最初の解 | ノード | 下界 | 解 |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for tl, p, s in dict.fromkeys(k[:3] for k in R):
    for a in ("def", "n", "mr8"):
        x = R.get((tl, p, s, a))
        if not x: continue
        t = gzip.open(next(L.glob(f"cp{tl}_{a}_{p}_s{s}_*")), "rt", errors="replace").read()
        rd = re.findall(r"^MIP: cut round (\d+): \d+ cuts \(of \d+, sep ([\d.]+)s.*\(([\d.]+)s\)$", t, re.M); e = re.findall(r"SHRINK root end: restart \d+, t ([\d.]+)s", t)
        c = re.findall(r"CUTPROG: .*?-> (.*)", t); w = [q for q in c if q != "continue"]
        print(f"| {tl} | {p} | {s} | {a} | {x.get('root_lp_time') or 0:.1f} | {len(rd)} | {rd[-1][2] if rd else '—'} | {str(c.count('continue')) + '・' + (w[-1] if w else 'なし') if c else '—'} | {e[0] if e else '木に入らず'} | {f(x.get('first_solution_time'))} | {f(x.get('first_solution_objective'))} | {x['nodes']} | {f(x['bound'])} | {f(x['objective'])} |")
