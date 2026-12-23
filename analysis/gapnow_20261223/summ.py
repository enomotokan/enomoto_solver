"""gapnow の集計 (gapsplit_20261221/summ.py の写しを直したもの。違い: res.jsonl と res_fixed.jsonl を読む、
重みは log((当方+10)/(HiGHS+10))、比 1.5 以上だけを主因分けに入れる)。res*.jsonl と logs/ から、問題ごとに両ソルバーの根・木・ノードの値を並べ、
時間の差を「根の時間」「ノードの数」「1 ノードの時間」に分け、主因を 1 つ付ける。
  python3 summ.py            → summ.md (表) と summ.json
分け方 (HiGHS が解いた問題、T = 解けた時間、解けなければ 600 秒で打ち切りの下限):
  ΔT = (root_o − root_h) + (n_o − n_h)·pn_h + n_o·(pn_o − pn_h)   (pn = 木の時間 / ノード数、恒等式で厳密に分かれる)
  1 ノードの比は さらに (反復 / ノード の比) × (1 反復の時間 の比) に分ける (対数で足し算)。
主因 (解析の目安。閾値はこの集計の読み方で、ソルバーの機構ではない):
  (r) 根の時間が差の最大の項
  (a) ノードの数の項が最大で、当方の根の界が HiGHS より最適値から 2 倍以上遠い (前処理・切除)
  (b) ノードの数の項が最大で、根の界が同程度 (分枝・ノード選択・木の切除・伝播)
  (c) 1 ノードの時間の項が最大 (反復が多い・1 反復が遅い・行が多い)
  (d) 当方の界は HiGHS の最適値に届いているのに 当方の暫定解が悪い / ない (主問題側の探索)
両方解けない問題: 最良の既知の値 ref (両者の暫定解のよい方) に対して、界の側の遅れ |ref−lb_o|−|ref−lb_h| と
  暫定解の側の遅れ |inc_o−ref| を比べ、暫定解の側が大きければ (d)、界の側なら 根の界の差が半分以上を占めれば (a)、
  ノードの数が HiGHS の半分未満なら (c)、それ以外は (b)。"""
import glob, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parse

D = os.path.dirname(os.path.abspath(__file__))
TL = 600.0


def load():
    R = {}
    for f in (os.path.join(D, "res.jsonl"), os.path.join(D, "res_fixed.jsonl")):
        if not os.path.exists(f): continue
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            R.setdefault(r["problem"], {})[r["solver"]] = r
    return R


def solved(st):
    s = (st or "").lower()
    return s in ("optimal", "infeasible")


def side(o, h):
    """目的の向き: 最小化なら +1。界と暫定解の並びから決める。"""
    for r in (o, h):
        ob, bd = r.get("objective"), r.get("bound")
        if ob is not None and bd is not None and abs(ob - bd) > 1e-9 * max(1, abs(ob)):
            return 1 if bd < ob else -1
    return 1


def rgap(inc, lb):
    if inc is None or lb is None: return None
    return abs(inc - lb) / max(abs(inc), 1e-9) if inc != 0 else abs(inc - lb)


