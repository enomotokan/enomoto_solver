"""HiGHS だけが再スタートする問題 (gapsplit の 33 問) の理由を分ける。python3 hd.py → hd.json と標準出力の表。

当方: logs/hd/<問題>.log.gz (run.py hd、今の版で最初の根の判定まで)。
- 前処理の後の自由な列 (SHRINK presolve end: restart 0 の free columns)、根の終わりの暫定解と下界、
- restart check の新たな固定と閾値、ROOTRESTART2 tree work (木の手間の見込みとその理由)、ROOTRESTART2 end (見込み w·s と手間 C、判定)。
HiGHS: analysis/gapsplit_20261221/logs/<問題>_highs.log.gz (同じ 1T・600 秒)。
- 前処理の後の列 (Presolve reductions の columns)、最初の再スタートの直前の行 (ノード・下界・暫定解・秒)、inactive の割合、再スタート後の列。

分け方 (上から順に当てはめる):
- (t) HiGHS の最初の再スタートが木の中 (処理したノード > 0): 根の判定の比べではない。
- (c) HiGHS の再スタート後の列が、当方の前処理の後の自由な列以上: HiGHS は再スタートで当方の前処理に追い付いているだけ。
- (a) 当方の根の終わりの暫定解のギャップが、HiGHS の再スタート時のギャップの 2 倍を越える (暫定解なしを含む): 良い暫定解がなく固定が進まない。
- (b1) 残りのうち、新たな固定が閾値以上なのに ROOTRESTART2 の釣り合い (w·s < C) で見送った。
- (b2) 残りのうち、新たな固定が閾値に届かない (HiGHS は根の中のプロービング・clique 表の代入も inactive に数える)。
  ここで「2 倍」は分類のための線で、提案の中の値ではない。
"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
HL = D.parent / "gapsplit_20261221" / "logs"
T = re.compile(r"^\[\s*([0-9.]+)\] (.*)$")


def num(s):
    s = s.strip(",")
    if s.startswith("Some(") and s.endswith(")"): s = s[5:-1]
    try: return float(s)
    except ValueError: return None


def gap(ub, lb):
    if ub is None or lb is None: return float("inf")
    return abs(ub - lb) / max(abs(ub), abs(lb), 1.0)


def ours(p):
    o = dict()
    try: lines = list(gzip.open(D / "logs" / "hd" / f"{p}.log.gz", "rt", errors="replace"))
    except (OSError, EOFError): return None
    for line in lines:
        m = T.match(line)
        if not m: continue
        t, s = float(m.group(1)), m.group(2)
        if (mm := re.match(r"MIP: SHRINK presolve end: restart 0, .* free columns (\d+) of (\d+)", s)) and "free" not in o:
            o.update(free=int(mm.group(1)), n=int(mm.group(2)), t_pre=t)
        elif (mm := re.match(r"MIP: cut loop done: .* obj (\S+) -> (\S+)", s)) and "lb" not in o:
            o["lb"] = num(mm.group(2))
        elif (mm := re.match(r"MIP: after root heuristics: incumbent (\S+)", s)):
            o["inc"] = num(mm.group(1)) if mm.group(1) != "None" else None
        elif (mm := re.match(r"MIP: restart check: newly fixed (\d+), integer columns (\d+), free at the root (\d+), threshold ([0-9.]+)", s)):
            o.update(newly=int(mm.group(1)), nint=int(mm.group(2)), free_root=int(mm.group(3)), thr=float(mm.group(4)), t_check=t)
        elif (mm := re.match(r"MIP: ROOTRESTART2 tree work: ([0-9.]+)s \(([^;]+);", s)):
            o.update(w=float(mm.group(1)), why=mm.group(2))
        elif (mm := re.match(r"MIP: ROOTRESTART2 end: next stage ([0-9.]+)s x shrink ([0-9.]+) vs restart cost ([0-9.]+)s .*sigmoid ([0-9.]+) -> restart (\w+)", s)):
            o.update(rr_w=float(mm.group(1)), rr_s=float(mm.group(2)), rr_c=float(mm.group(3)), rr_sig=float(mm.group(4)), rr_go=mm.group(5) == "true")
        elif s.startswith("MIP: restart 1 ("): o["restarted"] = True; o["t_dec"] = t
        elif s.startswith("TRSTAT: tree start"):
            o["t_dec"] = t
            if (mm := re.search(r" lb (\S+) ub (\S+)", s)):
                o.setdefault("lb", num(mm.group(1))); o["ub_tree"] = num(mm.group(2))
    if o.get("inc") is None and o.get("ub_tree") is not None and o["ub_tree"] < 1e300: o["inc"] = o["ub_tree"]
    return o


def highs(p):
    h = dict()
    try: lines = list(gzip.open(HL / f"{p}_highs.log.gz", "rt", errors="replace"))
    except (OSError, EOFError): return None
    prev = None
    for s in lines:
        if (mm := re.match(r"Presolve reductions: rows \d+\(-?\d+\); columns (\d+)", s)): h["cols"] = int(mm.group(1))
        elif (mm := re.match(r"\s*\S?\s+(\d+)\s+(\d+)\s+(\d+)\s+[0-9.]+%\s+(\S+)\s+(\S+)\s+\S+\s+.*\s([0-9.]+)s\s*$", s)):
            prev = dict(nodes=int(mm.group(1)), lb=num(mm.group(4)), ub=num(mm.group(5)), t=float(mm.group(6)))
        elif (mm := re.match(r"([0-9.]+)% inactive integer columns, restarting", s)) and "pct" not in h:
            h.update(pct=float(mm.group(1)), at=prev)
        elif (mm := re.match(r"Model after restart has \d+ rows, (\d+) cols", s)) and "after" not in h:
            h["after"] = int(mm.group(1))
    return h


rows = {}
for o in json.load(open(D / "count_gapsplit.json")):
    if not (o["highs"] > 0 and o["shrink_max"] == 0): continue
    p = o["problem"]; a = ours(p); h = highs(p)
    if a is None or h is None or "pct" not in h:
        rows[p] = dict(cls="?", ours=a, highs=h); continue
    at = h.get("at") or {}
    g_h = gap(at.get("ub"), at.get("lb")); g_o = gap(a.get("inc"), a.get("lb"))
    if a.get("restarted"): cls = "r"  # 今の版では当方も再スタートする
    elif at.get("nodes", 0) > 0: cls = "t"
    elif h.get("after") is not None and a.get("free") is not None and h["after"] >= a["free"]: cls = "c"
    elif g_o > 2 * g_h or (g_o == float("inf") and g_h != g_h): cls = "a"
    elif a.get("newly") is not None and a.get("thr") is not None and a["newly"] >= a["thr"]: cls = "b1"
    else: cls = "b2"
    rows[p] = dict(cls=cls, ours=a, highs=h, gap_ours=g_o, gap_highs=g_h)
# gapsplit の実時間 (同じ 1T・600 秒、当方は gapsplit のときの版)
G = {}
for f in sorted((D.parent / "gapsplit_20261221").glob("res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l); G.setdefault(r["problem"], {})[r["solver"]] = r["result"]
for p, r in rows.items():
    g = G.get(p, {})
    r["time_ours"] = (g.get("ours") or {}).get("time"); r["time_highs"] = (g.get("highs") or {}).get("time")
    r["st_ours"] = (g.get("ours") or {}).get("status"); r["st_highs"] = (g.get("highs") or {}).get("status")
json.dump(rows, open(D / "hd.json", "w"), ensure_ascii=False, indent=0)
f = lambda v, k=".3g": "-" if v is None else (("∞" if v == float("inf") else format(v, k)) if isinstance(v, float) else str(v))
print("| 問題 | 分類 | 当方: 前処理後の自由な列 | 新たな固定 / 閾値 | 木の手間 w (理由) | w·s 対 C (判定) | 暫定解のギャップ | HiGHS: 前処理後の列 → 再スタート後 | inactive | HiGHS のギャップ (秒、ノード) | gapsplit の秒 当方 / HiGHS |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for p, r in sorted(rows.items(), key=lambda x: (x[1]["cls"], x[0])):
    a = r["ours"] or {}; h = r["highs"] or {}; at = h.get("at") or {}
    ws = None if a.get("rr_w") is None else a["rr_w"] * a["rr_s"]
    print(f"| {p} | {r['cls']} | {f(a.get('free'))} | {f(a.get('newly'))} / {f(a.get('thr'))} | {f(a.get('w'))} ({a.get('why', '-')}) | {f(ws)} 対 {f(a.get('rr_c'))} ({a.get('rr_go', '-')}) | {f(r.get('gap_ours'))} | {f(h.get('cols'))} → {f(h.get('after'))} | {f(h.get('pct'))}% | {f(r.get('gap_highs'))} ({f(at.get('t'))} 秒、{f(at.get('nodes'))}) | {f(r.get('time_ours'), '.1f')} / {f(r.get('time_highs'), '.1f')} |")
from collections import Counter
print()
print(dict(Counter(r["cls"] for r in rows.values())))
