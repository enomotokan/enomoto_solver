"""roottime の内訳: logs/ の当方と HiGHS のログから、根 (木に入るまで) の時間を段に分けて並べる。  python3 bd.py → bd.md
当方 (solve の時計 = 前処理の後から。再スタートの後は時計が 0 に戻るので、段ごとに足す):
  根の LP = `MIP: root LP ... (iters, s)` の秒の和、カット = 根の LP の終わりから最後の `cut round` までの和、
  根の発見法 = `ROOTCAP h:` の時刻から `after root heuristics` の時刻まで (無ければ最後のカットの回から)、
  各段は再スタートの後の段も足した和。前処理 = 根の終わりの外側の時計 − 各段の solve の時計の終わりの和 (再スタートの前処理を含む)。
  その他 = 根の全体 − 上の和 (カットの回の合間の発見法・根の LP の前の発見法など)。木に入る前に止めた回は根の終わりが分からないので空欄
HiGHS: 前処理 = 表の最初の行の時刻 (前処理の後の最初の発見法の行を含む)、根の LP = 最初に BestBound が有限で LpIters > 0 の行の時刻 − 前処理、
  根の残り (カット・根の発見法) = Proc. 0 の最後の行の時刻 − 根の LP の時刻 (再スタートを含む)、再スタートの回数。
前処理の段の秒は当方の PRETIME (`ENOMOTO_MIP_DEBUG_PRETIME`) の 0.5 秒以上の項、HiGHS は列挙の前処理の行。"""
import gzip, json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(D, "../gapsplit_20261221"))
import parse  # noqa: E402
G = {e["problem"]: e for e in json.load(open(os.path.join(D, "../gapsplit_20261221/summ.json")))}
TS = re.compile(r"\(([0-9.]+)s\)\s*$")


def ours(p):
    s = gzip.open(os.path.join(D, "logs", f"{p}_ours.log.gz"), "rt").read(); L = s.splitlines()
    pre_t = re.search(r"^PRETIME total=([0-9.]+)", s, re.M)
    pretime = {}
    if pre_t:
        for kv in s[pre_t.start():].split("\n", 1)[0].split()[1:]:
            k, _, v = kv.partition("=")
            try: pretime[k] = float(v.split("/")[0])
            except ValueError: pass
    trs = re.findall(r"^TRSTAT: tree start outer ([0-9.]+) solve ([0-9.]+) restarts (\d+)", s, re.M)
    # 段に分ける: 再スタート ("MIP: restart k (") で区切る
    phases = [[]]
    for l in L:
        if re.match(r"^MIP: restart \d+ \(", l): phases.append([])
        phases[-1].append(l)
    res = []
    for ph in phases:
        lp = sum(float(m[2]) for m in (re.match(r"^MIP: root LP [-+0-9.e]+ \((\d+) iters, ([0-9.]+)s\)", l) for l in ph) if m)
        lp_it = sum(int(m[1]) for m in (re.match(r"^MIP: root LP [-+0-9.e]+ \((\d+) iters, ([0-9.]+)s\)", l) for l in ph) if m)
        t_lp0 = next((float(m[1]) for m in (re.search(r"solving the root LP \(([0-9.]+)s\)", l) for l in ph) if m), None)
        cuts = [float(m[1]) for m in (re.match(r"^MIP: cut round \d+: \d+ cuts .*\(([0-9.]+)s\)$", l) for l in ph) if m]
        h0 = next((float(m[1]) for m in (re.search(r"ROOTCAP h: .*, ([0-9.]+)s\)$", l) for l in ph) if m), None)
        h1 = next((float(m[1]) for m in (re.search(r"after root heuristics: .*\(([0-9.]+)s\)", l) for l in ph) if m), None)
        tr = next((float(m[1]) for m in (re.match(r"^TRSTAT: tree start outer [0-9.]+ solve ([0-9.]+)", l) for l in ph) if m), None)
        lp_end = (t_lp0 or 0.0) + lp if t_lp0 is not None else None
        cut = (cuts[-1] - lp_end) if cuts and lp_end is not None else 0.0
        heur = (h1 - (h0 if h0 is not None else (cuts[-1] if cuts else lp_end or 0.0))) if h1 is not None else 0.0
        res.append(dict(t_lp0=t_lp0, lp=lp, lp_it=lp_it, cut=max(cut, 0.0), ncut=len(cuts), heur=max(heur, 0.0), end=tr, h1=h1))
    # 全部の段で足す。前処理 (最初の前処理と再スタートの前処理) = 根の終わりの外側の時計 − 各段の solve の時計の終わりの和
    ends = []
    for k, r in enumerate(res):
        if r["end"] is not None: ends.append(r["end"])
        elif k + 1 < len(res):
            m = re.search(r"\(([0-9.]+)s\)\s*$", phases[k + 1][0]); ends.append(float(m[1]) if m else (r["h1"] or 0.0))
        else: ends.append(r["h1"] or 0.0)
    stopped = not trs or len(trs) and not re.search(r"^TRSTAT: tree start", s[s.rfind("MIP: restart"):] if "MIP: restart" in s else s, re.M)
    root_end = float(trs[-1][0]) if trs else None
    pre = (root_end - sum(ends)) if root_end is not None else pretime.get("total")
    lp = sum(r["lp"] for r in res); cut = sum(r["cut"] for r in res); heur = sum(r["heur"] for r in res)
    other = (root_end - pre - lp - cut - heur) if root_end is not None else None
    return dict(pre=pre, lp=lp, lp_it=sum(r["lp_it"] for r in res), cut=cut, ncut=sum(r["ncut"] for r in res), heur=heur, restarts=len(res) - 1,
                other=other, root=root_end, pretime={k: v for k, v in pretime.items() if v >= 0.5 and k not in ("total", "cores", "m", "n", "nnz", "free")})


