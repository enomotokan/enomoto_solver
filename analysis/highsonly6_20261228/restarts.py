"""再スタートの数え: python3 restarts.py [並び ...] → 1 走 1 行の表 (Markdown)。
HiGHS は「X% inactive integer columns, restarting」と「Model after restart has」の行、当方は「MIP: restart N (」・「TREE restart」と SHRINK・TRSTAT の行。
木の始め = HiGHS は処理ノードが 0 でなくなる前の最後の根の行、当方は TRSTAT: tree start の最後。値はどちらもログの時刻 (当方は outer)。"""
import glob, gzip, json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__)); Q = [int(a) for a in sys.argv[1:] if a.isdigit()]
R = {(r["p"], r["q"], r["who"]): r for r in map(json.loads, open(D + "/res.jsonl"))}
num = lambda s: float("inf") if s in ("inf", "Large") else float(s)
def highs(T):
    st = None; ev = []; last = None; root = None; cols0 = None
    for l in T:
        m = re.match(r"\s*(\d+) cols \(", l)
        if m and cols0 is None: cols0 = int(m[1])
        m = re.match(r"^ ?([A-Za-z]?) +(\d+) +(\d+) +(\d+) +([\d.]+%) +(\S+) +(\S+) .* ([\d.]+)s$", l)
        if m:
            c = (float(m[8]), int(m[2]), num(m[6]) if m[6] != "-inf" else float("-inf"), num(m[7]), m[1])
            if c[1] == 0: root = c
            last = c
        m = re.search(r"([\d.]+)% inactive integer columns, restarting", l)
        if m: ev.append([last, float(m[1]), None])
        m = re.search(r"Model after restart has \d+ rows, (\d+) cols", l)
        if m:
            if ev and ev[-1][2] is None: ev[-1][2] = int(m[1])
            else: ev.append([last, None, int(m[1])])
    return cols0, ev, root
def ours(T):
    cols0 = None; ev = []; tree = None; shr = None; cut = float("-inf")
    for l in T:
        m = re.search(r"MIP: SHRINK (.*?): restart (\d+), t ([\d.]+)s, incumbent (\S+), fixed integer columns (\d+), free columns (\d+) of (\d+)", l)
        if m:
            if cols0 is None: cols0 = int(m[7])
            if m[1] == "presolve end" and ev and ev[-1][2] is None: ev[-1][2] = int(m[7])
            shr = m
        m = re.search(r"MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed.*\(([\d.]+)s\)", l)
        if m: ev.append([(float(m[4]), 0, None, None, ""), 100 * int(m[2]) / int(m[3]), None])
        m = re.search(r"MIP: cut loop done.* obj \S+ -> (\S+)$", l) or re.search(r"continued in the main cut loop: obj \S+ -> ([-\d.e]+)", l)
        if m: cut = num(m[1])   # TRSTAT の lb はカットの前の値のことがある
        m = re.search(r"TRSTAT: tree start outer ([\d.]+) solve \S+ restarts (\d+) lb (\S+) ub (\S+)", l)
        if m: tree = (float(m[1]), 0, max(num(m[3]) if m[3] != "-inf" else float("-inf"), cut), num(m[4]), ""); cut = float("-inf")
    return cols0, ev, tree
if __name__ == "__main__":
    print("| 問題 | 並び | 腕 | 結果 | 根の終わり (秒: 下界 / 暫定解) | 再スタート | 列 始め → 終わり | 固定の割合 (%) と時刻 |\n|---|---|---|---|---|---:|---|---|")
    g = lambda v: "-" if v is None else f"{v:.7g}"
    for (p, q, w), r in sorted(R.items()):
        if Q and q not in Q: continue
        T = gzip.open(f"{D}/logs/{p}_q{q}_{w}.log.gz", "rt").read().split("\n"); c, ev, root = (highs if w in ("highs", "hsol") else ours)(T)
        e = " ".join(f"{'?' if x[1] is None else format(x[1], '.1f')}@{'木' if x[0] is None or x[0][0] is None else format(x[0][0], '.0f')}" for x in ev)
        z = [x[2] for x in ev if x[2]]
        print(f"| {p} | {q} | {w} | {r['status']} {r.get('time') or 0:.0f} 秒 {g(r.get('objective'))} / {g(r.get('bound'))} | " + (f"{root[0]:.0f}: {g(root[2])} / {g(root[3])}" if root else "-") + f" | {len(ev)} | {c} → {z[-1] if z else c} | {e} |")
    if "-v" in sys.argv:  # 当方の再スタートの判定: 次の段の手間 w × 固定の割合 s と、再スタートの手間 C
        for (p, q, w), r in sorted(R.items()):
            if w in ("highs", "hsol") or Q and q not in Q: continue
            print(f"\n{p} q{q} {w}")
            for l in gzip.open(f"{D}/logs/{p}_q{q}_{w}.log.gz", "rt"):
                m = re.search(r"MIP: (ROOTRESTART2 .*?: next stage .*|ROOTRESTART2 tree work.*|restart \d+ \(.*|TREE restart.*|early restart.*|TRSTAT: tree start.*)", l) or re.match(r"(TRSTAT: tree start.*)", l)
                if m: print("  " + m[1][:230])
