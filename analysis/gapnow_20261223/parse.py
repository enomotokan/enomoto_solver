"""ログから比べる値を取り出す (summ.py から使う)。
当方 (logs/<問題>_ours.log.gz、ENOMOTO_MIP_LOG=1 の要る行だけ):
  root_t: 最後の `TRSTAT: tree start outer X` の X (解き始めからの秒、結果の time と同じ物差し)。木に入らなければ None
  最後の `MIP: <t>s nodes N ... lp_iters A sb_iters B sb_lps C sb_secs D node_iters E (first .., lps F) heur_iters G dive_iters H lp_rows I`
  と、木に入った直後の同じ行 (木の反復 = 終わり − 木の始め)。`MIP: node diag: ... node LPs K mean rows R iters I ... LP secs S`
HiGHS (logs/<問題>_highs.log.gz、ログ全体):
  表の行 (Src Proc. InQueue Leaves Expl. BestBound BestSol Gap Cuts InLp Confl. LpIters Time)。根の終わり = Proc. が 0 の最後の行
  (再スタートの後も含む)。`Nodes`・`LP iterations` (strong br.・separation・heuristics)。"""
import gzip, re
NUM = r"[-+0-9.eEinf]+"
PER = re.compile(r"^MIP: +([0-9.]+)s nodes +(\d+) open +(\d+) lb (\S+) ub (\S+) lp_iters (\d+) sb_iters (\d+) sb_lps (\d+) sb_secs ([0-9.]+) node_iters (\d+) \(first (\d+), lps (\d+)\) heur_iters (\d+) dive_iters (\d+) lp_rows (\d+)")
TRS = re.compile(r"^TRSTAT: tree start outer ([0-9.]+) solve ([0-9.]+) restarts (\d+) lb (\S+) ub (\S+)")
NDG = re.compile(r"^MIP: node diag: nodes (\d+) node LPs (\d+) mean rows ([0-9.]+) iters (\d+) \(([0-9.]+)/LP\) LP secs ([0-9.]+) sep rounds (\d+) added (\d+) node cut secs ([0-9.]+)")
BR = re.compile(r"^MIP: branching: (\d+) selections.*sb LPs (\d+) iters (\d+)")


def ours(path):
    o = {}
    try: lines = gzip.open(path, "rt").read().splitlines()
    except OSError: return o
    tr = None; per_after = None; last = None
    for l in lines:
        m = TRS.match(l)
        if m: tr = m; per_after = None; continue
        m = PER.match(l)
        if m:
            v = dict(t=float(m[1]), nodes=int(m[2]), lp=int(m[6]), sb=int(m[7]), sb_lps=int(m[8]), sb_secs=float(m[9]), node_it=int(m[10]), node_lps=int(m[12]), heur=int(m[13]), dive=int(m[14]), rows=int(m[15]))
            last = v
            if tr is not None and per_after is None: per_after = v
            continue
        m = NDG.match(l)
        if m: o["ndiag"] = dict(nodes=int(m[1]), lps=int(m[2]), rows=float(m[3]), iters=int(m[4]), lp_secs=float(m[6]), sep_rounds=int(m[7]), cut_secs=float(m[9]))
        m = BR.match(l)
        if m: o["branch"] = dict(sel=int(m[1]), sb_lps=int(m[2]), sb_iters=int(m[3]))
    if tr is not None:
        o["root_t"] = float(tr[1]); o["tree_start_solve"] = float(tr[2]); o["restarts"] = int(tr[3])
    if last is not None:
        o["last"] = last
        if per_after is not None:
            # 木の始めの直後の行は、最初のノードを含みうる (近似)。差を木の反復とする
            tot = lambda v: v["lp"] + v["heur"] + v["dive"]
            o["tree_iters"] = tot(last) - tot(per_after) + per_after["node_it"] + per_after["sb"]
    return o


ROW = re.compile(r"^ ?([A-Za-z]?)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+)%\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+)s\s*$")


def highs(path):
    o = {}
    try: lines = gzip.open(path, "rt").read().splitlines()
    except OSError: return o
    rows = []
    for l in lines:
        m = ROW.match(l)
        if m:
            bb = m[6]
            rows.append(dict(src=m[1], proc=int(m[2]), bb=float(bb) if bb not in ("-inf", "inf") else None, bs=m[7], lpit=int(m[12]), t=float(m[13])))
    root = [r for r in rows if r["proc"] == 0]
    if root:
        r = root[-1]; o["root_t"] = r["t"]; o["root_bound"] = r["bb"]; o["root_iters"] = r["lpit"]
    o["incumbents"] = [(r["t"], r["bs"]) for r in rows if r["src"] and r["src"] not in ("",)]
    o["restarts"] = sum(1 for l in lines if "restarting" in l)
    for l in lines:
        s = l.strip()
        m = re.match(r"^Nodes\s+(\d+)$", s)
        if m: o["nodes"] = int(m[1])
        m = re.match(r"^LP iterations\s+(\d+)$", s)
        if m: o["lp_iters"] = int(m[1])
        m = re.match(r"^(\d+) \((strong br\.|separation|heuristics)\)$", s)
        if m: o[{"strong br.": "sb", "separation": "sep", "heuristics": "heur"}[m[2]]] = int(m[1])
        m = re.match(r"^Timing\s+([0-9.]+)$", s)
        if m: o["time"] = float(m[1])
        m = re.match(r"^P-D integral\s+([0-9.eE+-]+)$", s)
        if m: o["pdi"] = float(m[1])
    if "lp_iters" in o and "root_iters" in o: o["tree_iters"] = o["lp_iters"] - o["root_iters"]
    return o


if __name__ == "__main__":
    import sys, json
    f = sys.argv[1]
    print(json.dumps(ours(f) if "ours" in f else highs(f), indent=1)[:3000])
