"""symrst の 2 段目のログを読み、再スタートごとの生成元の数と木の軌道固定を並べる。python3 tab.py [res.jsonl]。
段ごとに: H 段の始め、A 固定の後、B 広げてよい固定を広げた後、O オービトープ、P 渡す問題で成り立つ数、Q 足した行を除く、K 前処理の後に実際に残った数。
前の段が nodes > 0 (木から再スタート) の段は * を付けて分ける (safe の区別が当てにならない、Eug 12-26)。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; LOG = D.parents[0] / "lcgol_20261224/logs"
R1 = re.compile(r"SYMBRK restart (\d+) \(nodes (\d+)\): generators (\d+) \(hold at the start of the stage (\d+)\), generators of symmetry rows (\d+), orbitopes (\d+).*?generators left (\d+); extended \(safe sources\) \+(\d+) columns, clash (\d+), generators left (\d+)")
R2 = re.compile(r"SYMBRK passed problem: rows (\d+) -> (\d+); generators (\d+): hold (\d+), without the added rows (\d+)")
R3 = re.compile(r"orbital fixing after the restart keeps (\d+) of (\d+)")
OF = re.compile(r"MIP: orbital fixing \((\d+) generators\): fixed (\d+) bounds at (\d+) nodes, pruned (\d+) nodes")
OT = re.compile(r"MIP: orbitopes (\d+): fixed (\d+) bounds, pruned (\d+) nodes")
S0 = re.compile(r"orbital fixing with (\d+) of")
def parse(tag, p):
    f = LOG / f"{tag}_{p}_s1_ours.log.gz"
    if not f.exists(): f = next(iter(LOG.glob(f"{tag}_{p}_s1*ours.log.gz")), None)
    if not f: return None
    t = gzip.open(f, "rt").read()
    st = []
    for m in re.finditer(r"SYMBRK restart .*|SYMBRK passed problem.*|orbital fixing after the restart keeps.*", t):
        s = m.group(0)
        if (a := R1.search("MIP: " + s)): st.append({"k": int(a[1]), "nodes": int(a[2]), "G": int(a[3]), "H": int(a[4]), "L": int(a[5]), "O": int(a[6]), "A": int(a[7]), "B": int(a[10])})
        elif (a := R2.search(s)) and st: st[-1].update(P=int(a[4]), Q=int(a[5]))
        elif (a := R3.search(s)) and st: st[-1].update(K=int(a[1]))
    return {"sym0": [int(x) for x in S0.findall(t)][:1], "stages": st, "of": [[int(b) for b in a] for a in OF.findall(t)], "ot": [[int(b) for b in a] for a in OT.findall(t)],
            "restarts": len(re.findall(r"^MIP: restart \d+ \(", t, re.M))}
if __name__ == "__main__":
    res = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res.jsonl")]
    for r in res:
        x = parse(r["tag"], r["problem"]); 
        if x is None: print(r["tag"], r["problem"], "ログ無し"); continue
        prev = 0; ss = []
        for s in x["stages"]:
            ss.append(("*" if prev > 0 else "") + f"H{s['H']}→A{s['A']}→B{s['B']} P{s.get('P','?')} Q{s.get('Q','?')} K{s.get('K','?')} O{s['O']}"); prev = s["nodes"]
        print(r["tag"][-2:], r["problem"][:26].ljust(26), r["result"]["status"][:4], "g0", x["sym0"], "rst", x["restarts"], " | ".join(ss) or "-", "OF", x["of"], "OT", x["ot"])
