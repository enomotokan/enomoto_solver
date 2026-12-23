"""fn (PRBSIMPLE=fn)・pi (PRBIMPL=1) の損の出どころを、腕ごとのログから同じ項目で並べる (HEAD5 の依頼 2026-12-22、H7if。HEQ1 とそろえる)。
使い方: python3 ana_x240c.py <ログの置き場> [問題 ...]  (ログの名前は <問題>_s<種>_t1_<腕>.log.gz。run_x240.py・run_x240c.py の形)
出す項目 (1 行 = (問題, 種, 腕)):
- impl: 前処理のプロービングの含意の本数 (最初の PRELCG P の行の implied bounds)
- 根: rnd = 根のカットのラウンド数 (再スタート 0 回目)、ib = implied bound カットの候補 / 採った数 (1 ラウンドあたり、SEPPROF)、
  oth = implied bound 以外の採った数の和 (1 ラウンドあたり。他のカットの押し出しを見る)、rows0 = 1 ラウンド目の後の LP の行、rowsR = 根の終わりの LP の行、
  lpit = 根のカットの LP の反復の和、lpmax = 1 ラウンドの LP の反復の最大、ovr = LP の上限越え (`went past the cap`・`OVERRUN`) の数、
  rootb = 根の終わりの目的値 (最後の cut round の obj)、troot = 木に入った秒 (最初の TRSTAT tree start の outer)
- 木: rs = 再スタートの数、nodes、nlp = ノード LP の数、nrows = ノード LP の平均の行、itlp = ノード LP 1 本あたりの反復、
  lpsec = ノード LP の秒、nps = ノード毎秒 (nodes / (終わりの秒 − troot))、end = 終わった秒、lb/ub = 最後の下界 / 上界
"""
import gzip, re, sys
from pathlib import Path

D = Path(sys.argv[1])
WANT = set(sys.argv[2:])
R_T = re.compile(r"^\[\s*([0-9.]+)\]")
R_IMPL = re.compile(r"PRELCG P: probing by the LCG engine: .*?, (\d+) implied bounds")
R_ROUND = re.compile(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+), sep [0-9.]+s, LP (\d+) iters\), LP rows (\d+) .*obj ([-0-9.e+]+)")
R_CC = re.compile(r"SEPPROF restarts (\d+)\s+cands/chosen per round: (.*)")
R_SRC = re.compile(r"(\w+) ([0-9.]+)/([0-9.]+) \(face")
R_TR = re.compile(r"TRSTAT: tree start outer ([0-9.]+)")
R_RS = re.compile(r"MIP: restart (\d+) \(")
R_ND = re.compile(r"node diag: nodes (\d+) node LPs (\d+) mean rows ([0-9.]+) iters (\d+) \(([0-9.]+)/LP\) LP secs ([0-9.]+)")
R_PROG = re.compile(r"MIP:\s+[0-9.]+s nodes\s+(\d+) open\s+\d+ lb ([-0-9.e+inf]+) ub ([-0-9.e+inf]+)")
R_END = re.compile(r"MIP: solve returned (\w+) after ([0-9.]+)s")


def one(path):
    d = dict(impl=None, rnd=0, ib="-", oth=0.0, rows0=None, rowsR=None, lpit=0, lpmax=0, ovr=0, rootb=None, troot=None,
             rs=0, nodes=None, nlp=None, nrows=None, itlp=None, lpsec=None, end=None, st=None, lb=None, ub=None)
    in_root0 = True
    for l in gzip.open(path, "rt", errors="replace"):
        m = R_T.match(l)
        t = float(m.group(1)) if m else None
        if d["impl"] is None and (m := R_IMPL.search(l)):
            d["impl"] = int(m.group(1))
        if in_root0 and (m := R_ROUND.search(l)):
            d["rnd"] += 1; it = int(m.group(4)); d["lpit"] += it; d["lpmax"] = max(d["lpmax"], it)
            if d["rows0"] is None: d["rows0"] = int(m.group(5))
            d["rowsR"] = int(m.group(5)); d["rootb"] = float(m.group(6))
        if in_root0 and ("went past the cap" in l or "OVERRUN" in l):
            d["ovr"] += 1
        if (m := R_CC.search(l)) and m.group(1) == "0":
            for s, c, ch in R_SRC.findall(m.group(2)):
                if s == "implbd": d["ib"] = f"{float(c):.0f}/{float(ch):.0f}"
                else: d["oth"] += float(ch)
        if d["troot"] is None and (m := R_TR.search(l)):
            d["troot"] = float(m.group(1)); in_root0 = False
        if R_RS.search(l):
            d["rs"] += 1
        if m := R_ND.search(l):
            d["nodes"], d["nlp"], d["nrows"], d["itlp"], d["lpsec"] = int(m.group(1)), int(m.group(2)), float(m.group(3)), float(m.group(5)), float(m.group(6))
        if m := R_PROG.search(l):
            d["lb"], d["ub"] = m.group(2), m.group(3)
        if m := R_END.search(l):
            d["st"], d["end"] = m.group(1), float(m.group(2))
    if d["nodes"] is not None and d["end"] and d["troot"] is not None and d["end"] > d["troot"]:
        d["nps"] = d["nodes"] / (d["end"] - d["troot"])
    else:
        d["nps"] = None
    return d


def f(v, p=1):
    if v is None: return "-"
    return f"{v:.{p}f}" if isinstance(v, float) else str(v)


cols = ["impl", "rnd", "ib", "oth", "rows0", "rowsR", "lpit", "lpmax", "ovr", "rootb", "troot", "rs", "nodes", "nlp", "nrows", "itlp", "lpsec", "nps", "end", "st", "lb", "ub"]
print("| 問題 | 種 | 腕 | " + " | ".join(cols) + " |")
print("|" + "---|" * (3 + len(cols)))
rows = []
for p in sorted(D.glob("*_s*_t1_*.log.gz")):
    m = re.match(r"(.+)_s(\d+)_t1_(\w+)\.log\.gz", p.name)
    if not m or (WANT and m.group(1) not in WANT): continue
    rows.append((m.group(1), int(m.group(2)), {"def": 0, "fn": 1, "pi": 2}.get(m.group(3), 9), m.group(3), p))
for prob, seed, _, arm, p in sorted(rows):
    d = one(p)
    print(f"| {prob} | {seed} | {arm} | " + " | ".join(f(d[c], 4 if c == "rootb" else 1) for c in cols) + " |")
