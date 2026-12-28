"""HGAP2 の原因分け。res.jsonl と logs/ から、問題・並びごとに当方と HiGHS の根・木・ノード・解の時刻を並べ、
主因を 1 つ付ける。ログの読み取りは gapnow_20261223/parse.py を使う。  python3 diag.py → diag.md
残り: 2 通りの並びとも「比 (当方+10)/(HiGHS+10) が 2 以上、または HiGHS だけが解けた」問題 (解けないものは 300 秒)。
根の時間: 当方は最初の木の始めの秒 + 木の中の再スタートの後の根の秒 (TRSTAT の solve)。HiGHS は gapnow と同じ (Proc が 0 の最後の行)。
根の界: 当方は結果の root_bound、HiGHS は最後の再スタートの後で Proc が 1 以上になった最初の行の BestBound (根のカットを終えた界)。
主因 (読み方の目安。閾値は集計の都合で、ソルバーの機構ではない):
  当方が 300 秒で解けないとき: 界の側の残り |opt−lb| と解の側の残り |inc−opt| の大きい方 (解、または 界a・界b)。両方残れば + を付ける
  解 (解の遅さ): 当方が HiGHS の最適値に届いた時刻 t_opt (届かなければ 300) が HiGHS の解けた時間より遅く、
                 かつ t_opt が当方の時間の半分以上 (遅れの大半が最適解を見つける前)
  それ以外は ΔT = Δ根 + Δノード数 + Δ1ノード (gapnow と同じ恒等式) の最大の項で
  根 (根の重さ): Δ根が最大
  界 (下界の遅さ): Δノード数が最大。根の界の最適値からの距離が HiGHS の 2 倍より大きければ 界a (根の界)、そうでなければ 界b (木)
  速 (木のノードの速さ): Δ1ノードが最大"""
import gzip, json, math, os, re, sys
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(D, "..", "gapnow_20261223"))
import parse
TL = 300.0
TRS = re.compile(r"^TRSTAT: tree start outer ([0-9.]+) solve ([0-9.]+)")
ROWH = parse.ROW


def root_ours(path):
    """根の時間: 最初の木の始め (外側の秒) + 木の中の再スタートの後の根の秒 (各 TRSTAT の solve) の和、と木の中の再スタートの回数。"""
    try: ls = gzip.open(path, "rt").read().splitlines()
    except OSError: return None, 0
    v = [(float(m[1]), float(m[2])) for m in (TRS.match(l) for l in ls) if m]
    if not v: return None, 0
    return v[0][0] + sum(b for a, b in v[1:]), len(v) - 1


def root_bound_highs(path, lh, nodes):
    """HiGHS の根の界: gapnow と同じ Proc が 0 の最後の行の BestBound。ただし HiGHS のノードが 3 以下なら根でほぼ閉じたので
    最後の再スタートの後で Proc が 1 以上になった最初の行の BestBound (根を終えた界)。"""
    if nodes > 3: return lh.get("root_bound")
    try: ls = gzip.open(path, "rt").read().splitlines()
    except OSError: return lh.get("root_bound")
    last_rs = max([i for i, l in enumerate(ls) if "restarting" in l], default=-1)
    rows = [(int(m[2]), m[6]) for m in (ROWH.match(l) for l in ls[last_rs + 1:]) if m]
    for proc, bb in rows:
        if proc >= 1: return float(bb) if bb not in ("-inf", "inf") else None
    return lh.get("root_bound")


INC = re.compile(r"^MIP: new incumbent (\S+) at node \d+ \(([0-9.]+)s\) \[(.+)\]")


def inc_ours(path):
    try: return [(float(m[2]), float(m[1]), m[3]) for m in (INC.match(l) for l in gzip.open(path, "rt").read().splitlines()) if m]
    except OSError: return []


def solved(st): return (st or "").lower() in ("optimal", "infeasible")


