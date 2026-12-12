"""ログから段階ごとの時間と大きさを出す (2026-12-01)。gap2_rootcost_20261109/stages.py の段の分け方を使い、次を足す:
- 前処理の後の大きさ: 当方は根の LP より前の最後の「MIP: presolve: rows A -> B, free columns C -> D, nonzeros E -> F」、
  HiGHS は「Presolve reductions: rows R(...); columns C(...); nonzeros N(...)」(無ければ「Solving MIP model with:」の後の 3 行)。
- HiGHS の前処理の秒は「Solving MIP model with」より前の最後の「R rows, C cols, N nonzeros Xs」(秒の単位。Timing の Presolve は再スタートの分を含む)。
- 根の最初の LP: 当方は LP プロービングが根の LP を解いたなら「LP probing: root LP Xs (N iters」(そのときの「root LP」の行は温めた解き直し。この秒は premip から引く)、
  そうでなければ 1 区間目の「solving the root LP」〜「root LP …」。HiGHS は木の表で BestBound が有限かつ LpIters が正の最初の行の時刻と LpIters
  (根の LP が終わらないと、その時刻の後の残りは root_rest に入る)。当方で根の LP が終わらないときは、前段の後の残りを全部 rootlp に数える。
- ノード数・木の秒・ノードあたりの秒。
使い方: python stages.py ログ.gz ... (名前に _ours_ か _highs_)。"""
import gzip, json, re, sys
from pathlib import Path
import importlib.util
_sp = importlib.util.spec_from_file_location("g2stages", Path(__file__).resolve().parents[1] / "gap2_rootcost_20261109/stages.py")
g2 = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(g2)  # 同じ名前の台本なので file から読む

def text(p):
    b = Path(p).read_bytes()
    return (gzip.decompress(b) if p.endswith(".gz") else b).decode(errors="replace")

def _tmp(p):
    t = text(p); q = Path("/tmp") / ("_bh_" + Path(p).name.replace(".gz", ""))
    q.write_text(t); return q, t

def ours(p):
    q, t = _tmp(p)
    try: r = g2.ours(q)
    finally: q.unlink()
    lines = t.splitlines()
    size = None; lpp = None
    for ln in lines:
        if "MIP: solving the root LP" in ln or re.match(r"MIP: root LP [-0-9]", ln): break
        m = re.match(r"MIP: presolve: rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+)", ln)
        if m: size = {"rows": int(m.group(2)), "cols": int(m.group(4)), "nnz": int(m.group(6)), "rows0": int(m.group(1)), "cols0": int(m.group(3)), "nnz0": int(m.group(5))}
        m = re.search(r"MIP: LP probing: root LP ([0-9.]+)s \((\d+) iters", ln)
        if m and lpp is None: lpp = (float(m.group(1)), int(m.group(2)))
    s0 = r["segs"][0]
    rootlp = lpp[0] if lpp else s0["rootlp"]
    rootit = lpp[1] if lpp else s0["lpiters"]
    sm = lambda k: sum(s[k] for s in r["segs"])
    res = r["res"]; nodes = res.get("nodes")
    tree = sm("tree")
    finished_lp = any(re.match(r"MIP: root LP [-0-9]", l) for l in lines) or lpp is not None
    if not finished_lp:  # 根の LP が終わらなかった: 前段の後の残りを全部根の LP に数える
        rootlp = (r["total"] or 0) - r["premip"] - sm("pre"); rootit = None
        s0 = dict(s0, rest=0.0)
        for s in r["segs"]: s["rest"] = 0.0
    return {"total": r["total"], "status": res.get("status"), "nodes": nodes, "size": size,
            "premip": r["premip"] - (lpp[0] if lpp else 0.0), "pre_in": sm("pre"), "pre_detail": r["pre"],
            "rootlp": rootlp, "rootlp_iters": rootit, "rootlp_done": finished_lp, "rootlp_warm": s0["rootlp"] if lpp else 0.0,
            "cuts": sm("cuts"), "rounds": sm("rounds"), "heur": sm("heur"), "bgwait": sm("bgwait"), "rest": sm("rest"),
            "tree": tree, "restarts": len(r["segs"]) - 1, "s_per_node": (tree / nodes) if nodes else None}

def highs(p):
    q, t = _tmp(p)
    try: d = g2.highs(q)
    finally: q.unlink()
    size = None
    m = re.search(r"Presolve reductions: rows (\d+)\(-?\d+\); columns (\d+)\(-?\d+\); nonzeros (\d+)\(", t)
    if m: size = {"rows": int(m.group(1)), "cols": int(m.group(2)), "nnz": int(m.group(3))}
    else:
        m = re.search(r"Solving MIP model with:\s+(\d+) rows\s+(\d+) cols.*?\n\s+(\d+) nonzeros", t, re.S)
        if m: size = {"rows": int(m.group(1)), "cols": int(m.group(2)), "nnz": int(m.group(3))}
    rootlp = rootit = None
    for ln in t.splitlines():
        m = re.match(r"^ ([A-Za-z ]) +(\d+) +(\d+) +(\d+) +[0-9.]+% +(\S+) +(\S+) +\S+ +\d+ +\d+ +\d+ +(\d+) +([0-9.]+)s$", ln)
        if m and m.group(5) not in ("-inf", "inf") and int(m.group(7)) > 0:
            rootlp, rootit = float(m.group(8)), int(m.group(7)); break
    res = json.loads([l for l in t.splitlines() if l.startswith("{")][-1]) if "{" in t else {}
    tot = res.get("time", d.get("total"))
    # 最初の前処理の秒: 「Solving MIP model with」より前の最後の「R rows, C cols, N nonzeros Xs」(Timing の Presolve は再スタートの分も足すので使わない)
    pre = 0.0
    for ln in t.split("Solving MIP model with")[0].splitlines():
        m = re.match(r"^\d+ rows, \d+ cols, \d+ nonzeros ([0-9.]+)s$", ln.strip())
        if m: pre = float(m.group(1))
    rootend = d.get("rootend") or tot
    nodes = res.get("nodes", d.get("nodes"))
    tree = max(0.0, (tot or 0) - rootend) if d.get("rootend") else 0.0
    return {"total": tot, "status": res.get("status"), "nodes": nodes, "size": size, "presolve": pre,
            "rootlp": (rootlp - pre) if rootlp is not None else None, "rootlp_end": rootlp, "rootlp_iters": rootit,
            "root_rest": (rootend - rootlp) if rootlp is not None else None, "rootend": d.get("rootend"), "tree": tree,
            "submip": d.get("submip_solve"), "lpit": d.get("lpit"), "sepit": d.get("sepit"), "heurit": d.get("heurit"), "sbit": d.get("sbit"),
            "restarts": d.get("restarts"), "s_per_node": (tree / (nodes - 1)) if nodes and nodes > 1 else None}

if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, json.dumps(highs(p) if "_highs_" in p else ours(p), ensure_ascii=False, default=lambda x: round(x, 2)))