def highs(p):
    s = gzip.open(os.path.join(D, "logs", f"{p}_highs.log.gz"), "rt").read()
    rows = []; restarts = 0
    for l in s.splitlines():
        if "restarting" in l: restarts += 1; rows.append(("R",))
        m = parse.ROW.match(l)
        if m: rows.append((m[1], int(m[2]), m[6], float(m[13]), int(m[12])))
    rr = [r for r in rows if r[0] != "R"]
    if not rr:
        t = re.search(r"Timing\s+([0-9.]+)", s); return dict(pre=float(t[1]) if t else None, lp=0, rest=0, root=float(t[1]) if t else None, restarts=0, lp_it=0, enum=enum_lines(s))
    pre = rr[0][3]
    lp_row = next((r for r in rr if r[2] not in ("-inf", "inf") and r[4] > 0), None)
    root0 = [r for r in rr if r[1] == 0]
    root_end = root0[-1][3] if root0 else pre
    t_lp = lp_row[3] if lp_row else root_end
    return dict(pre=pre, lp=t_lp - pre, lp_it=lp_row[4] if lp_row else 0, rest=root_end - t_lp, root=root_end, restarts=restarts, enum=enum_lines(s))


def enum_lines(s):
    return [re.sub(r"\s+", " ", l.strip()) for l in s.splitlines() if l.startswith("Enumeration presolve") or l.startswith("Dominated columns")]


def f(x): return "-" if x is None else f"{x:.1f}"


def main():
    ps = sorted({fn.rsplit("_", 1)[0] for fn in os.listdir(os.path.join(D, "logs")) if fn.endswith("_ours.log.gz")},
                key=lambda p: -(G[p]["root_o"] - G[p]["root_h"]))
    out = ["| 問題 | 根 当/H | 前処理 当/H | 根の LP 当/H (反復) | カット 当 (回) | 根の発見法 当 | その他 当 | H の根の LP の後の残り | 再スタート 当/H |",
           "|---|---|---|---|---|---|---|---|---|"]
    det = []
    for p in ps:
        try: o = ours(p); h = highs(p)
        except (OSError, IndexError, TypeError) as e:
            out.append(f"| {p} | ({e}) |"); continue
        out.append(f"| {p} | {f(o['root'])}/{f(h['root'])} | {f(o['pre'])}/{f(h['pre'])} | {f(o['lp'])}/{f(h['lp'])} ({o['lp_it']}/{h['lp_it']}) | {f(o['cut'])} ({o['ncut']}) | {f(o['heur'])} | {f(o['other'])} | {f(h['rest'])} | {o['restarts']}/{h['restarts']} |")
        det.append(f"- {p}: 当方の前処理の段 (PRETIME、0.5 秒以上) {o['pretime']}。HiGHS: {'; '.join(h['enum']) or '列挙・支配の行なし'}")
    txt = "\n".join(out + [""] + det) + "\n"
    open(os.path.join(D, "bd.md"), "w").write(txt); print(txt)


if __name__ == "__main__":
    main()