def one(p, perm, ro, rh):
    o, h = ro["result"], rh["result"]
    lo = parse.ours(os.path.join(D, "logs", f"{p}_p{perm}_ours.log.gz"))
    lh = parse.highs(os.path.join(D, "logs", f"{p}_p{perm}_highs.log.gz"))
    so, sh = solved(o.get("status")), solved(h.get("status"))
    To = min(o["time"], TL) if so else TL; Th = min(h["time"], TL) if sh else TL
    e = dict(problem=p, perm=perm, so=so, sh=sh, To=To, Th=Th, r=(To + 10) / (Th + 10))
    opt = h.get("objective") if sh else None
    if opt is None and so: opt = o.get("objective")
    incs = inc_ours(os.path.join(D, "logs", f"{p}_p{perm}_ours.log.gz"))
    tol = 1e-6 * max(1, abs(opt or 0))
    t_opt = next((t for t, v, s in incs if opt is not None and abs(v - opt) <= tol), None)
    src_opt = next((s for t, v, s in incs if opt is not None and abs(v - opt) <= tol), None)
    if t_opt is None and so and opt is not None: t_opt = 0.0  # 前処理で決まる等、表に出ない
    hrows = []
    try: hrows = [m for m in (ROWH.match(l) for l in gzip.open(os.path.join(D, "logs", f"{p}_p{perm}_highs.log.gz"), "rt")) if m]
    except OSError: pass
    hit = next(((r[1] or "?", float(r[13])) for r in hrows if hrows and r[7] == hrows[-1][7] and r[7] != "inf"), None)
    e.update(h_src=hit[0] if hit else None, h_t=hit[1] if hit else None)
    e.update(t_opt=t_opt, src_opt=src_opt, first=o.get("first_solution_time"))
    rt, nrs = root_ours(os.path.join(D, "logs", f"{p}_p{perm}_ours.log.gz"))
    root_o = min(rt if rt is not None else To, To)
    root_h = min(lh.get("root_t") if lh.get("root_t") is not None else Th, Th)
    no, nh = max(o.get("nodes") or 0, 0), max(h.get("nodes") or 0, 0)
    tr_o, tr_h = To - root_o, Th - root_h
    pn_o = tr_o / no if no else None; pn_h = tr_h / nh if nh else None
    rb_o, rb_h = o.get("root_bound"), root_bound_highs(os.path.join(D, "logs", f"{p}_p{perm}_highs.log.gz"), lh, nh)
    ga_o = abs(opt - rb_o) if opt is not None and rb_o is not None else None
    ga_h = abs(opt - rb_h) if opt is not None and rb_h is not None else None
    e.update(root_o=root_o, root_h=root_h, n_o=no, n_h=nh, pn_o=pn_o, pn_h=pn_h, ga_o=ga_o, ga_h=ga_h,
             restarts_o=nrs, restarts_h=lh.get("restarts"))
    d_root = root_o - root_h
    if pn_h is not None and nh > 1:
        d_nodes = (no - nh) * pn_h; d_pn = no * (pn_o - pn_h) if pn_o is not None else 0.0
    else:
        d_nodes = tr_o - tr_h; d_pn = 0.0
    e.update(d_root=d_root, d_nodes=d_nodes, d_pn=d_pn)
    to = t_opt if t_opt is not None else TL
    # 当方が解けなかったとき: 300 秒での界の側の残り |opt−lb| と 解の側の残り |inc−opt| を比べる
    lb, inc = o.get("bound"), o.get("objective")
    dg = abs(opt - lb) if opt is not None and lb is not None and math.isfinite(lb) else None
    pg = (abs(inc - opt) if inc is not None else float("inf")) if opt is not None else None
    e.update(dg=dg, pg=pg)
    if not so and dg is not None and pg is not None:
        if pg > dg: c = "解"
        else: c = "界a" if ga_o is not None and ga_h is not None and ga_o > 2 * ga_h + tol else "界b"
        if pg > tol and dg > tol: c += "+"   # 両方とも残る
    elif to > Th and to >= 0.5 * To: c = "解"
    else:
        big = max((d_root, "根"), (d_nodes, "界"), (d_pn, "速"))[1]
        if big == "界":
            c = "界a" if ga_o is not None and ga_h is not None and ga_o > 2 * ga_h + tol else "界b"
        else: c = big
    e["cause"] = c
    return e


def f(x, n=3):
    if x is None: return "-"
    if isinstance(x, int): return str(x)
    if abs(x) >= 1e5 or (abs(x) < 1e-3 and x != 0): return f"{x:.{n-1}e}"
    return f"{x:.{n}g}" if abs(x) < 1000 else f"{x:.0f}"


def main():
    R = {}
    for l in open(os.path.join(D, "res.jsonl")):
        r = json.loads(l); R.setdefault((r["problem"], r["perm"]), {})[r["solver"]] = r
    names = json.load(open(os.path.join(D, "problems.json")))
    names = [x if isinstance(x, str) else x.get("name") or x.get("problem") for x in names]
    E, left, todo = {}, [], []
    for p in names:
        es = [one(p, k, R[(p, k)]["ours"], R[(p, k)]["highs"]) for k in (0, 1) if len(R.get((p, k), {})) == 2]
        if len(es) < 2: todo.append(p); continue
        E[p] = es
        if all(e["r"] >= 2 or (e["sh"] and not e["so"]) for e in es): left.append(p)
    json.dump(E, open(os.path.join(D, "diag.json"), "w"), indent=0, ensure_ascii=False)
    out = [f"測った問題 {len(E)}、残り {len(left)}、未測 {len(todo)}\n",
           "| 問題 | 並び | T 当/H | 比 | t_opt 当 (出所) | HiGHS 最終解 秒 (出所) | 根 s 当/H | 根の界の距離 当/H | 木の再スタート 当/H | ノード 当/H | 1ノード ms 当/H | Δ根 | Δノード数 | Δ1ノード | 300 秒の残り 界/解 | 主因 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    ms = lambda x: None if x is None else x * 1e3
    for p in left:
        for e in E[p]:
            out.append(f"| {p} | {'×1' if e['perm'] == 0 else 'q1'} | {f(e['To'])}{'' if e['so'] else '+'}/{f(e['Th'])}{'' if e['sh'] else '+'} | {e['r']:.2f} | {f(e['t_opt'])} ({e['src_opt'] or '-'}) | {f(e['h_t'])} ({e['h_src'] or '-'}) | {f(e['root_o'])}/{f(e['root_h'])} | {f(e['ga_o'])}/{f(e['ga_h'])} | {e['restarts_o']}/{e['restarts_h']} | {e['n_o']}/{e['n_h']} | {f(ms(e['pn_o']))}/{f(ms(e['pn_h']))} | {f(e['d_root'])} | {f(e['d_nodes'])} | {f(e['d_pn'])} | {f(e.get('dg')) if not e['so'] else ''}/{f(e.get('pg')) if not e['so'] else ''} | {e['cause']} |")
    out.append("\n(T の + は 300 秒で打ち切り。t_opt は HiGHS の最適値に当方が届いた時刻、- は届かず。主因の + は 300 秒で界と解の両方が残る。HiGHS の出所: L = サブ MIP、T = ノードの LP、J = FJ、B = 分枝、R = 乱択丸め)\n")
    out.append("残りでない問題: " + "、".join(f"{p} ({'/'.join(f'{e['r']:.2f}' for e in E[p])})" for p in E if p not in left) + "\n")
    if todo: out.append("未測: " + "、".join(todo) + "\n")
    open(os.path.join(D, "diag.md"), "w").write("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__": main()
