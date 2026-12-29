# 過去のログから、根の被約費用のサブ MIP (root reduced cost) を 1 回 1 行に抜く → rrcscan.jsonl.gz。使い方: python3 rrcscan.py 置き場… (analysis/ から)、python3 rrcscan.py sum
# 1 行: f, p, t, k 根の番号, st 状態, nd ノード, sec 秒, ok 解を良くしたか, pok 前の根で良くしたか, same 前の根のこの探しの後から暫定解が変わっていないか (前の根で回っていなければ null),
# fc 空きの割合, pfc 前の根の同じ割合, T 全体の秒
import gzip, json, re, sys, statistics as S
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
D = Path(__file__).parent; A = D.parent; OUT = D / "rrcscan.jsonl.gz"
C = A.parent / ".miplib_cache"; P = sorted({f.name.split(".mps")[0] for f in C.glob("*.mps*")}, key=len, reverse=True)
INC = re.compile(r"MIP: new incumbent (\S+) at node .*\[(.*)\]"); PAR = re.compile(r"parallel sub-MIP \(root reduced cost\): status (\w+), nodes (\d+), objective (\S+), (\S+)s")
STA = re.compile(r"parallel sub-MIP started \(root reduced cost\): (\d+) free columns of (\d+)"); SUB = re.compile(r"  sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (\S+), bound \S+ (\S+)s")
SER = re.compile(r"root heuristic root reduced cost: (found|none|[a-z ]+) \((\S+)s\)"); END = re.compile(r"solve_mip ends (\S+)s after")
def one(f):
    n = f.name; p = next((x for x in P if x in n), None)
    if not p: return []
    out = []; k = 0; inc = None; last = None; cur = None; lurk = False; par = False; at = None; T = None; m = re.search(r"_t(\d+)", n) or re.search(r"[_.-](\d)t[_.-]", n); t = int(m[1]) if m else None
    def add(st, nd, sec, ok):
        nonlocal last
        r = dict(f=f"{f.parent.parent.name}/{n}", p=p, t=t or (4 if par else None), k=k, st=st, nd=nd, sec=sec, ok=ok, fc=cur and round(cur[0] / max(cur[1], 1), 4), nc=cur and cur[1])
        if last: r.update(pk=last[0], pok=last[1], same=at == last[2], pfc=last[3], psec=last[4], pnd=last[5])
        out.append(r); last = [k, ok, inc, r["fc"], sec, nd]
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            if "MIP" not in l: continue
            if (m := INC.search(l)):
                inc = m[1]
                if m[2] == "root reduced cost" and out and out[-1]["k"] == k and not out[-1]["ok"] and par: out[-1]["ok"] = last[1] = True
                if m[2] == "root reduced cost" and last and last[0] == k: last[2] = inc
            elif "root reduced cost: " in l and "lurking bounds" in l: lurk = True; at = inc; cur = sb = None
            elif (m := STA.search(l)): par = True; cur = (int(m[1]), int(m[2])); at = inc
            elif (m := PAR.search(l)): add(m[1], int(m[2]), float(m[4]), False)
            elif lurk and (m := SUB.search(l)): cur = (int(m[1]), int(m[2])); sb = (m[3], int(m[4]))
            elif (m := SER.search(l)):
                if lurk and cur and sb: add(sb[0], sb[1], float(m[2]), m[1] == "found")
                lurk = False; sb = None
            elif l.startswith("MIP: restart ") and re.match(r"MIP: restart \d+ \(", l): k += 1; lurk = False
            elif (m := END.search(l)): T = float(m[1])
    except (EOFError, OSError): return []
    for r in out: r["T"] = T
    return out
def summ():
    R = [json.loads(l) for l in gzip.open(OUT)]; R = [r for r in R if r["t"] in (1, 4)]
    for t in (1, 4):
        X = [r for r in R if r["t"] == t]; print(f"== {t}T: ログ {len({r['f'] for r in X})}、問題 {len({r['p'] for r in X})}")
        def line(nm, Y):
            if not Y: print(f"  {nm}: 0 回"); return
            g = defaultdict(list)
            for r in Y: g[r["p"]].append(r)
            pr = [sum(r["ok"] for r in v) / len(v) for v in g.values()]; ps = [S.median(r["sec"] for r in v) for v in g.values()]
            fr = [S.median(r["sec"] / r["T"] for r in v if r["T"]) for v in g.values() if any(r["T"] for r in v)]
            print(f"  {nm}: {len(Y)} 回・{len(g)} 問、解を良くした {sum(r['ok'] for r in Y) / len(Y):.0%} (問題ごとの平均 {S.mean(pr):.0%})、秒の合計 {sum(r['sec'] for r in Y):.0f} (問題ごとの中央値の合計 {sum(ps):.1f}、全体の秒に対する割合の中央値 {S.median(fr) if fr else 0:.1%})、ノード上限で終わり {sum(r['st'] == 'NodeLimit' for r in Y) / len(Y):.0%}")
        line("最初の根", [r for r in X if r["k"] == 0]); L = [r for r in X if r["k"] > 0]; line("2 回目以降の根", L); H = [r for r in L if "pok" in r]
        for po in (True, False):
            for sm in (True, False): line(f"  前の回で{'良くした' if po else '良くせず'}・暫定解{'同じ' if sm else '変わった'}", [r for r in H if r["pok"] == po and r["same"] == sm])
        line("  前の根で回っていない", [r for r in L if "pok" not in r])
        if "-v" in sys.argv:
            g = defaultdict(list)
            for r in L: g[r["p"]].append(r)
            for p, v in sorted(g.items(), key=lambda x: -S.median(r["sec"] for r in x[1]))[:25]: print(f"    {p[:26]:26} {len(v):3} 回 良くした {sum(r['ok'] for r in v):3} 秒 {S.median(r['sec'] for r in v):6.2f} / 全体 {S.median([r['T'] or 0 for r in v]):6.1f} ノード {S.median(r['nd'] for r in v):.0f}")
if __name__ == "__main__":
    if sys.argv[1] == "sum": summ(); sys.exit()
    with Pool(1) as po, gzip.GzipFile(OUT, "wb", mtime=0) as g:
        for d in sys.argv[1:]:
            n = 0; fs = sorted((A / d).glob("*.gz"))
            for o in po.imap(one, fs, 4):
                for r in o: n += 1; g.write((json.dumps(r) + "\n").encode())
            print(d, len(fs), "本", n, "行", flush=True)
