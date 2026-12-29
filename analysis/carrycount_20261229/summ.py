"""python3 summ.py 札 スレッド: 1 問 1 行の表 (README の 3・4 節) を出す"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; tag, th = sys.argv[1], int(sys.argv[2]); P = json.loads((D / "problems.json").read_text())
R = [r for r in map(json.loads, open(D / "res.jsonl")) if r["tag"] == tag and r["th"] == th]
num = r"(-?inf|-?\d[-+\d.e]*)"
E = re.compile(r"lcg end: conflicts (\d+) secs ([\d.]+) ticks \S+ learned3 (\d+) covered_by_old (\d+) old_refound (\d+) learned_without_cutoff (\d+) old3 (\d+) back (?:None|Some\(\((\d+), ([\d.e-]+)\)\)) t " + num)
RS = re.compile(r"restart (\d+) (tree|root): nodes (\d+) t " + num + r" lcg len\[.*?\] \[(.*?)\] no_engine (\w+) rowonly (\d+)/(\d+) tree len \[(.*?)\] rowonly (\d+)/(\d+) dual_proofs (\d+)")
DWL = re.compile(r"dw (drop|back|end): .*?columns (\d+) prices (\d+) work ([\d.]+) secs ([\d.]+) bound " + num + ".*? t " + num)
PT = re.compile(r"MIP: PRELCG: carried to the solver: .*?ticks ([\d.e+-]+)")
rows = []
for r in R:
    f = D / "logs" / f"{tag}_{r['p']}_t{th}.log.gz"; segs = [[]]; rs = []; dw = []; pre = 0.0; dws = 0
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("CARRYDIAG"):
            if m := E.search(l): segs[-1].append([float(x) if x else None for x in m.groups()])
            elif m := RS.search(l): rs.append(m.groups()); segs.append([])
            elif m := DWL.search(l): dw.append((m[1],) + tuple(map(float, m.groups()[1:])))
            elif "dw end" in l: pass
        elif m := PT.search(l): pre = float(m[1]) * 1e-9
        elif l.startswith("MIP: DWBOUND start") and "blocks in" in l: dws += 1
    # 区間ごと: 専用スレッド (または取り分の LCG) の秒・衝突・学んだ長さ 3 以上・含まれた数・戻るまでの秒
    seg = [[sum(e[i] or 0 for e in s) for i in range(7)] + [next((e[8] for e in s if e[8] is not None), None)] for s in segs]
    T = r.get("time") or r["wall"]; redo = 0.0
    for k in range(1, len(seg)):
        lost = seg[k - 1][1] + (pre if k == 1 else 0.0)
        redo += min(lost, seg[k][7] if seg[k][7] is not None else seg[k][1])
    n3 = sum(s[2] for s in seg[1:]); cov = sum(s[3] for s in seg[1:])
    drop3 = sum(sum(map(int, x[4].split(", ")[2:])) for x in rs); ro = (sum(int(x[6]) for x in rs), sum(int(x[7]) for x in rs))
    dlost = sum(d[4] for d in dw if d[0] == "drop"); dback = [d for d in dw if d[0] == "back"]; dcols = sum(d[1] for d in dw if d[0] == "drop"); after = [d for d in dw if d[0] == "end"]
    dredo = sum(min(dlost, d[4]) for d in dback) if dback else min(dlost, after[-1][4] if after else 0.0)
    rows.append(dict(p=r["p"], st=r["status"], T=T, root=sum(x[1] == "root" for x in rs), tree=sum(x[1] == "tree" for x in rs), at=[round(float(x[3]), 1) for x in rs], lcg=sum(s[1] for s in seg), lost=sum(s[1] for s in seg[:-1]), redo=redo, frac=redo / (T * th), drop3=drop3, ro=ro, n3=n3, cov=cov, dws=dws, dcols=dcols, dlost=dlost, dredo=dredo, dfrac=dredo / (T * th), dback=len(dback), ndrop=sum(d[0] == "drop" for d in dw)))
json.dump(rows, open(D / f"tab_{tag}_t{th}.json", "w"), ensure_ascii=False)
hd = set(P["hard"]); q = [x for x in rows if x["root"] + x["tree"]]
print(f"走 {len(rows)}、再スタート {len(q)} 問、回数 根 {sum(x['root'] for x in q)}・木 {sum(x['tree'] for x in q)}")
print("| 問題 | 終わり | 秒 | 根 | 木 | 再スタートの秒 | LCG の秒 (捨てた) | 作り直し | 割合 | 捨てた節 3+ | 行だけで出る | 後で学んだ 3+ | うち含まれる |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for x in sorted(q, key=lambda x: -x["frac"]):
    c = f"{x['cov'] / x['n3']:.1%}" if x["n3"] else "-"; g = f"{x['ro'][0]}/{x['ro'][1]}"
    print(f"| {x['p']}{' **18**' if x['p'] in hd else ''} | {x['st']} | {x['T']:.1f} | {x['root']} | {x['tree']} | {' '.join(map(str, x['at']))} | {x['lcg']:.1f} ({x['lost']:.1f}) | {x['redo']:.2f} | {x['frac']:.1%} | {x['drop3']} | {g} | {x['n3']:.0f} | {c} |")
print("\n列生成: | 問題 | 秒 | 再スタート | 捨てた回 | 捨てた列 | 捨てた秒 | 後の作り直しの秒 | 割合 | 前の下界に戻った |")
for x in rows:
    if x["dws"] or x["dcols"]: print(f"| {x['p']} | {x['T']:.1f} | {x['root'] + x['tree']} | {x['ndrop']} | {x['dcols']:.0f} | {x['dlost']:.2f} | {x['dredo']:.2f} | {x['dfrac']:.2%} | {x['dback']} |")
