"""2 回目からの根の秒が求解に占める割合の広さ (HEAD5 12-26 19:01 の依頼)。過去の 1T の既定のログを数える: nice -n 19 python3 breadth.py → breadth.json・breadth.md
ログ: analysis/*_202612{22..26} の *.log.gz のうち、名前に def の札があるもの (4T の札は除く) と hloss の a_・b_。問題ごとに全部の走を集め、割合は中央値を使う。
根のやり直し 1 回の始まり = 再スタートを決めた時、終わり = 次の木の始まり・次の再スタート・求解の終わり。通しの秒は TRSTAT の outer (木の始まり) と、
段の時計 + (outer − solve) から。木に入る前に根で続けて再スタートした段だけは、始まりが取れないので、最初の段の (前処理 + その段の時計) を引く。前処理の秒は
ROOTRESTART2 の見積もり (前処理 + 根の LP + カット) から根の LP とカットを引いた値。取れなければ 0 とし、やり直しを多めに数える。
際どい実行不能の確かめ直し: 「checked with a fresh LP N no conclusion M」の最後の値と、その増えた区間の first でない反復 (目安)。"""
import gzip, json, re, statistics as S
from collections import defaultdict
from pathlib import Path
A = Path(__file__).resolve().parents[1]; H = Path(__file__).resolve().parent
RR = re.compile(r"MIP: restart (\d+) \((\d+) of \d+ integer columns newly fixed.*\(([\d.]+)s\)$")
TS = re.compile(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+) restarts (\d+) lb (\S+) ub (\S+)")
probs = {p.name.split(".")[0] for p in (A.parent / ".miplib_cache").glob("*.mps*")}
def parse(f):
    off = None; redo = 0.0; n = 0; T = None; first = None; start = None; pre = None; chain = 0.0; fr = (0, 0); th = None; big = 0; P = None; it = 0; sec = 0.0; lastc = 0; wait = None
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("{"):
            try: T = json.loads(l).get("time") or T
            except ValueError: pass
            continue
        if "sub-MIP" in l: continue
        if m := re.match(r"MIP: solve returned .*; ([\d.]+)s from the entry of solve_mip|MIP: solve_mip ends ([\d.]+)s after", l): T = float(m[1] or m[2]); continue
        if l.startswith("TRSTAT: tree start"):
            m = TS.match(l)
            if not m: continue
            o, s = float(m[1]), float(m[2])
            if int(m[3]) > 0 and start is not None: redo += max(0.0, o - start); start = None
            off = o - s
        elif l.startswith("MIP: restart ") and (m := RR.match(l.rstrip())):
            n += 1; t = float(m[3])
            if start is None: start = t + (off if off is not None else (pre or 0.0)); off = None
        elif pre is None and "ROOTRESTART2" in l and "(estimated)" in l:
            m = re.search(r"restart cost ([\d.]+)s \(estimated\) \(cut loop ([\d.]+)s\)", l)
            if m: pre = max(0.0, float(m[1]) - float(m[2]))
        elif "checked with a fresh LP" in l:
            m = re.search(r"checked with a fresh LP (\d+) no conclusion (\d+)", l)
            if m: fr = max(fr, (int(m[1]), int(m[2])))
        elif l.startswith("MIP: ") and " nodes " in l[:40] and (m := re.match(r"MIP: +([\d.]+)s nodes +(\d+) .*?node_iters (\d+) \(first (\d+)", l)):
            t, i, g = float(m[1]), int(m[3]), int(m[4])
            if P and i > P[1] and (i - P[1]) - (g - P[2]) > 5000: it += (i - P[1]) - (g - P[2]); sec += t - P[0]
            P = (t, i, g)
    if start is not None and T: redo += max(0.0, T - start)
    return dict(T=T, n=n, redo=round(redo, 2), fresh=fr, fresh_iters=it, fresh_secs=round(sec, 1))
if __name__ == "__main__":
    fs = []
    for d in sorted(A.glob("*_202612*")):
        if d.name[-8:] < "20261222": continue
        for f in d.rglob("*.log.gz"):
            n = f.name[:-7]; tok = re.split(r"[_.]", n); par = str(f.parent)
            if "highs" in tok or n.endswith("_H") or any(re.fullmatch(r"(t4|4t|4T|t4x300|\w*t4|.*4_def|def4|t4s\d)", x) for x in tok) or re.search(r"(^|/)[^/]*(t4|4t)[^/]*$", par): continue
            if not ("def" in tok or "def1" in tok or (d == H and tok[0] in ("a", "b"))): continue
            p = max((q for q in probs if re.search(r"(^|_)" + re.escape(q) + r"(_|$)", n)), key=len, default=None)
            if p: fs.append((p, d.name, n, f))
    for pat, d in (("gapsplit_20261221/logs/*_ours*.gz", "gapsplit"), ("memtree_20261224/fixwide/logs/*.gz", "fixwide")):
        for f in A.glob(pat): fs.append((f.name.split(".")[0].replace("_ours", ""), d, f.name, f))
    print(len(fs), "本", len({x[0] for x in fs}), "問", flush=True)
    out = []
    for p, d, n, f in fs:
        try: r = parse(f)
        except (EOFError, OSError): continue
        if r["T"]: out.append(dict(problem=p, dir=d, name=n, **r))
    json.dump(out, open(H / "breadth.json", "w"))
