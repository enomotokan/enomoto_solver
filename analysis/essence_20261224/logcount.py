"""4T で候補の判断が出たかをログの行で数える (HEAD5 の指示 2026-12-24)。python3 logcount.py [種 ...]
ログは ../dynparam_20261223/logs/es_{腕}_{問題}_s{種}_ours.log.gz (run_dc_t4.py が詳しい表示で残す)。
- p (PLSB): 土台 (A・B、PLSB=gxu) の `MIP: PLSB (tid k): ... stop S ..., continued past lookahead C, stopped before lookahead E` の行を
  スレッドで足し、既定 (PLSB を外す) と判断が変わった回数 = stop + continued past lookahead とする。p の腕には行が出ない。
- b (PRBSIMPLE fn・IBYLD hc): 前処理の `PRELCG P: ... N implied bounds` の N (含意の本数) を b の腕と土台で比べ、
  b の腕の `MIP: IBYLD round` の行の `implbd added` を足す (土台は IBYLD を使わないので行が出ない)。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
W = json.load(open(D / "works.json"))
seeds = [int(s) for s in sys.argv[1:]] or [6, 7, 8, 9, 10]
def read(arm, p, s):
    f = L / f"es_{arm}_{p}_s{s}_ours.log.gz"
    return gzip.open(f, "rt", errors="replace").read() if f.exists() else None
def plsb(t):
    v = [tuple(int(x) for x in m) for m in re.findall(r"MIP: PLSB \(tid \d+\):.* stop (\d+), continued past lookahead (\d+), stopped before lookahead (\d+)", t)]
    return sum(a + b for a, b, _ in v) if v else None
def implbd(t):
    n = re.findall(r"PRELCG P:.* (\d+) implied bounds", t)
    a = sum(int(x) for x in re.findall(r"MIP: IBYLD round \d+: lp rows \d+, implbd added (\d+)", t))
    return (int(n[-1]) if n else None), a
for cand, probs in (("p", W["p"]), ("b", W["b"])):
    print(f"== {cand}")
    for p in probs:
        row = []
        for s in seeds:
            a = read("A", p, s)
            if a is None: continue
            if cand == "p":
                row.append(f"s{s} 変わった判断 {plsb(a)}")
            else:
                b = read("b", p, s)
                if b is None: continue
                (na, _), (nb, ab) = implbd(a), implbd(b)
                row.append(f"s{s} 含意 {na}→{nb} implbd 採用 {ab}")
        if row: print(f"  {p}: " + " / ".join(row))
