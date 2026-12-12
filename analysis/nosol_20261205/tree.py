"""木の中の解探しの割合を取る: python tree.py > tree.txt。
最後の進み行の lp_iters・heur_iters・dive_iters と、TICKS 行の total・heur から、無い暫定解のまま木がどれだけ解探しに使ったかを見る。"""
import gzip, re
from pathlib import Path
D = Path(__file__).resolve().parent
print("| ログ | ノード | lp_iters | heur_iters | dive_iters | 解探しの反復の割合 | TICKS の heur の割合 | PAR4ROLE |")
print("|---|---:|---:|---:|---:|---:|---:|---|")
for f in sorted((D / "logs").glob("*.log.gz")):
    last = tk = par = None
    for l in gzip.open(f, "rt", errors="replace"):
        if re.match(r"MIP:\s+[0-9.]+s nodes", l): last = l
        elif l.startswith("MIP: TICKS"): tk = l
        elif l.startswith("MIP: PAR4ROLE:"): par = l.strip()[len("MIP: PAR4ROLE: "):]
    def g(k, s):
        m = re.search(rf"\b{k}\s+([0-9.e+]+)", s or ""); return float(m.group(1)) if m else None
    lp, h, dv, nd = g("lp_iters", last), g("heur_iters", last), g("dive_iters", last), g("nodes", last)
    sh = f"{(h + dv) / lp:.3%}" if lp and h is not None and dv is not None else "—"
    tsh = f"{g('heur', tk) / g('total', tk):.3%}" if tk and g("total", tk) else "—"
    print(f"| {f.name[:-7]} | {nd and int(nd)} | {lp and int(lp)} | {h and int(h)} | {dv and int(dv)} | {sh} | {tsh} | {par or '—'} |")
