"""段 A の集計: res_a_*.jsonl → summ_a.md。問題ごとに根の sub-MIP を並べ、最適値 (gapsplit の HiGHS の値) に届いたかを見る。
osub = 当方の sub-MIP の形 (元の回の再現)、hsub = HiGHS の solveSubMip の設定、hfull = HiGHS の既定 (30 秒)、oout = 当方を外側の求解として (30 秒)。
値の欄: * は最適値 (相対 1e-6)、+ は打ち切り値より良い (暫定解を良くする) 解。"""
import glob, json, os, re
D = os.path.dirname(os.path.abspath(__file__))
G = {e["problem"]: e for e in json.load(open(os.path.join(D, "../gapsplit_20261221/summ.json")))}
R = {}
for f in sorted(glob.glob(os.path.join(D, "res_a_*.jsonl"))):
    for l in open(f):
        r = json.loads(l); R.setdefault(r["problem"], []).append(r)
def kind(log):
    if not log: return "?"
    return "-"
def mark(v, opt, pl):
    if v is None: return "-"
    s = f"{v:.6g}"
    if opt is not None and abs(v - opt) <= 1e-6 * max(1, abs(opt)): return s + "*"
    if pl is not None and v < pl - 1e-9 * max(1, abs(pl)): return s + "+"
    return s
out = [__doc__.split("\n")[1], ""]
tot = dict(subs=0, osub=0, hsub=0, hfull=0, oout=0, prob=0, p_osub=0, p_hsub=0, p_hfull=0, p_oout=0)
rows2 = []
for p, L in sorted(R.items()):
    g = G[p]; opt = g["obj_h"]
    by = {}
    for r in L:
        if r.get("sub") is not None: by.setdefault(r["sub"], {})[r["what"]] = r
    hn = {r["what"]: r for r in L if r["what"].startswith("highs_")}
    ours = [r for r in L if r["what"] == "ours"]
    out.append(f"### {p} (最適 {opt}、gapsplit: 当方 {g['To']:.0f}{'' if g['so'] else '+'} 秒 / HiGHS {g['Th']:.0f} 秒)\n")
    def ht(k):
        r = hn.get(k); return "-" if not r else (f"{r['topt'][0]:.1f}s {r['topt'][1]}@{r['topt'][2]}" if r.get("topt") else "届かず")
    td = hn.get("highs_norens", {}).get("topt_def")
    out.append(f"HiGHS が最適値に届いた時刻: 既定 {('%.1fs %s@%d' % tuple(td)) if td else '-'}、RENS 切 {ht('highs_norens')}、root reduced cost 切 {ht('highs_norrc')}\n")
    out.append("| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    hit = dict(osub=0, hsub=0, hfull=0, oout=0)
    for k in sorted(by):
        b = by[k]; a = next(iter(b.values())); pl = a["prune_limit"]
        def v(w):
            r = b.get(w); return None if not r else r["result"].get("objective")
        inc = a.get("incumbent")
        # 呼んだ時点で当方がもう最適値を持っていた sub-MIP は数えない (打ち切り値の下には解がない)
        open_ = opt is not None and (inc is None or abs(inc - opt) > 1e-6 * max(1, abs(opt)))
        for w in hit:
            x = v(w)
            if open_ and x is not None and abs(x - opt) <= 1e-6 * max(1, abs(opt)): hit[w] += 1; tot[w] += 1
        tot["subs"] += open_
        hs = b.get("hsub", {}).get("result", {})
        lg = (a.get("log") or "")[15:95]
        out.append(f"| {k}{'' if open_ else ' (済)'} | {a['secs']:.1f} | {a['nfix']}/{a['nint']} | {a['node_limit']}/{a['time_limit']:.1f} | {a['our_status']} | {mark(v('osub'), opt, pl)} | {mark(v('hsub'), opt, pl)} ({hs.get('nodes')}, {(hs.get('time') or 0):.1f}) | {mark(v('hfull'), opt, pl)} | {mark(v('oout'), opt, pl)} | {lg} |")
    tot["prob"] += 1
    for w in hit:
        if hit[w]: tot["p_" + w] += 1
    rows2.append((p, sum(1 for k in by if (lambda inc: opt is not None and (inc is None or abs(inc - opt) > 1e-6 * max(1, abs(opt))))(next(iter(by[k].values())).get("incumbent"))), hit))
    out.append("")
head = ["## まとめ\n", f"問題 {tot['prob']}、根の sub-MIP のうち、呼んだ時点で当方がまだ最適値を持っていなかったもの {tot['subs']} 本 (表の (済) は除く)。最適値を出した本数 (出した問題の数):\n",
        "| 解き方 | 本数 | 問題の数 |", "|---|---|---|"]
for w, name in (("osub", "当方の sub-MIP の形 (再現)"), ("hsub", "HiGHS の solveSubMip の設定"), ("hfull", "HiGHS 既定 30 秒"), ("oout", "当方を外側の求解として 30 秒")):
    head.append(f"| {name} | {tot[w]} | {tot['p_' + w]} |")
head.append("\n| 問題 | 最適値の前の根の sub-MIP | osub | hsub | hfull | oout |"); head.append("|---|---|---|---|---|---|")
for p, n, h in rows2: head.append(f"| {p} | {n} | {h['osub']} | {h['hsub']} | {h['hfull']} | {h['oout']} |")
open(os.path.join(D, "summ_a.md"), "w").write("\n".join(head + ["", "## 問題ごと\n"] + out) + "\n")
print("\n".join(head))
