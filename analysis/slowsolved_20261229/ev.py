"""解の時刻と根の下界: python ev.py [腕=ours]。根で閉じた割合 = (根の下界 − 根の LP) ÷ (最適 − 根の LP)。根の LP は HiGHS の前処理の後の値を両方に使う (前処理の差も割合に入る)。
当方の「根の終わり」は最初の木に入る前の最後のカットのラウンドの LP の値、HiGHS は節点 0 の最後の行。解の時刻は外の時計 (当方は再スタートの前の分を足せないので、最後の木の入り口の outer − solve を足す)。"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; an = sys.argv[1] if len(sys.argv) > 1 else "ours"
R = {(r["th"], r["p"], r["q"], r["who"]): r for r in map(json.loads, open(D / "res.jsonl")) if not r.get("ro")}
def T(E, o):
    d = lambda v: abs(v - o) / max(1, abs(o)); q = lambda tol: next((f"{t:.1f}" for t, v in E if d(v) <= tol), "—"); return f"{q(1e-2)} / {q(1.01e-4)}"
print("| 問題 | 並び | T | 根の LP | 最適 | 当方: カット後 | 閉じた % | HiGHS: 根の終わり | 閉じた % | 当方 1%・最適の時刻 | 当方 全体 | HiGHS 1%・最適の時刻 | HiGHS 全体 | ノード 当方/HiGHS | ms/ノード (木) 当方/HiGHS |\n|" + "---|" * 15)
for (th, p, q, w), r in sorted(R.items()):
    if w != an or (th, p, q, "highs") not in R: continue
    h = R[th, p, q, "highs"]; o = h["objective"]
    A = gzip.open(D / f"logs/{p}__q{q}_{th}t_{an}_{r['ver']}.log.gz", "rt", errors="replace").read(); H = gzip.open(D / f"logs/{p}__q{q}_{th}t_highs_h.log.gz", "rt", errors="replace").read()
    F, rb, lp0, tr = [], None, None, 0
    for l in H.splitlines():
        m = re.match(r"^ *([A-Za-z] )? *(\d+) +(\d+) +(\d+) +[\d.]+% +(\S+) +(\S+) .* ([\d.]+)s$", l)
        if m:
            if m[2] == "0":
                rb = float(m[5]); tr = float(m[7])
                if lp0 is None and int(l.split()[-2].replace("k", "000")) > 0: lp0 = rb
            if m[6] != "inf": F.append((float(m[7]), float(m[6])))
    M = "\n".join(l for l in A.splitlines() if "sub-MIP" not in l); off = 0.0; E = []; trees = re.findall(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+) restarts (\d+) lb (\S+) ub", M)
    offs = [float(a) - float(b) for a, b, *_ in trees] or [0.0]; k = 0; last = 0.0
    for l in M.splitlines():
        m = re.match(r"MIP: new incumbent (\S+) at node \d+ \(([\d.]+)s\)", l)
        if m:
            t = float(m[2])
            if t + 0.5 < last and k + 1 < len(offs): k += 1
            last = t; E.append((t + offs[k], float(m[1])))
    C0 = re.findall(r"^MIP: cut round \d+: \d+ cuts .*?obj (\S+) \(", M.split("TRSTAT: tree start")[0], re.M); c1 = float(C0[-1]) if C0 else None
    cl = lambda b: "—" if b is None or lp0 is None or o == lp0 else f"{100 * (b - lp0) / (o - lp0):.0f}"
    t0 = float(trees[0][0]) if trees else r["time"]
    print(f"| {p} | q{q} | {th} | {lp0} | {o:.6g} | {c1} | {cl(c1)} | {rb} | {cl(rb)} | {T(E, o)} | {r['time']:.1f} | {T(F, o)} | {h['time']:.1f} | {r.get('nodes')}/{h.get('nodes')} | {1e3 * (r['time'] - t0) / max(1, r.get('nodes') or 1):.1f}/{1e3 * (h['time'] - tr) / max(1, h['nodes']):.1f} |")