def one(p, ro, rh, groups):
    o, h = ro["result"], rh["result"]
    lo = parse.ours(os.path.join(D, "logs", f"{p}_ours.log.gz"))
    lh = parse.highs(os.path.join(D, "logs", f"{p}_highs.log.gz"))
    so, sh = solved(o.get("status")), solved(h.get("status"))
    To = o["time"] if so else TL; Th = h["time"] if sh else TL
    To = min(To, TL); Th = min(Th, TL)
    sg = side(o, h)
    no, nh = max(o.get("nodes") or 0, 0), max(h.get("nodes") or 0, 0)
    root_o = lo.get("root_t", To) if lo.get("root_t") is not None else To
    root_h = lh.get("root_t", Th) if lh.get("root_t") is not None else Th
    root_o, root_h = min(root_o, To), min(root_h, Th)
    rb_o = o.get("root_bound"); rb_h = lh.get("root_bound")
    tr_o, tr_h = To - root_o, Th - root_h
    pn_o = tr_o / no if no > 0 else None; pn_h = tr_h / nh if nh > 0 else None
    it_o, it_h = lo.get("tree_iters"), lh.get("tree_iters")
    ipn_o = it_o / no if it_o is not None and no > 0 else None
    ipn_h = it_h / nh if it_h is not None and nh > 0 else None
    tpi_o = tr_o / it_o if it_o else None; tpi_h = tr_h / it_h if it_h else None
    rows_o = (lo.get("ndiag") or {}).get("rows")
    e = dict(problem=p, group=groups.get(p, "?"), so=so, sh=sh, To=To, Th=Th, st_o=o.get("status"), st_h=h.get("status"),
             obj_o=o.get("objective"), obj_h=h.get("objective"), lb_o=o.get("bound"), lb_h=h.get("bound"),
             root_o=root_o, root_h=root_h, rb_o=rb_o, rb_h=rb_h, n_o=no, n_h=nh, pn_o=pn_o, pn_h=pn_h,
             ipn_o=ipn_o, ipn_h=ipn_h, tpi_o=tpi_o, tpi_h=tpi_h, rows_o=rows_o, restarts_o=lo.get("restarts"), restarts_h=lh.get("restarts"),
             sb_o=(lo.get("last") or {}).get("sb"), sb_h=lh.get("sb"), sbsec_o=(lo.get("last") or {}).get("sb_secs"))
    # 答えの食い違い (両方解けたのに値が違う)
    if so and sh and o.get("objective") is not None and h.get("objective") is not None:
        if abs(o["objective"] - h["objective"]) > 1e-6 * max(1, abs(h["objective"])):
            e["mismatch"] = True
    if sh and (To + 10) / (Th + 10) < 1.5:
        e["kind"] = "near"      # 比 1.5 未満 (当方が速いものも含む)
    elif sh and not (so and To <= Th):
        # HiGHS が解いて当方が遅い / 解けない
        opt = h.get("objective")
        e["kind"] = "highs_solved"
        e["dT"] = To - Th
        e["w"] = math.log((To + 10) / (Th + 10))   # 重み = 時間の比の対数 (当方が解けなければ 600 秒での下限)
        d_root = root_o - root_h
        if pn_h is not None and nh > 1:
            d_nodes = (no - nh) * pn_h; d_pn = no * (pn_o - pn_h) if pn_o is not None else 0.0
        else:
            # HiGHS が根で解いた (ノード 1 以下): 当方の木の時間は全部ノードの数の項
            d_nodes = tr_o - tr_h; d_pn = 0.0
        e.update(d_root=d_root, d_nodes=d_nodes, d_pn=d_pn)
        # 根の界: 最適値からの距離
        ga_o = abs(opt - rb_o) if opt is not None and rb_o is not None else None
        ga_h = abs(opt - rb_h) if opt is not None and rb_h is not None else None
        e.update(rgap_o=ga_o, rgap_h=ga_h)
        # (d): 当方が解けず、界は HiGHS の最適値に届く (1e-6 相対) のに暫定解が悪い / ない
        lb_ok = (opt is not None and o.get("bound") is not None and sg * (o["bound"] - opt) >= -1e-6 * max(1, abs(opt)))
        if not so and lb_ok and (o.get("objective") is None or abs(o["objective"] - opt) > 1e-6 * max(1, abs(opt))):
            c = "d"
        else:
            big = max((d_root, "r"), (d_nodes, "n"), (d_pn, "c"))
            if big[1] == "r": c = "r"
            elif big[1] == "c": c = "c"
            else:
                tol = 1e-6 * max(1, abs(opt or 0))
                if ga_o is not None and ga_h is not None and ga_o > 2 * ga_h + tol: c = "a"
                else: c = "b"
        e["cause"] = c
    elif not so and not sh:
        e["kind"] = "both_unsolved"
        incs = [v for v in (o.get("objective"), h.get("objective")) if v is not None]
        ref = (min(incs) if sg > 0 else max(incs)) if incs else None
        e["gap_o"] = rgap(o.get("objective"), o.get("bound")); e["gap_h"] = rgap(h.get("objective"), h.get("bound"))
        if ref is not None and o.get("bound") is not None and h.get("bound") is not None:
            dd = abs(ref - o["bound"]) - abs(ref - h["bound"])            # 界の側の遅れ
            dp = abs(o["objective"] - ref) if o.get("objective") is not None else float("inf")  # 暫定解の側の遅れ
            e.update(dual_def=dd, prim_def=dp)
            sc = max(abs(ref), 1e-9)
            e["w"] = max(dd, 0) / sc + (min(dp, abs(ref - o["bound"])) / sc if dp != float("inf") else 1.0)
            if dp > max(dd, 0): c = "d"
            else:
                drb = abs(ref - rb_o) - abs(ref - rb_h) if rb_o is not None and rb_h is not None else None
                if drb is not None and drb >= 0.5 * dd: c = "a"
                elif nh > 0 and no < 0.5 * nh: c = "c"
                else: c = "b"
            e["cause"] = c
        else:
            e["cause"] = "?"; e["w"] = 0.0
    else:
        e["kind"] = "ours_ok"   # 当方が速い / 当方だけ解けた
    return e


