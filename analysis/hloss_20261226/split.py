"""時間の使い道の表: python split.py。analysis/unowned_20261225/split.py の読み方 (ours・highs) を写し、この組の表に直した。
当方 (秒): 前 = 最後の求解に入るまでの前処理など (TRSTAT の outer − solve。木に入らなければ、全体 − solve returned)、根LP = 最初の根の LP、カット = カットのループの終わり − 根の LP の終わり、
根の解探し = 根のヒューリスティクスの終わり − カットの終わり、木 = 残り。LCG = LCGBANK が LCG に渡した秒 (木・根の中に含まれる)、強分枝・ノードLP = 木の中の秒。
HiGHS (秒): 前処理・根の LP の終わり・根の終わり (最初のノードの前) と全体、ノード数。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
f1 = lambda x: "—" if x is None else f"{x:.1f}"
def last(p, s, g=1):
    m = re.findall(p, s, re.M); return None if not m else float(m[-1] if isinstance(m[-1], str) else m[-1][g - 1])
def first(p, s):
    m = re.search(p, s, re.M); return None if not m else float(m.group(1))
def ours(T, tot):
    M = "\n".join(l for l in T.splitlines() if "sub-MIP" not in l)
    o = re.search(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+) restarts (\d+)", M)
    lp = re.search(r"root LP \S+ \((\d+) iters, ([\d.]+)s", M)
    cutend = first(r"LMBOOST.*?, ([\d.]+)s\)", M) or first(r"ROOTLCG: after the root heuristics: .*?, ([\d.]+)s\)", M)
    heur = first(r"after root heuristics: incumbent .*?\(([\d.]+)s\)", M)
    pre = float(o[1]) - float(o[2]) if o else tot - (last(r"solve returned \S+ after ([\d.]+)s", M) or tot)
    ps = first(r"SHRINK root LP end: restart 0, t ([\d.]+)s", M)
    lcg = last(r"LCG ([\d.]+)s of ([\d.]+)s", M)
    sb = last(r"sb_secs ([\d.]+)", M); nlp = last(r"LP secs ([\d.]+) sep rounds", M); nd = last(r"node diag: nodes (\d+)", M)
    tree = tot - float(o[1]) if o else 0.0
    return dict(pre=pre, lp=float(lp[2]) if lp else None, cut=cutend and ps and cutend - ps, heur=heur and cutend and heur - cutend, tree=tree, lcg=lcg, sb=sb, nlp=nlp, nd=nd, rs=len(re.findall(r"^MIP: restart \d+ \(", M, re.M)))
def highs(T):
    ev = []
    for l in T.splitlines():
        m = re.match(r"^ *([A-Za-z] )? *(\d+) +(\d+) +(\d+) +[\d.]+% +(\S+) .* ([\d.]+)s$", l)
        if m: ev.append((int(m[2]), m[5], float(m[6]), int(l.split()[-2].replace("k", "000"))))
    lp = next((t for n, b, t, i in ev if i > 0), None)
    root = max((t for n, b, t, i in ev if n == 0), default=None)
    return dict(pre=first(r"^ +([\d.]+) \(Presolve\)", T), lp=lp, root=root, nd=last(r"^  Nodes +(\d+)", T), rs=T.count("Model after restart"))
if __name__ == "__main__":
    R = {(r["problem"], r["solver"]): r["result"] for r in map(json.loads, open(D / (sys.argv[1] if len(sys.argv) > 1 else "res.jsonl")))}
    t = lambda r: f"{r['time']:.1f}" if r["status"].lower()[:3] in ("opt", "inf") else f">{r['time']:.0f}"
    print("| 問題 | 当方 | 前 | 根LP | カット | 根の解探し | 木 | 強分枝 | ノードLP | LCG | ノード | 再スタート | HiGHS | 前処理 | 根LPの終わり | 根の終わり | ノード | 再スタート |\n|" + "---|" * 18)
    for p in json.load(open(D / "list.json")):
        if (p, "highs") not in R or (p, "ours") not in R: continue
        T = f"b_{p}_s2" if len(sys.argv) > 1 else f"a_{p}_s1"; L = lambda s: gzip.open(D / "logs" / f"{T}_{s}.log.gz", "rt", errors="replace").read()
        a, h = R[p, "ours"], R[p, "highs"]; d = ours(L("ours"), a["time"]); e = highs(L("highs"))
        print(f"| {p} | {t(a)} | " + " | ".join(f1(d[c]) for c in ("pre", "lp", "cut", "heur", "tree", "sb", "nlp", "lcg")) + f" | {a['nodes']} | {d['rs']} | {t(h)} | " + " | ".join(f1(e[c]) for c in ("pre", "lp", "root")) + f" | {h['nodes']} | {e['rs']} |")
