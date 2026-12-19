"""根の各段の終わりの時刻を外側の時計 (前処理を含む) に直して並べる。python3 phases.py [ログ ...]"""
import gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
fs = [Path(p) for p in sys.argv[1:]] or sorted((D / "logs").glob("*.log.gz"))
print(f"{'log':34s} {'presolveLPp':>11s} {'rootLP':>7s} {'cutloop':>7s} {'heur':>7s} {'rootlpp':>7s} {'tree':>7s} {'end':>7s} {'nodes':>6s}")
for f in fs:
    L = gzip.open(f, "rt").read().splitlines()
    def g(p, grp=1):
        for l in L:
            m = re.search(p, l)
            if m: return float(m.group(grp))
        return None
    to, ts = g(r"TRSTAT: tree start outer ([\d.]+)"), g(r"TRSTAT: tree start outer [\d.]+ solve ([\d.]+)")
    off = (to - ts) if to is not None else 0.0
    pp = g(r"LP probing: root LP ([\d.]+)s")
    rl = g(r"^MIP: root LP 5\S+ \(\d+ iters, ([\d.]+)s\)")
    cl = g(r"^MIP: LMBOOST: .*, ([\d.]+)s\)$")
    ah = g(r"after root heuristics: .*\(([\d.]+)s\)$")
    lpp = g(r"ROOTLPP: probed .*; ([\d.]+)s \(restarts")
    prog = [l for l in L if re.match(r"^MIP:\s+[\d.]+s nodes", l)]
    end = float(prog[-1].split()[1][:-1]) if prog else None; nn = prog[-1].split()[3] if prog else "?"
    f2 = lambda x: f"{x + off:7.1f}" if x is not None else "      -"
    print(f"{f.name[:-7]:34s} {pp if pp is not None else '-':>11} {f2(rl)} {f2(cl)} {f2(ah)} {lpp if lpp else '-':>7} {to:7.1f} {f2(end)} {nn:>6s}")
