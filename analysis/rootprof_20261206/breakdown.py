"""ログ (logs/*.log.gz) から木の前の時間の内訳を出す: python analysis/rootprof_20261206/breakdown.py [ログ ...]
秒は solve の時計 (前処理の後から) と、外側の時計 (TRSTAT の outer) の差で前処理を見る。"""
import gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent


def f(pat, s, g=1, conv=float, last=False):
    m = re.findall(pat, s)
    if not m: return None
    v = m[-1] if last else m[0]
    return conv(v if isinstance(v, str) else v[g - 1])


files = sys.argv[1:] or sorted(str(p) for p in (D / "logs").glob("*.log.gz"))
print("ログ | 前処理 | うち対称性 | うち畳み込み | うちプロービング | 根の LP (反復) | カット (回) | 根の発見法 | 木 | うち強分岐 | うちノード LP | LCG (回) | 閉じた時刻 | 全体")
for fn in files:
    s = gzip.open(fn, "rt").read()
    tr = re.search(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+)", s)
    if not tr: continue
    outer, solve = float(tr.group(1)), float(tr.group(2))
    pre = outer - solve
    sym = f(r"symmetry: \d+ generators.*?\(([\d.]+)s", s)
    fold = f(r"MIP_FOLD: no fold .*? in ([\d.]+)s", s)
    prob = f(r"probing: \d+ of \d+ binaries probed .*?\(([\d.]+)s", s)
    rlp = re.search(r"MIP: root LP [-\d.e]+ \((\d+) iters, ([\d.]+)s\)", s)
    rlp_t0 = f(r"solving the root LP \(([\d.]+)s\)", s)
    cuts = re.findall(r"cut round (\d+): \d+ cuts .*?\(([\d.]+)s\)$", s, re.M)
    cut_end = float(cuts[-1][1]) if cuts else None
    heur0 = f(r"ROOTCAP h: [^\n]*?, ([\d.]+)s\)\s*\n", s)
    heur1 = f(r"after root heuristics: .*?\(([\d.]+)s\)", s)
    fin = f(r"finish start \w+ \(([\d.]+)s\)", s)
    sb = f(r"sb_secs ([\d.]+)", s, last=True)
    nlp = f(r"node diag: .*?LP secs ([\d.]+)", s)
    lcg = re.findall(r"LCG hits/n \d+/(\d+) .*?; LCG ([\d.]+)s of", s)
    closed = None
    ls = s.splitlines()
    for i, l in enumerate(ls):
        if l.startswith("MIP: LCG: Closed"):
            nx = next((x for x in ls[i + 1:] if x.startswith("MIP: LCGBANK: q")), "")
            m = re.search(r"\(([\d.]+)s\)\s*$", nx)
            closed = float(m.group(1)) if m else None
    tot = f(r"solve returned \w+ after ([\d.]+)s", s)
    rl_end = (rlp_t0 or 0) + float(rlp.group(2)) if rlp else None
    print(" | ".join(str(x) for x in [
        Path(fn).name.replace(".log.gz", ""), f"{pre:.1f}", sym, fold, prob,
        f"{float(rlp.group(2)):.1f} ({rlp.group(1)})" if rlp else "-",
        f"{cut_end - rl_end:.1f} ({len(cuts)})" if cut_end and rl_end else "-",
        f"{heur1 - heur0:.1f}" if heur0 and heur1 else "-",
        f"{fin - solve:.1f}" if fin else "-", sb, nlp,
        f"{lcg[-1][1]} ({lcg[-1][0]})" if lcg else "-",
        closed, tot]))