def f(x, n=3):
    if x is None: return "-"
    if isinstance(x, bool): return "y" if x else "n"
    if isinstance(x, int): return str(x)
    if abs(x) >= 1e5 or (abs(x) < 1e-3 and x != 0): return f"{x:.{n-1}e}"
    return f"{x:.{n}g}" if abs(x) < 1000 else f"{x:.0f}"


def main():
    groups = {x["problem"]: g for g in ("problems", "fixed") for x in json.load(open(os.path.join(D, g + ".json")))}
    R = load()
    E = [one(p, v["ours"], v["highs"], groups) for p, v in sorted(R.items()) if "ours" in v and "highs" in v]
    json.dump(E, open(os.path.join(D, "summ.json"), "w"), indent=0)
    out = []
    hs = [e for e in E if e["kind"] == "highs_solved"]
    bu = [e for e in E if e["kind"] == "both_unsolved"]
    ok = [e for e in E if e["kind"] in ("ours_ok", "near")]
    out.append(f"問題 {len(E)} (HiGHS が解いて比 1.5 以上 {len(hs)}、両方解けない {len(bu)}、比 1.5 未満 {len(ok)})\n")
    mm = [e["problem"] for e in E if e.get("mismatch")]
    out.append(f"答えの食い違い: {mm if mm else 'なし'}\n")
    out.append("## HiGHS が解いた問題 (時間 s、pn = 木の時間/ノード ms、ipn = 木の反復/ノード、tpi = 木の時間/反復 µs)\n")
    out.append("| 問題 | 重み | T 当/H | 根 s 当/H | 根の界の最適値からの距離 当/H | ノード 当/H | pn 当/H | ipn 当/H | tpi 当/H | Δ根 | Δノード数 | Δ1ノード | 主因 |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    ms = lambda x: None if x is None else x * 1e3
    us = lambda x: None if x is None else x * 1e6
    for e in sorted(hs, key=lambda e: -e["w"]):
        out.append(f"| {e['problem']} | {e['w']:.2f} | {f(e['To'])}{'' if e['so'] else '+'}/{f(e['Th'])} | {f(e['root_o'])}/{f(e['root_h'])} | {f(e['rgap_o'])}/{f(e['rgap_h'])} | {e['n_o']}/{e['n_h']} | {f(ms(e['pn_o']))}/{f(ms(e['pn_h']))} | {f(e['ipn_o'])}/{f(e['ipn_h'])} | {f(us(e['tpi_o']))}/{f(us(e['tpi_h']))} | {f(e['d_root'])} | {f(e['d_nodes'])} | {f(e['d_pn'])} | {e['cause']} |")
    out.append("\n(T の + は 600 秒で打ち切り。差は下限)\n")
    # 群ごと
    out.append("### 主因ごと (HiGHS が解いた問題)\n")
    out.append("| 主因 | 数 | 重み (log 時間比) の和 | ΔT 秒の和 | Δ根 の和 | Δノード数 の和 | Δ1ノード の和 |")
    out.append("|---|---|---|---|---|---|---|")
    for c in "rabcd":
        g = [e for e in hs if e["cause"] == c]
        out.append(f"| {c} | {len(g)} | {sum(e['w'] for e in g):.2f} | {sum(e['dT'] for e in g):.0f} | {sum(e['d_root'] for e in g):.0f} | {sum(e['d_nodes'] for e in g):.0f} | {sum(e['d_pn'] for e in g):.0f} |")
    out.append(f"| 計 | {len(hs)} | {sum(e['w'] for e in hs):.2f} | {sum(e['dT'] for e in hs):.0f} | {sum(e['d_root'] for e in hs):.0f} | {sum(e['d_nodes'] for e in hs):.0f} | {sum(e['d_pn'] for e in hs):.0f} |\n")
    # 1 ノードの比の内訳 (幾何平均)
    pr = [e for e in hs if e["pn_o"] and e["pn_h"] and e["ipn_o"] and e["ipn_h"]]
    if pr:
        gm = lambda xs: math.exp(sum(math.log(x) for x in xs) / len(xs))
        out.append(f"1 ノードの時間の比 (当/H) の幾何平均 {gm([e['pn_o']/e['pn_h'] for e in pr]):.2f} = 反復/ノード の比 {gm([e['ipn_o']/e['ipn_h'] for e in pr]):.2f} × 1 反復の時間の比 {gm([e['tpi_o']/e['tpi_h'] for e in pr]):.2f} ({len(pr)} 問、木のある問題)\n")
        out.append(f"ノードの数の比 (当/H) の幾何平均 {gm([max(e['n_o'],1)/max(e['n_h'],1) for e in hs]):.2f} ({len(hs)} 問)\n")
    out.append("## 両方解けない問題 (600 秒の時点)\n")
    out.append("| 問題 | 群 | ギャップ 当/H | 界 当/H | 暫定解 当/H | 根の界 当/H | ノード 当/H | pn ms 当/H | ipn 当/H | tpi µs 当/H | 界の側の遅れ | 暫定解の側の遅れ | 主因 |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for e in sorted(bu, key=lambda e: -e["w"]):
        out.append(f"| {e['problem']} | {e['group']} | {f(e['gap_o'])}/{f(e['gap_h'])} | {f(e['lb_o'],6)}/{f(e['lb_h'],6)} | {f(e['obj_o'],6)}/{f(e['obj_h'],6)} | {f(e['rb_o'],6)}/{f(e['rb_h'],6)} | {e['n_o']}/{e['n_h']} | {f(ms(e['pn_o']))}/{f(ms(e['pn_h']))} | {f(e['ipn_o'])}/{f(e['ipn_h'])} | {f(us(e['tpi_o']))}/{f(us(e['tpi_h']))} | {f(e.get('dual_def'))} | {f(e.get('prim_def'))} | {e['cause']} |")
    out.append("\n| 主因 | 数 | 重み の和 |")
    out.append("|---|---|---|")
    for c in "abcd?":
        g = [e for e in bu if e["cause"] == c]
        if g: out.append(f"| {c} | {len(g)} | {sum(e['w'] for e in g):.2f} |")
    if ok:
        out.append("\n## 比 1.5 未満 (今回の測定で)\n")
        out.append(", ".join(f"{e['problem']} ({f(e['To'])}{'' if e['so'] else '+'}/{f(e['Th'])}{'' if e['sh'] else '+'})" for e in ok))
    open(os.path.join(D, "summ.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
