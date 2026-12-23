"""gapsplit の深掘り: (b)・(a) の問題で、強分枝の量・時間、最適値の暫定解が見つかった時刻、木の切除、
ノードの深さ (open の数) を両ソルバーで並べる。  python3 deep.py [問題 ...] → deep.md
当方: 周期の行 (sb_lps・sb_iters・sb_secs・node_cut_secs・open・ub)、`MIP: branching:`、`MIP: dual proofs`、`MIP: node diag`。
HiGHS: 表の行 (InQueue・Cuts・InLp・BestSol・Time)、終わりの LP iterations の内訳。"""
import gzip, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parse

D = os.path.dirname(os.path.abspath(__file__))


def num(s):
    try: return float(s)
    except ValueError: return None


def ours(p, opt):
    L = gzip.open(os.path.join(D, "logs", f"{p}_ours.log.gz"), "rt").read().splitlines()
    o = parse.ours(os.path.join(D, "logs", f"{p}_ours.log.gz"))
    per = [m for m in map(parse.PER.match, L) if m]
    t_opt = None; t_first = None; maxopen = 0
    for m in per:
        ub = num(m[5]); maxopen = max(maxopen, int(m[3]))
        if ub is not None and abs(ub) != float("inf"):
            if t_first is None: t_first = float(m[1])
            if t_opt is None and opt is not None and abs(ub - opt) <= 1e-6 * max(1, abs(opt)): t_opt = float(m[1])
    nodes_at_opt = None
    if t_opt is not None:
        for m in per:
            if float(m[1]) >= t_opt: nodes_at_opt = int(m[2]); break
    pruned = None
    for l in L:
        m = re.search(r"pruned (\d+) nodes", l)
        if l.startswith("MIP: dual proofs") and m: pruned = int(m[1])
    last = o.get("last") or {}
    br = o.get("branch") or {}
    nd = o.get("ndiag") or {}
    cs = None
    for l in L:
        m = re.search(r"node_cut_secs ([0-9.]+)", l)
        if m: cs = float(m[1])
    return dict(t_opt=t_opt, t_first=t_first, nodes_at_opt=nodes_at_opt, maxopen=maxopen, sb_lps=last.get("sb_lps"), sb_it=last.get("sb"),
                sb_secs=last.get("sb_secs"), sel=br.get("sel"), node_cut_secs=cs, pruned=pruned, rows=nd.get("rows"),
                lp_secs=nd.get("lp_secs"), heur=last.get("heur"), dive=last.get("dive"), restarts=o.get("restarts"))


def highs(p, opt):
    path = os.path.join(D, "logs", f"{p}_highs.log.gz")
    L = gzip.open(path, "rt").read().splitlines()
    h = parse.highs(path)
    rows = [m for m in map(parse.ROW.match, L) if m]
    t_opt = None; t_first = None; maxq = 0; nodes_at_opt = None; inlp = None; cuts = None
    for m in rows:
        bs = num(m[7]); maxq = max(maxq, int(m[3])); inlp = int(m[10]); cuts = int(m[9])
        if bs is not None and abs(bs) != float("inf"):
            if t_first is None: t_first = float(m[13])
            if t_opt is None and opt is not None and abs(bs - opt) <= 1e-6 * max(1, abs(opt)):
                t_opt = float(m[13]); nodes_at_opt = int(m[2])
    return dict(t_opt=t_opt, t_first=t_first, nodes_at_opt=nodes_at_opt, maxq=maxq, sb_it=h.get("sb"), sep_it=h.get("sep"), heur_it=h.get("heur"),
                lp_it=h.get("lp_iters"), inlp=inlp, cuts=cuts, restarts=h.get("restarts"))


def f(x):
    if x is None: return "-"
    if isinstance(x, int): return str(x)
    return f"{x:.3g}" if abs(x) < 1000 else f"{x:.0f}"


def main():
    E = {e["problem"]: e for e in json.load(open(os.path.join(D, "summ.json")))}
    ps = sys.argv[1:] or [p for p, e in E.items() if e["kind"] == "highs_solved"]
    out = ["| 問題 | 主因 | ノード 当/H | 最適値を見つけた時刻 s 当/H | その時のノード 当/H | 最大 open 当/H 待ち | 強分枝 LP 数 (選択) 当 | 強分枝 反復 当/H | 強分枝 秒 当 | 木の切除 秒 当 / HiGHS InLp | 双対証明で刈ったノード 当 | Δ見つける s | Δ証明 s |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    tot = {}
    for p in ps:
        e = E[p]; opt = e["obj_h"]
        try: o = ours(p, opt); h = highs(p, opt)
        except OSError: continue
        # 時間を「最適値の暫定解を見つけるまで」と「その後の証明」に分ける (見つけなければ全部 見つける側)
        fo = o["t_opt"] if o["t_opt"] is not None else e["To"]; fh = h["t_opt"] if h["t_opt"] is not None else e["Th"]
        fo = min(fo, e["To"]); fh = min(fh, e["Th"])
        dfind = fo - fh; dprove = (e["To"] - fo) - (e["Th"] - fh)
        c = e.get("cause"); t = tot.setdefault(c, [0, 0.0, 0.0]); t[0] += 1; t[1] += dfind; t[2] += dprove
        out.append(f"| {p} | {e.get('cause')} | {e['n_o']}/{e['n_h']} | {f(o['t_opt'])}/{f(h['t_opt'])} | {f(o['nodes_at_opt'])}/{f(h['nodes_at_opt'])} | {f(o['maxopen'])}/{f(h['maxq'])} | {f(o['sb_lps'])} ({f(o['sel'])}) | {f(o['sb_it'])}/{f(h['sb_it'])} | {f(o['sb_secs'])} | {f(o['node_cut_secs'])} / {f(h['inlp'])} | {f(o['pruned'])} | {f(dfind)} | {f(dprove)} |")
    out.append("\n| 主因 | 数 | Δ見つける の和 s | Δ証明 の和 s |")
    out.append("|---|---|---|---|")
    for c, (n, a, b) in sorted(tot.items(), key=lambda x: str(x[0])): out.append(f"| {c} | {n} | {a:.0f} | {b:.0f} |")
    out.append(f"| 計 | {sum(v[0] for v in tot.values())} | {sum(v[1] for v in tot.values()):.0f} | {sum(v[2] for v in tot.values()):.0f} |")
    open(os.path.join(D, "deep.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
